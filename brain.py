"""Project analysis, memory, quality checks and role sub-agents."""
import ast, re, time
import ocl
from toolbox import tool

ROLES = {"architect": "Plan the design: files involved, how they connect, risks, steps.",
         "reviewer": "Review for bugs and security problems. Cite file and line.",
         "tester": "List the test cases that matter and the exact commands to run. You cannot run them."}
CODE = (".py", ".js", ".ts", ".jsx", ".tsx", ".lua", ".luau")

def memory(ag):
    f = ag.store / "memory.md"
    return f.read_text(encoding="utf-8")[-8000:] if f.is_file() else ""

def note(ag, text):
    ag.store.mkdir(parents=True, exist_ok=True)
    with open(ag.store / "memory.md", "a", encoding="utf-8") as f:
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {text}\n")

def code_files(ag):
    for f, rel in ag.files("**/*"):
        if f.suffix in CODE and f.stat().st_size < 500_000:
            yield f.read_text(encoding="utf-8", errors="replace"), rel

@tool()
def project_map(ag):
    out = []
    for text, rel in code_files(ag):
        defs, deps = [], []
        if rel.endswith(".py"):
            try:
                for n in ast.walk(ast.parse(text)):
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        defs.append(n.name)
                    elif isinstance(n, ast.Import):
                        deps += [a.name for a in n.names]
                    elif isinstance(n, ast.ImportFrom):
                        deps.append("." * n.level + (n.module or ""))
            except SyntaxError:
                defs = ["(syntax error)"]
        else:
            defs = re.findall(r"\b(?:function|class)\s+([\w.:]+)", text)
            deps = re.findall(r"""(?:require\(|from\s+|import\s+)\s*["']?([\w./@-]+)""", text)
        out.append(f"{rel}\n  defines: {', '.join(defs[:30])}\n  uses: {', '.join(sorted(set(deps))[:20])}")
    return "\n".join(out)[:ocl.LIMIT] or "No supported code files."

@tool()
def quality_check(ag):
    rules = [("possible hardcoded secret", r"""(?i)(api_?key|secret|token|password)\s*=\s*["'][^"']{12,}["']|AIza[\w-]{30,}"""),
             ("dynamic code execution", r"\b(eval|exec|loadstring)\s*\("),
             ("shell=True", r"shell\s*=\s*True"), ("very long line", r"^.{161,}"),
             ("leftover marker", r"\b(TODO|FIXME)\b")]
    hits = [f"{rel}:{i}: {label}" for text, rel in code_files(ag)
            for i, line in enumerate(text.splitlines(), 1)
            for label, rx in rules if re.search(rx, line)]
    return "\n".join(hits[:200]) or "No pattern matches. This is a simple scan, not proof of safety."

@tool("text")
def remember(ag, text):
    if not ag.approve("remember", {"text": text}):
        return "Denied by user."
    note(ag, " ".join(text.split())[:500])
    return "Saved."

@tool("role", "job")
def consult(ag, role, job):
    if ag.sub or role not in ROLES:
        return f"Error: main agent only; roles are {', '.join(ROLES)}."
    out = []
    child = type(ag)(ag.root, lambda *x: False,
                     lambda k, t: out.append(t) if k == "ai" else ag.emit(k, f"{role}: {t}"),
                     ag.model, ag.raw, sub=True)
    child.store = ag.store
    child.ask(f"You are the {role}. {ROLES[role]}\nJob: {job}")
    return "\n".join(out)[:ocl.LIMIT]
