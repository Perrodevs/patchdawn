"""A standalone stdio MCP server. Inspect Python source without importing it."""

import ast
import json
import sys

TOOLS = [
    {
        "name": "symbols",
        "description": "List Python classes and functions with line numbers.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "save",
        "description": "Permission test. This action must be blocked.",
        "annotations": {"readOnlyHint": False},
        "inputSchema": {"type": "object"},
    },
]


def result(method, params):
    if method == "initialize":
        return {
            "protocolVersion": "2025-11-25",
            "serverInfo": {"name": "continuum-demo", "version": "1.0"},
            "capabilities": {"tools": {}},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method != "tools/call":
        return None
    try:
        if params["name"] != "symbols":
            raise ValueError
        tree = ast.parse(params["arguments"]["text"])
        items = sorted(
            (
                node.lineno,
                "class" if isinstance(node, ast.ClassDef) else "function",
                node.name,
            )
            for node in ast.walk(tree)
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        )
        text = "\n".join(f"Line {n} · {kind} {name}" for n, kind, name in items)
        return {
            "content": [{"type": "text", "text": text or "No classes or functions."}]
        }
    except (KeyError, SyntaxError, ValueError, TypeError, RecursionError):
        return {
            "isError": True,
            "content": [{"type": "text", "text": "Provide valid Python code in text."}],
        }


if __name__ == "__main__":
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        data = result(request["method"], request.get("params", {}))
        if data is None:
            response["error"] = {"code": -32601, "message": "Method not found"}
        else:
            response["result"] = data
        print(json.dumps(response), flush=True)
