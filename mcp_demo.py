"""A standalone stdio MCP server. Inspect Python source without importing it."""

import ast
import json
import sys

TOOLS = [
    {
        "name": "simbolos",
        "description": "Lista clases y funciones de Python con sus líneas.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "guardar",
        "description": "Prueba de permisos. Esta acción debe quedar bloqueada.",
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
        if params["name"] != "simbolos":
            raise ValueError
        tree = ast.parse(params["arguments"]["text"])
        items = sorted(
            (
                node.lineno,
                "clase" if isinstance(node, ast.ClassDef) else "función",
                node.name,
            )
            for node in ast.walk(tree)
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        )
        text = "\n".join(f"Línea {n} · {kind} {name}" for n, kind, name in items)
        return {
            "content": [{"type": "text", "text": text or "Sin clases ni funciones."}]
        }
    except (KeyError, SyntaxError, ValueError, TypeError, RecursionError):
        return {
            "isError": True,
            "content": [
                {"type": "text", "text": "Se requiere código Python válido en text."}
            ],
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
