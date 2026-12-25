"""OpenCode-style features on top of the core agent."""
import difflib, hashlib, json, re, subprocess, time, urllib.request
from pathlib import Path
import brain, mcp, ocl, toolbox

HOME = Path.home() / ".ocl"
COMPACT_AT = 300000  # history size in characters, not model tokens
SKIP = {".git", "node_modules", "__pycache__", ".venv", "build"}
HELP = """/team task    architect, build, review, test
/debug CMD    run, find the cause, fix, rerun
/memory /forget
/doctor       inspect project and runtime setup
/test         detect and run the project test suite
/plan /build  read-only mode / full mode
/auto         toggle auto-approve for file edits
/undo         revert file edits from the last turn (not shell effects)
/init         write AGENTS.md for this project
/sessions /resume ID /new
/compact      summarize history
/model NAME   switch model
/skills /todo /tokens
/mcp          list MCP tools
/NAME args    custom command from .ocl/commands/NAME.md
!cmd          run a shell command yourself
@path         attach a file to your message"""

class RichAgent(ocl.Agent):
    def __init__(self, root, approve, emit, model=ocl.MODEL, call=ocl.request, sub=False):
        super().__init__(root, self.gate, emit, model, self.retry)
        self.ask_user, self.raw, self.sub = approve, call, sub
        self.plan, self.auto, self.todo, self.undo, self.used = sub, False, "", [], 0
        key = hashlib.sha256(str(self.root).encode()).hexdigest()[:12]
        self.store = HOME / "sessions" / key
        self.sid = time.strftime("%Y%m%d-%H%M%S")
        self.mcp = None

    def servers(self):
        if self.mcp is None:
            cfg = HOME / "config.json"  # home only: it starts programs
            conf = json.loads(cfg.read_text()).get("mcp", {}) if cfg.is_file() and not self.sub else {}
            self.mcp = mcp.connect(conf, self.root, lambda t: self.emit("tool", t))
        return self.mcp

    def retry(self, path, body):
        for wait in (2, 5, 15, None):
            try:
                res = self.raw(path, body)
                self.used += res.get("usageMetadata", {}).get("totalTokenCount", 0)
                return res
            except RuntimeError as e:
                if wait is None or not re.match(r"HTTP (429|500|503)", str(e)):
                    raise
                self.emit("tool", f"API busy, retrying in {wait}s")
                time.sleep(wait)

    def gate(self, name, args):
        if self.plan and name != "web_fetch":
            return False
        if self.auto and name in ("write_file", "edit_file"):
            return True
        cfg = HOME / "config.json"  # home only: a cloned project must not grant itself access
        allow = json.loads(cfg.read_text()).get("allow", []) if cfg.is_file() else []
        if name == "run_shell" and args.get("command") in allow:
            return True
        return self.ask_user(name, args)

    def tools(self):
        more = [ocl.decl("glob_files", "Find files by glob, e.g. **/*.py", "pattern"),
                ocl.decl("grep", "Regex search in project files.", "pattern"),
                ocl.decl("todo_write", "Replace the task checklist.", "items"),
                ocl.decl("web_fetch", "Fetch an http(s) page as text.", "url")]
        if not self.sub:
            more.append(ocl.decl("task", "Give a read-only research job to a sub-agent.", "prompt"))
        return ocl.TOOLS + more + toolbox.decls() + self.servers()[0]

    def extra(self):
        rules = self.root / "AGENTS.md"
        text = "\nFor multi-step work keep a checklist with todo_write."
        if rules.is_file():
            text += "\nProject rules:\n" + rules.read_text(errors="replace")[:ocl.LIMIT]
        if brain.memory(self):
            text += "\nProject memory (notes, may be outdated; verify):\n" + brain.memory(self)
        if self.plan:
            text += "\nPLAN MODE: read only. Propose a plan, do not change anything."
        return text

    def files(self, pattern):
        for f in self.root.glob(pattern):
            rel = f.relative_to(self.root)
            if f.is_file() and not SKIP & set(rel.parts) and self.root in f.resolve().parents:
                yield f, str(rel)

    def tool(self, name, a):
        if name in self.servers()[1]:
            if not self.approve(name, a):
                return "Denied by user."
            return mcp.call(self.servers()[1][name], a)
        if name in toolbox.T:
            return toolbox.T[name][0](self, **a)
        if name == "glob_files":
            return "\n".join(r for _, r in list(self.files(a["pattern"]))[:300]) or "No matches."
        if name == "grep":
            rx, hits = re.compile(a["pattern"]), []
            for f, rel in self.files("**/*"):
                if f.stat().st_size > 1_000_000:
                    continue
                for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{i}: {line[:200]}")
                        if len(hits) == 200:
                            return "\n".join(hits) + "\n[more matches cut]"
            return "\n".join(hits) or "No matches."
        if name == "todo_write":
            self.todo = a["items"]
            self.emit("tool", "Todo:\n" + self.todo)
            return "Saved."
        if name == "web_fetch":
            if not a["url"].startswith(("http://", "https://")) or not self.approve(name, a):
                return "Denied."
            with urllib.request.urlopen(a["url"], timeout=30) as r:
                return r.read(ocl.LIMIT).decode(errors="replace")
        if name == "task" and not self.sub:
            out = []
            child = RichAgent(self.root, lambda *x: False,
                              lambda k, t: out.append(t) if k == "ai" else self.emit(k, "sub: " + t),
                              self.model, self.raw, sub=True)
            child.ask(a["prompt"])
            return "\n".join(out)[:ocl.LIMIT]
        if name not in ("write_file", "edit_file"):
            return super().tool(name, a)
        f = self.path(a["path"])
        before = f.read_bytes() if f.is_file() else None
        old = (before or b"").decode(errors="replace")
        new = a["content"] if name == "write_file" else old.replace(a["old"], a["new"], 1)
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), a["path"], a["path"], lineterm="")
        self.emit("diff", "\n".join(list(diff)[:200]) or "(no change)")
        result = super().tool(name, a)
        if result in ("Written.", "Edited."):
            self.undo[-1].append((f, before))
        return result

    def compact(self):
        if not self.history:
            return
        ask = {"role": "user", "parts": [{"text": "Summarize this session: goal, changes, facts, next steps."}]}
        res = self.call(f"models/{self.model}:generateContent", {"contents": self.history + [ask]})
        parts = res["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            raise RuntimeError("compact failed: empty summary")
        self.history = [{"role": "user", "parts": [{"text": "Summary so far:\n" + text}]},
                        {"role": "model", "parts": [{"text": "Understood."}]}]
        self.emit("tool", "History compacted.")

    def save(self):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / f"{self.sid}.json").write_text(json.dumps(self.history))

    def chat(self, text):
        for name in re.findall(r"(?<!\S)@(\S+)", text):
            f = self.path(name)
            if f.is_file():
                text += f"\n\nFile {name}:\n{f.read_text(errors='replace')[:ocl.LIMIT]}"
        if len(json.dumps(self.history)) > COMPACT_AT:
            self.compact()
        self.undo.append([])
        try:
            self.ask(text)
        finally:
            changed = sorted({str(f.relative_to(self.root)) for f, _ in self.undo[-1]}) if self.undo else []
            if changed:
                brain.note(self, "changed: " + ", ".join(changed[:20]))
            self.save()

    def run(self, text):
        say = lambda t: self.emit("tool", t)
        if text.startswith("!"):
            r = ocl.shell(text[1:], self.root)
            return say((r.stdout + r.stderr)[-ocl.LIMIT:] or f"exit {r.returncode}")
        if not text.startswith("/"):
            return self.chat(text)
        cmd, _, arg = text[1:].partition(" ")
        if cmd == "help":
            say(HELP)
        elif cmd in ("plan", "build"):
            self.plan = cmd == "plan"
            say(f"{cmd} mode")
        elif cmd == "auto":
            self.auto = not self.auto
            say(f"auto edits: {self.auto}")
        elif cmd == "undo":
            done = self.undo.pop() if self.undo else []
            for f, before in reversed(done):
                f.unlink(missing_ok=True) if before is None else f.write_bytes(before)
            say(f"Reverted {len(done)} edit(s).")
        elif cmd == "init":
            self.chat("Inspect this project and write a short AGENTS.md: layout, commands, conventions.")
        elif cmd == "sessions":
            say("\n".join(sorted(p.stem for p in self.store.glob("*.json"))[-20:]) or "None.")
        elif cmd == "resume":
            if not re.fullmatch(r"[\d-]+", arg):
                return say("Usage: /resume ID")
            self.history = json.loads((self.store / f"{arg}.json").read_text())
            self.sid, self.undo = arg, []
            say("Resumed.")
        elif cmd in ("new", "clear"):
            self.history, self.undo, self.todo = [], [], ""
            self.sid = time.strftime("%Y%m%d-%H%M%S")
            say("New session.")
        elif cmd == "compact":
            self.compact()
        elif cmd == "model":
            self.model = arg or self.model
            say(self.model)
        elif cmd == "mcp":
            say("\n".join(self.servers()[1]) or "No MCP tools. See README.")
        elif cmd == "skills":
            say("\n".join(f"{n}: {d}" for n, (d, _) in ocl.skills(self.root).items()))
        elif cmd == "todo":
            say(self.todo or "Empty.")
        elif cmd == "tokens":
            say(f"{self.used} tokens used since start")
        elif cmd == "team" and arg:
            self.chat("Work as the programmer. First consult the architect, then implement, then consult "
                      "the reviewer and the tester, fix real findings and run project_check. Task: " + arg)
        elif cmd == "debug" and arg:
            self.chat(f"Run `{arg}` with run_shell. If it fails, find the root cause, fix it and rerun, "
                      "at most 3 attempts. Report the real final output.")
        elif cmd == "memory":
            say(brain.memory(self) or "Empty.")
        elif cmd == "forget":
            (self.store / "memory.md").unlink(missing_ok=True)
            say("Memory cleared.")
        elif cmd == "doctor":
            manifests = [n for n in ("pyproject.toml", "package.json", "Cargo.toml", "go.mod", "requirements.txt", "AGENTS.md") if (self.root / n).is_file()]
            tools = [n for n in ("python", "python3", "node", "npm", "git", "cargo", "go", "dotnet") if __import__("shutil").which(n)]
            say("Project: " + str(self.root) + "\nDetected files: " + (", ".join(manifests) or "none") + "\nAvailable tools: " + (", ".join(tools) or "none") + "\nSkills: " + str(len(ocl.skills(self.root))) + "\nMCP tools: " + str(len(self.servers()[1])))
        elif cmd == "test":
            say(str(self.tool("project_check", {})))
        else:
            f = self.root / ".ocl" / "commands" / f"{cmd}.md"
            if re.fullmatch(r"[\w-]+", cmd) and f.is_file():
                return self.chat(f.read_text().replace("$ARGS", arg))
            say("Unknown command. Try /help")
