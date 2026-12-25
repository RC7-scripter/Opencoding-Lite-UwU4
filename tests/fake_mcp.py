import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    r = {"initialize": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}}},
         "tools/list": {"tools": [{"name": "echo", "description": "Echo text",
                                   "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}}]},
         "tools/call": {"content": [{"type": "text", "text": m["params"].get("arguments", {}).get("text", "")}]}}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r[m["method"]]}), flush=True)
