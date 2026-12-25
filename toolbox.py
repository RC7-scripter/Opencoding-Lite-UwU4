"""Extra tools. Text edits go through write_file, so they get diff, approval and undo."""
import ast, hashlib, json, os, platform, shutil, subprocess, sys, time, urllib.request, zipfile
import ocl

T = {}
def tool(*args):
    def add(fn):
        T[fn.__name__] = (fn, args)
        return fn
    return add

def read(ag, p):
    return ag.path(p).read_text(encoding="utf-8")

def lines(ag, p):
    return read(ag, p).splitlines(keepends=True)

def put(ag, p, text):
    return ag.tool("write_file", {"path": p, "content": text})

def nl(t):
    return t if t.endswith("\n") else t + "\n"

def span(ag, p, start, end):
    l, a, b = lines(ag, p), int(start), int(end)
    if not 1 <= a <= b <= len(l):
        raise ValueError(f"line range must be within 1..{len(l)}")
    return l, a - 1, b

@tool("path", "text")
def append_file(ag, path, text): return put(ag, path, read(ag, path) + text)
@tool("path", "text")
def prepend_file(ag, path, text): return put(ag, path, text + read(ag, path))
@tool("path", "line", "text")
def insert_lines(ag, path, line, text):
    l = lines(ag, path); l.insert(max(int(line) - 1, 0), nl(text)); return put(ag, path, "".join(l))
@tool("path", "start", "end", "text")
def replace_lines(ag, path, start, end, text):
    l, a, b = span(ag, path, start, end); l[a:b] = [nl(text)]; return put(ag, path, "".join(l))
@tool("path", "start", "end")
def delete_lines(ag, path, start, end):
    l, a, b = span(ag, path, start, end); del l[a:b]; return put(ag, path, "".join(l))
@tool("path", "old", "new")
def replace_all(ag, path, old, new):
    return put(ag, path, read(ag, path).replace(old, new)) if old else "Error: old is empty."
@tool("path", "start", "end")
def read_lines(ag, path, start, end):
    a = max(int(start), 1)
    return "".join(f"{i}: {s}" for i, s in enumerate(lines(ag, path)[a - 1:int(end)], a))[:ocl.LIMIT]

def change(ag, name, info, targets, action):
    if not ag.approve(name, info):
        return "Denied by user."
    saved = [(f, f.read_bytes() if f.is_file() else None) for f in targets]
    action()
    if ag.undo:
        ag.undo[-1].extend(saved)
    return "Done."

@tool("path")
def delete_file(ag, path):
    f = ag.path(path)
    return change(ag, "delete_file", {"path": path}, [f], f.unlink)
@tool("source", "target")
def move_file(ag, source, target):
    s, t = ag.path(source), ag.path(target)
    if t.exists(): return "Error: target exists."
    return change(ag, "move_file", {"source": source, "target": target}, [s, t], lambda: s.rename(t))
@tool("source", "target")
def copy_file(ag, source, target):
    s, t = ag.path(source), ag.path(target)
    return change(ag, "copy_file", {"source": source, "target": target}, [t], lambda: shutil.copyfile(s, t))
@tool("path")
def make_dir(ag, path):
    d = ag.path(path)
    return change(ag, "make_dir", {"path": path}, [], lambda: d.mkdir(parents=True, exist_ok=True))

@tool("path")
def file_info(ag, path):
    s = ag.path(path).stat()
    return f"{s.st_size} bytes, modified {time.ctime(s.st_mtime)}"
@tool()
def tree(ag):
    return "\n".join(sorted(r for _, r in ag.files("**/*"))[:500]) or "(empty)"
@tool("pattern")
def count_lines(ag, pattern):
    return "\n".join(f"{len(f.read_bytes().splitlines())} {r}" for f, r in list(ag.files(pattern))[:200]) or "No files."
@tool("name")
def find_symbol(ag, name):
    import re
    return ag.tool("grep", {"pattern": rf"\b(def|class|function|func|fn|const|let|var)\s+{re.escape(name)}\b"})
@tool()
def find_todos(ag): return ag.tool("grep", {"pattern": r"\b(TODO|FIXME|HACK)\b"})
@tool("path")
def hash_file(ag, path): return hashlib.sha256(ag.path(path).read_bytes()).hexdigest()
@tool("path")
def json_check(ag, path):
    json.loads(read(ag, path)); return "Valid JSON."
@tool("path")
def python_check(ag, path):
    ast.parse(read(ag, path)); return "Syntax OK (not executed)."

@tool("target")
def zip_create(ag, target):
    t = ag.path(target)
    if t.exists(): return "Error: target exists."
    def make():
        with zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as z:
            for f, r in ag.files("**/*"):
                if f != t and f.name not in (".env", "key"):
                    z.write(f, r)
    return change(ag, "zip_create", {"target": target}, [t], make)
@tool("path")
def zip_list(ag, path):
    with zipfile.ZipFile(ag.path(path)) as z:
        return "\n".join(z.namelist()[:500])

def git(ag, *a):
    r = subprocess.run(["git", *a], cwd=ag.root, capture_output=True, encoding="utf-8",
                       errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    return (r.stdout + r.stderr)[:ocl.LIMIT] or "(no output)"

@tool()
def git_status(ag): return git(ag, "status", "--short", "--branch")
@tool()
def git_diff(ag): return git(ag, "diff", "--no-ext-diff", "HEAD")
@tool()
def git_log(ag): return git(ag, "log", "--oneline", "-30")
@tool()
def git_branch(ag): return git(ag, "branch", "-a")
@tool("ref")
def git_show(ag, ref):
    return "Error: bad ref." if ref.startswith("-") else git(ag, "show", "--no-ext-diff", ref, "--")
@tool("message")
def git_commit(ag, message):
    if not ag.approve("git_commit (adds all changes)", {"message": message, "status": git_status(ag)}):
        return "Denied by user."
    git(ag, "add", "-A")
    return git(ag, "commit", "-m", message)

@tool()
def system_info(ag): return f"{platform.system()} {platform.release()} {platform.machine()}, Python {sys.version.split()[0]}"
@tool("program")
def which_program(ag, program): return shutil.which(program) or "Not found."
@tool()
def env_names(ag): return ", ".join(sorted(os.environ))  # names only, never values
@tool()
def current_time(ag): return time.strftime("%Y-%m-%d %H:%M:%S %z")
@tool("url", "path")
def download_file(ag, url, path):
    f = ag.path(path)
    if not url.startswith(("http://", "https://")): return "Error: http(s) only."
    def get():
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read(20_000_001)
        if len(data) > 20_000_000: raise ValueError("over 20 MB")
        f.write_bytes(data)
    return change(ag, "download_file", {"url": url, "path": path}, [f], get)


@tool()
def project_check(ag):
    """Detect a project's common test setup and run its standard test command."""
    root = ag.root
    if (root / "pyproject.toml").exists() or (root / "pytest.ini").exists() or (root / "tests").is_dir():
        if shutil.which("pytest") and ((root / "pytest.ini").exists() or (root / "pyproject.toml").exists()):
            command = "python -m pytest -q"
        else:
            command = 'python -m unittest discover -s tests -p "test*.py"' if (root / "tests").is_dir() else "python -m compileall -q ."
    elif (root / "package.json").exists():
        try:
            package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return f"Cannot read package.json: {e}"
        if "test" not in package.get("scripts", {}):
            return "No npm test script found in package.json."
        command = "npm test"
    elif (root / "Cargo.toml").exists():
        command = "cargo test"
    elif (root / "go.mod").exists():
        command = "go test ./..."
    elif list(root.glob("*.sln")) or list(root.glob("*.csproj")):
        command = "dotnet test"
    else:
        return "No supported test configuration found. Add a test setup or run the project's checks manually."
    return f"Detected check: {command}\n" + str(ag.tool("run_shell", {"command": command}))

def decls():
    return [ocl.decl(n, n.replace("_", " "), *a) for n, (_, a) in T.items()]
