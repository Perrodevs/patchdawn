"""A session-scoped MCP stdio client for standalone, trusted Python servers."""

import importlib.util
import json
import os
import re
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from terminal_ui import VERSION
from workspace import clean, redact

PROTOCOL = "2025-11-25"
MAX_FRAME = 256 * 1024
TIMEOUT = 8
NAME = re.compile(r"[a-zA-Z0-9_.-]{1,128}")


def parse_json(raw):
    try:
        obj = json.loads(raw)
        # Reject non-finite numbers and unpaired surrogates before display.
        json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError) as exc:
        raise ValueError("JSON de MCP no válido.") from exc
    if not isinstance(obj, dict):
        raise TypeError("Se esperaba un objeto JSON.")
    return obj


def demo_source():
    return importlib.util.find_spec("mcp_demo").loader.get_source("mcp_demo").encode()


def start(root):
    sandbox = "/usr/bin/sandbox-exec"
    if not os.access(sandbox, os.X_OK):
        raise ValueError("MCP requiere sandbox-exec en macOS.")
    exe = os.path.realpath(sys.executable)
    runtime = os.path.realpath(sys.base_prefix)
    paths = [
        str(root),
        runtime,
        "/System",
        "/usr/lib",
        "/usr/share",
        "/dev/null",
        "/dev/random",
        "/dev/urandom",
    ]
    profile = (
        "(version 1)(deny default)(allow process-exec (literal "
        + json.dumps(exe)
        + " "
        + json.dumps(runtime + "/Resources/Python.app/Contents/MacOS/Python")
        + '))(allow sysctl-read)(allow file-read-metadata)(allow file-read* (literal "/"))'
        + "(allow file-read* "
        + "".join("(subpath " + json.dumps(p) + ")" for p in paths)
        + ")"
    )
    bootstrap = (
        "import resource,runpy;"
        "resource.setrlimit(resource.RLIMIT_CPU,(15,15));"
        "runpy.run_path('server.py',run_name='__main__')"
    )
    return subprocess.Popen(
        [sandbox, "-p", profile, exe, "-I", "-B", "-S", "-c", bootstrap],
        cwd=root,
        env={"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
        start_new_session=True,
    )


def readable(tool):
    hints = tool.get("annotations")
    return (
        isinstance(hints, dict)
        and hints.get("readOnlyHint") is True
        and hints.get("destructiveHint", False) is False
    )


class Client:
    def __init__(self):
        self.proc = self.directory = None
        self.tools = {}
        self.source = ""
        self.last = None

    def close(self):
        self.tools.clear()
        self.last = None
        self.source = ""
        if self.proc is not None:
            proc, self.proc = self.proc, None
            proc.stdin.close()
            try:
                proc.wait(timeout=0.35)
            except subprocess.TimeoutExpired:
                pass
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None

    def connect(self, source, code):
        self.close()
        try:
            self.directory = tempfile.TemporaryDirectory()
            root = Path(self.directory.name).resolve()
            (root / "server.py").write_bytes(code)
            self.proc = start(root)
            os.set_blocking(self.proc.stdin.fileno(), False)
            self.buffer = bytearray()
            self.counter = 0
            self.source = source
            info = self.rpc(
                "initialize",
                {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "continuum-code", "version": VERSION},
                },
            )
            caps = info.get("capabilities")
            if (
                info.get("protocolVersion")
                not in (PROTOCOL, "2025-06-18", "2025-03-26")
                or not isinstance(caps, dict)
                or not isinstance(caps.get("tools"), dict)
            ):
                raise ValueError("Versión MCP incompatible o sin herramientas.")
            self.send(
                {"method": "notifications/initialized"}, time.monotonic() + TIMEOUT
            )
            page = self.rpc("tools/list", {})
            tools = page.get("tools")
            if not isinstance(tools, list) or len(tools) > 64 or page.get("nextCursor"):
                raise ValueError("Se admite una página de hasta 64 herramientas MCP.")
            for tool in tools:
                name = tool.get("name") if isinstance(tool, dict) else None
                if (
                    not isinstance(name, str)
                    or not NAME.fullmatch(name)
                    or name in self.tools
                    or not isinstance(tool.get("inputSchema"), dict)
                ):
                    raise ValueError("Herramienta MCP inválida o repetida.")
                self.tools[name] = tool
        except BaseException:
            self.close()
            raise

    def send(self, message, deadline):
        data = (
            json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False).encode()
            + b"\n"
        )
        if len(data) > MAX_FRAME:
            raise ValueError("Mensaje MCP demasiado grande.")
        fd = self.proc.stdin.fileno()
        while data:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([], [fd], [], left)[1]:
                raise ValueError("Tiempo de envío MCP agotado.")
            data = data[os.write(fd, data) :]

    def receive(self, deadline):
        fd = self.proc.stdout.fileno()
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise ValueError("Tiempo de respuesta MCP agotado.")
            chunk = os.read(fd, 8192)
            if not chunk:
                raise ValueError(
                    "Se desconectó el servidor MCP. El chat sigue disponible."
                )
            self.buffer.extend(chunk)
            if len(self.buffer) > MAX_FRAME:
                raise ValueError("Respuesta MCP demasiado grande.")
        line, _, self.buffer = self.buffer.partition(b"\n")
        return parse_json(line.decode("utf-8"))

    def rpc(self, method, params):
        deadline = time.monotonic() + TIMEOUT
        self.counter += 1
        self.send({"id": self.counter, "method": method, "params": params}, deadline)
        for _ in range(32):
            msg = self.receive(deadline)
            if msg.get("jsonrpc") != "2.0":
                break
            if "method" in msg:
                if msg["method"] == "notifications/tools/list_changed":
                    raise ValueError("Cambió el catálogo MCP. Vuelve a conectar.")
                if "id" in msg:
                    reply = (
                        {"result": {}}
                        if msg["method"] == "ping"
                        else {"error": {"code": -32601, "message": "Method not found"}}
                    )
                    self.send({"id": msg["id"], **reply}, deadline)
                continue
            if type(msg.get("id")) is not int or msg["id"] != self.counter:
                break
            if "error" in msg:
                raise ValueError(f"El servidor MCP rechazó {method}.")
            if isinstance(msg.get("result"), dict):
                return msg["result"]
            break
        raise ValueError("Respuesta MCP inesperada.")

    def allowed(self, name):
        if name not in self.tools:
            raise ValueError("Herramienta desconocida. Consulta /mcp.")
        if not readable(self.tools[name]):
            raise ValueError(
                "Bloqueada · MCP solo admite herramientas declaradas de lectura."
            )

    def call(self, name, args):
        self.allowed(name)
        self.last = None
        try:
            data = self.rpc("tools/call", {"name": name, "arguments": args})
        except BaseException:
            self.close()
            raise
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise TypeError("Resultado MCP inválido.")
        text = "\n".join(
            b["text"]
            for b in blocks
            if isinstance(b, dict)
            and b.get("type") == "text"
            and isinstance(b.get("text"), str)
        )
        text = redact(clean(text))
        if data.get("isError"):
            raise ValueError("Falló la herramienta MCP · " + text[:250])
        if not text.strip():
            raise ValueError("La herramienta no devolvió texto.")
        if len(text) > 3000:
            text = text[:3000] + "\n[resultado truncado]"
        self.last = (name, text)
        return text
