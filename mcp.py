"""Lite MCP client: stdio, tools only, initialize-based protocol (2025-11-25)."""
import atexit, json, os, queue, re, shutil, subprocess, threading

class Server:
    def __init__(self, command, env=None, cwd=None):
        command = [shutil.which(command[0]) or command[0], *command[1:]]
        self.proc = subprocess.Popen(command, cwd=cwd, env={**os.environ, **(env or {})}, encoding="utf-8",
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        atexit.register(self.proc.terminate)
        self.inbox, self.next = queue.Queue(), 0
        threading.Thread(target=self.reader, daemon=True).start()

    def reader(self):
        for line in self.proc.stdout:
            try:
                self.inbox.put(json.loads(line))
            except ValueError:
                pass
        self.inbox.put(None)

    def write(self, msg):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None, timeout=60):
        self.next += 1
        self.write({"id": self.next, "method": method, "params": params or {}})
        while True:
            try:
                m = self.inbox.get(timeout=timeout)
            except queue.Empty:
                raise RuntimeError(f"MCP {method}: timed out")
            if m is None:
                raise RuntimeError("MCP server exited")
            if "method" in m:  # server-initiated request or notification
                if "id" in m:
                    extra = ({"result": {}} if m["method"] == "ping"
                             else {"error": {"code": -32601, "message": "not supported"}})
                    self.write({"id": m["id"], **extra})
            elif m.get("id") == self.next:
                if "error" in m:
                    raise RuntimeError(f"MCP error: {m['error'].get('message')}")
                return m.get("result", {})

    def start(self):
        self.request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                    "clientInfo": {"name": "open-coding-lite", "version": "0.3"}})
        self.write({"method": "notifications/initialized"})
        tools, cursor = [], None
        for _ in range(20):
            res = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                break
        return tools

def connect(config, cwd, log):
    """Return (Gemini declarations, {name: (server, mcp tool name)})."""
    decls, table = [], {}
    for sname, c in config.items():
        if c.get("enabled") is False:
            continue
        try:
            server = Server(c["command"], c.get("env"), cwd)
            for t in server.start():
                name = re.sub(r"\W", "_", f"mcp_{sname}_{t['name']}")[:64]
                if name in table:
                    log(f"MCP {sname}: duplicate name {name} skipped")
                    continue
                table[name] = (server, t["name"])
                decls.append({"name": name, "description": t.get("description", "")[:1000],
                              "parametersJsonSchema": t.get("inputSchema") or {"type": "object"}})
            log(f"MCP {sname}: connected")
        except Exception as e:
            log(f"MCP {sname} failed: {e}")
    return decls, table

def call(entry, args):
    server, tool = entry
    res = server.request("tools/call", {"name": tool, "arguments": args}, timeout=120)
    text = "\n".join(c.get("text", f"[{c.get('type')} content omitted]") for c in res.get("content", []))
    text = text or json.dumps(res.get("structuredContent", {}))
    return ("Error: " if res.get("isError") else "") + text[:30000]
