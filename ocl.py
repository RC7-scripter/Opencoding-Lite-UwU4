#!/usr/bin/env python3
"""Open Coding Lite: a small Gemini coding agent for Termux."""
import argparse, getpass, json, os, secrets, shutil, subprocess, sys, threading, urllib.error, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP = Path(__file__).resolve().parent
API = "https://generativelanguage.googleapis.com/v1beta"
MODEL = os.environ.get("OCL_MODEL", "gemini-3.5-flash")
LIMIT, STEPS = 30000, 25

def api_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    f = Path.home() / ".ocl" / "key"
    if not key and f.is_file():
        key = f.read_text().strip()
    if not key:
        sys.exit("No API key. export GEMINI_API_KEY=... or save it in ~/.ocl/key")
    return key

def request(path, body=None):
    req = urllib.request.Request(f"{API}/{path}", json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json", "x-goog-api-key": api_key()})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:800]}")

def shell(cmd, cwd):
    """PowerShell on Windows, the default shell elsewhere."""
    if os.name == "nt":
        args = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd]
    else:
        args = cmd
    return subprocess.run(args, shell=os.name != "nt", cwd=cwd, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=120, stdin=subprocess.DEVNULL)

def skills(root):
    found = {}
    for base in (APP / "skills", Path.home() / ".ocl" / "skills", root / ".ocl" / "skills"):
        for f in sorted(base.glob("*.md")):
            lines = f.read_text(errors="replace").splitlines()
            found[f.stem] = (lines[0].lstrip("# ") if lines else "", f)
    return found

def decl(name, desc, *args):
    d = {"name": name, "description": desc}
    if args:
        d["parameters"] = {"type": "OBJECT", "required": list(args),
                           "properties": {a: {"type": "STRING"} for a in args}}
    return d

TOOLS = [
    decl("list_dir", "List a directory inside the project.", "path"),
    decl("read_file", "Read a text file.", "path"),
    decl("write_file", "Create or overwrite a file.", "path", "content"),
    decl("edit_file", "Replace text that occurs exactly once.", "path", "old", "new"),
    decl("run_shell", "Run a shell command in the project (120s timeout).", "command"),
    decl("use_skill", "Load the instructions of a skill.", "name"),
]
RISKY = {"write_file", "edit_file", "run_shell"}

class Agent:
    def __init__(self, root, approve, emit, model=MODEL, call=request):
        self.root, self.model = Path(root).resolve(), model
        self.approve, self.emit, self.call = approve, emit, call
        self.history = []

    def tools(self):
        return TOOLS

    def extra(self):
        return ""

    def path(self, p):
        full = (self.root / p).resolve()
        if full != self.root and self.root not in full.parents:
            raise ValueError("path is outside the project")
        return full

    def tool(self, name, a):
        if name in RISKY and not self.approve(name, a):
            return "Denied by user."
        if name == "list_dir":
            items = sorted(self.path(a["path"]).iterdir())
            return "\n".join(i.name + ("/" if i.is_dir() else "") for i in items[:500]) or "(empty)"
        if name == "read_file":
            text = self.path(a["path"]).read_text(encoding="utf-8")
            return text if len(text) <= LIMIT else text[:LIMIT] + "\n[truncated: use run_shell for the rest]"
        if name == "write_file":
            f = self.path(a["path"])
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(a["content"], encoding="utf-8", newline="")
            return "Written."
        if name == "edit_file":
            f = self.path(a["path"])
            text = f.read_text(encoding="utf-8")
            n = text.count(a["old"]) if a["old"] else 0
            if n != 1:
                return f"Error: old text found {n} times, need exactly 1."
            f.write_text(text.replace(a["old"], a["new"]), encoding="utf-8", newline="")
            return "Edited."
        if name == "run_shell":
            try:
                r = shell(a["command"], self.root)
            except subprocess.TimeoutExpired:
                return "Error: timed out after 120s."
            return f"exit {r.returncode}\n{(r.stdout + r.stderr)[-LIMIT:]}"
        if name == "use_skill":
            s = skills(self.root).get(a["name"])
            return s[1].read_text(errors="replace")[:LIMIT] if s else "Error: no such skill."
        return "Error: unknown tool."

    def ask(self, text):
        start = len(self.history)
        self.history.append({"role": "user", "parts": [{"text": text}]})
        listing = "\n".join(f"- {n}: {d}" for n, (d, _) in skills(self.root).items())
        system = ("You are Open Coding Lite, a coding agent. Inspect files "
                  "before changing them, make small edits, verify with commands, and report honestly. "
                  f"Load a skill with use_skill when it fits.\nOS: {sys.platform} (run_shell uses PowerShell on win32, sh elsewhere)\nProject: {self.root}\nSkills:\n{listing}") + self.extra()
        try:
            for _ in range(STEPS):
                res = self.call(f"models/{self.model}:generateContent", {
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": self.history,
                    "tools": [{"functionDeclarations": self.tools()}]})
                cand = (res.get("candidates") or [{}])[0]
                content = cand.get("content") or {}
                parts = content.get("parts")
                if not parts:
                    raise RuntimeError(f"empty reply: {cand.get('finishReason') or res.get('promptFeedback')}")
                self.history.append(content)  # unmodified: keeps thoughtSignature
                results = []
                for p in parts:
                    if p.get("text") and not p.get("thought"):
                        self.emit("ai", p["text"])
                    fc = p.get("functionCall")
                    if not fc:
                        continue
                    args = fc.get("args") or {}
                    self.emit("tool", f"{fc['name']} {json.dumps(args)[:200]}")
                    try:
                        out = self.tool(fc["name"], args)
                    except Exception as e:
                        out = f"Error: {e}"
                    reply = {"name": fc["name"], "response": {"result": out}}
                    if "id" in fc:
                        reply["id"] = fc["id"]
                    results.append({"functionResponse": reply})
                if not results:
                    return
                self.history.append({"role": "user", "parts": results})
            self.emit("error", "Step limit reached. Send 'continue' to go on.")
        except BaseException:
            del self.history[start:]  # never leave a half turn behind
            raise

def serve(root, model, port):
    token, events, lock = secrets.token_urlsafe(24), [], threading.Lock()
    pending, answered = {}, threading.Event()
    emit = lambda kind, text: events.append({"kind": kind, "text": text})

    def approve(name, args):
        answered.clear()
        pending.update(id=secrets.token_hex(4), text=f"{name}\n{json.dumps(args, indent=2)}", ok=False)
        ok = answered.wait(600) and pending.get("ok", False)
        pending.clear()
        return ok

    from features import RichAgent
    agent = RichAgent(root, approve, emit, model)

    def work(text):
        try:
            agent.run(text)
        except Exception as e:
            emit("error", str(e))
        finally:
            lock.release()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def send(self, code, data, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def ok(self):
            return (self.headers.get("Host") == f"127.0.0.1:{port}"
                    and secrets.compare_digest(self.headers.get("X-Token", "").encode(), token.encode()))

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self.send(200, (APP / "web.html").read_bytes(), "text/html")
            if u.path != "/state" or not self.ok():
                return self.send(403, b"{}")
            since = int(parse_qs(u.query).get("since", ["0"])[0])
            self.send(200, json.dumps({"events": events[since:], "busy": lock.locked(),
                                       "pending": dict(pending) or None}).encode())

        def do_POST(self):
            if not self.ok():
                return self.send(403, b"{}")
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/send" and body.get("text") and lock.acquire(blocking=False):
                emit("you", body["text"])
                threading.Thread(target=work, args=(body["text"],), daemon=True).start()
            elif self.path == "/approve" and pending and body.get("id") == pending.get("id"):
                pending["ok"] = body.get("ok") is True
                answered.set()
            else:
                return self.send(409, b"{}")
            self.send(200, b"{}")

    server = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/#{token}"
    print("Open:", url)
    if shutil.which("termux-open-url"):
        subprocess.run(["termux-open-url", url])
    else:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

def setup():
    """First run: ask for the key, check it, save it readable by the owner only."""
    f = Path.home() / ".ocl" / "key"
    if os.environ.get("GEMINI_API_KEY") or f.is_file() or not sys.stdin.isatty():
        return
    key = getpass.getpass("Paste your Gemini API key (hidden): ").strip()
    if not key:
        return
    os.environ["GEMINI_API_KEY"] = key
    try:
        request("models?pageSize=1")
    except (RuntimeError, OSError, ValueError) as e:
        sys.exit(f"Key check failed, nothing saved: {e}")
    f.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
        out.write(key)
    print("Key saved to", f)

def main():
    sys.stdout.reconfigure(errors="replace")
    if sys.argv[1:] == ["update"]:
        sys.exit(subprocess.run(["git", "-C", str(APP), "pull", "--ff-only"]).returncode)
    p = argparse.ArgumentParser(prog="ocl")
    p.add_argument("dir", nargs="?", default=".")
    p.add_argument("--web", action="store_true", help="chat in the phone browser")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--model", default=MODEL)
    p.add_argument("--models", action="store_true", help="list models your key can use")
    o = p.parse_args()
    setup()
    api_key()
    if o.models:
        for m in request("models?pageSize=1000")["models"]:
            if "generateContent" in m.get("supportedGenerationMethods", []):
                print(m["name"].removeprefix("models/"))
        return
    if o.web:
        return serve(o.dir, o.model, o.port)

    def approve(name, args):
        print(json.dumps(args, indent=2))
        return input(f"Allow {name}? [y/N] ").strip().lower() == "y"

    from features import RichAgent
    agent = RichAgent(o.dir, approve, lambda k, t: print(f"[{k}] {t}"), o.model)
    print(f"Open Coding Lite | {o.model} | {agent.root}\n/help for commands, /exit to quit")
    while True:
        try:
            text = input("> ").strip()
            if text == "/exit":
                return
            if text:
                agent.run(text)
        except KeyboardInterrupt:
            print("\ninterrupted")
        except EOFError:
            return
        except Exception as e:
            print("error:", e)

if __name__ == "__main__":
    main()
