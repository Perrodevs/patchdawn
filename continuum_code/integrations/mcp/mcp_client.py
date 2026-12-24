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

from continuum_code.integrations.mcp.mcp_schema import (
    _check_json,
    check_schema,
    validate,
)
from continuum_code.security import sandbox
from continuum_code.security.sandbox import PRIVATE_PROCESSES
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean, redact

PROTOCOL = "2025-11-25"
SUPPORTED = (PROTOCOL, "2025-06-18", "2025-03-26", "2024-11-05")
MAX_FRAME = 256 * 1024
TIMEOUT = 8
# Large packages and calls to a website take longer.
THIRD_PARTY = 45
NAME = re.compile(r"[a-zA-Z0-9_.-]{1,128}")


def parse_json(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON key.")
        return obj

    try:
        obj = json.loads(raw, object_pairs_hook=unique)
        # Reject non-finite numbers and unpaired surrogates before display.
        json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid MCP JSON.") from exc
    if not isinstance(obj, dict):
        raise TypeError("Expected a JSON object.")
    return obj


def demo_source():
    name = f"{__package__}.mcp_demo"
    return importlib.util.find_spec(name).loader.get_source(name).encode()


def start(root):
    if found := sandbox.problem():
        raise ValueError("MCP needs isolation. " + found)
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
        + PRIVATE_PROCESSES
    )
    bootstrap = (
        "import resource,runpy;"
        "resource.setrlimit(resource.RLIMIT_CPU,(15,15));"
        "runpy.run_path('server.py',run_name='__main__')"
    )
    command, env = sandbox.wrap(
        profile,
        [exe, "-I", "-B", "-S", "-c", bootstrap],
        {"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
        read=(root, runtime),
    )
    return subprocess.Popen(
        command,
        cwd=root,
        env=env,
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
        self.proc = self.directory = self.stop = None
        self.third_party = False
        self.timeout = TIMEOUT
        self.tools = {}
        self.source = self.protocol = ""
        self.buffer = bytearray()
        self.last = None

    def close(self):
        self.tools.clear()
        self.last = None
        self.source = self.protocol = ""
        self.third_party = False
        self.timeout = TIMEOUT
        self.buffer.clear()
        if self.proc is not None:
            proc, self.proc = self.proc, None
            proc.stdin.close()
            try:
                proc.wait(timeout=0.35)
            except subprocess.TimeoutExpired:
                pass
            finally:
                stop, self.stop = self.stop, None
                if stop:
                    # It may have started other programs. End all of them.
                    stop()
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
            self.handshake(source)
        except BaseException:
            self.close()
            raise

    def open(self, name, directory, launch):
        """Connect an installed server that the user approved with its limits."""
        self.close()
        self.directory = directory
        try:
            self.proc, self.stop = launch()
            self.third_party = True
            self.timeout = THIRD_PARTY
            self.handshake(name)
        except BaseException:
            self.close()
            raise

    def handshake(self, source):
        os.set_blocking(self.proc.stdin.fileno(), False)
        self.buffer = bytearray()
        self.counter = 0
        self.source = source
        info = self.rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "patchdawn", "version": VERSION},
            },
        )
        caps = info.get("capabilities")
        if (
            info.get("protocolVersion") not in SUPPORTED
            or not isinstance(caps, dict)
            or not isinstance(caps.get("tools"), dict)
        ):
            raise ValueError("Unsupported MCP version or missing tools.")
        self.protocol = info["protocolVersion"]
        self.send(
            {"method": "notifications/initialized"}, time.monotonic() + self.timeout
        )
        page = self.rpc("tools/list", {})
        tools = page.get("tools")
        if not isinstance(tools, list) or len(tools) > 64 or page.get("nextCursor"):
            raise ValueError("Only one page of up to 64 MCP tools is supported.")
        for tool in tools:
            name = tool.get("name") if isinstance(tool, dict) else None
            if (
                not isinstance(name, str)
                or not NAME.fullmatch(name)
                or name in self.tools
                or not isinstance(tool.get("inputSchema"), dict)
            ):
                raise ValueError("Invalid or duplicate MCP tool.")
            self.tools[name] = tool

    def send(self, message, deadline):
        data = (
            json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False).encode()
            + b"\n"
        )
        if len(data) > MAX_FRAME:
            raise ValueError("MCP message too large.")
        fd = self.proc.stdin.fileno()
        while data:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([], [fd], [], left)[1]:
                raise ValueError("MCP send timed out.")
            data = data[os.write(fd, data) :]

    def receive(self, deadline):
        fd = self.proc.stdout.fileno()
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise ValueError("MCP response timed out.")
            chunk = os.read(fd, 8192)
            if not chunk:
                raise ValueError("MCP server disconnected. Chat remains available.")
            self.buffer.extend(chunk)
            if len(self.buffer) > MAX_FRAME:
                raise ValueError("MCP response too large.")
        line, _, self.buffer = self.buffer.partition(b"\n")
        return parse_json(line.decode("utf-8"))

    def rpc(self, method, params):
        deadline = time.monotonic() + self.timeout
        self.counter += 1
        self.send({"id": self.counter, "method": method, "params": params}, deadline)
        for _ in range(32):
            msg = self.receive(deadline)
            if msg.get("jsonrpc") != "2.0":
                break
            if "method" in msg:
                if msg["method"] == "notifications/tools/list_changed":
                    raise ValueError("MCP catalog changed. Reconnect.")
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
                raise ValueError(f"MCP server rejected {method}.")
            if isinstance(msg.get("result"), dict):
                return msg["result"]
            break
        raise ValueError("Unexpected MCP response.")

    def allowed(self, name):
        if name not in self.tools:
            raise ValueError("Unknown tool. See /mcp.")
        if self.third_party:
            # Its limits are enforced by the sandbox, and each call is reviewed.
            return
        if not readable(self.tools[name]):
            raise ValueError("Blocked · MCP only supports declared read-only tools.")

        check_schema(self.tools[name].get("inputSchema"))

    def check_arguments(self, name, args):
        self.allowed(name)
        if self.third_party:
            # Servers use rules this subset does not know and check them themselves.
            _check_json(args, 12)
            fields = self.tools[name]["inputSchema"].get("required", [])
            if isinstance(fields, list) and (
                lost := [f for f in fields if f not in args]
            ):
                raise ValueError("Missing arguments · " + ", ".join(map(str, lost)))
            return
        validate(self.tools[name]["inputSchema"], args)

    def call(self, name, args):
        self.last = None
        self.check_arguments(name, args)
        try:
            data = self.rpc("tools/call", {"name": name, "arguments": args})
        except BaseException:
            self.close()
            raise
        blocks = data.get("content")
        if (
            not isinstance(blocks, list)
            or type(data.get("isError", False)) is not bool
            or any(
                not isinstance(b, dict)
                or b.get("type") != "text"
                or not isinstance(b.get("text"), str)
                for b in blocks
            )
        ):
            self.close()
            raise ValueError("Invalid or unsupported MCP result. Disconnected.")
        text = "\n".join(b["text"] for b in blocks)
        text = redact(clean(text))
        if data.get("isError"):
            raise ValueError("MCP tool failed · " + text[:250])
        if not text.strip():
            raise ValueError("Tool returned no text.")
        if len(text) > 3000:
            text = text[:3000] + "\n[result truncated]"
        self.last = (name, text)
        return text
