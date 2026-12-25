"""Bounded, direct HTTP(S) to explicitly selected inference nodes."""

import atexit
import http.client
import ipaddress
import json
import os
import re
import select
import socket
import threading
import time
from contextlib import suppress
from contextvars import ContextVar
from urllib.parse import urlsplit

from continuum_code.core import task_resources, usage
from continuum_code.integrations.mcp.mcp_client import parse_json
from continuum_code.integrations.nodes.node_registry import (
    fleet_endpoint,
    private_address,
    validate,
)
from continuum_code.security import network
from continuum_code.workspace.workspace import clean, has_credential, has_secret

LIMIT = 2_000_000
MAX_CONNECTIONS = 8
_lock = threading.Lock()
_active = set()
# Fleet workers set this for a single attempt. Capture before crossing threads.
fleet_id = ContextVar("fleet_id", default=None)
_idle = {}


def close(node=None):
    """Interrupt pending requests and forget cached sockets, including on exit."""
    with _lock:
        for key in list(_idle):
            if node is None or key[0] == node.name:
                _idle.pop(key)[0].close()
        for job in _active:
            if node is None or job.key[0] == node.name:
                job.cancel()


atexit.register(close)


class _Failure(ValueError):
    """Errors with no remote body, model, URL or credential."""


def _key(node, dest):
    if not node.key:
        return {}
    if dest.scheme != "https":
        try:
            allowed = ipaddress.ip_address(dest.hostname).is_loopback
        except ValueError:
            allowed = False
        if not allowed:
            raise _Failure("Node authentication requires HTTPS or numeric loopback.")
    value = os.getenv(node.key, "")
    if not (
        8 <= len(value) <= 8192
        and value.isascii()
        and value.isprintable()
        and not any(c.isspace() for c in value)
    ):
        raise _Failure("Node credential unavailable or invalid.")
    return {"Authorization": "Bearer " + value}


def _framing(response):
    lengths = response.headers.get_all("Content-Length", [])
    encodings = response.headers.get_all("Transfer-Encoding", [])
    if encodings and (lengths or len(encodings) != 1 or not response.chunked):
        raise _Failure("Ambiguous node response framing.")
    if lengths:
        value = lengths[0].strip()
        if (
            len(lengths) != 1
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > 12
            or not response.length
        ):
            raise _Failure("Invalid node response length.")


class _Request:
    def __init__(
        self, node, body, parse, *, metrics=False, embeddings=False, stopping=False
    ):
        self.node = node
        self.dest = urlsplit(node.url)
        self.key = (node.name, node.url, node.key)
        self.body = body
        self.post_path = "/embeddings" if embeddings else "/chat/completions"
        if stopping:
            self.post_path = "/continuum/cancel"
        self.attempt = fleet_id.get() if self.post_path == "/chat/completions" else None
        self.get_path = "/continuum/metrics" if metrics else "/models"
        self.parse = parse
        self.done = threading.Event()
        self.cancelled = False
        self.sock = None
        self.result = None
        self.error = "Node disconnected or invalid response."
        # Cancellation carries only the opaque ID. It still needs a short,
        # bounded chance to reach the operator after an inference budget expires.
        timeout = (
            min(2, node.timeout) if stopping else task_resources.timeout(node.timeout)
        )
        self.deadline = time.monotonic() + timeout

    def remaining(self):
        left = self.deadline - time.monotonic()
        if self.cancelled or left <= 0:
            raise _Failure("Node request timed out or cancelled.")
        return left

    def cancel(self):
        self.cancelled = True
        sock = self.sock
        if sock is not None:
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
        self.done.set()

    def connect(self):
        host = self.dest.hostname
        port = self.dest.port
        if self.dest.scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=self.remaining())
            conn.connect()
            self.sock = conn.sock
            return conn
        # Resolve once, validate the actual address, and dial that numeric
        # address. Never re-resolve the name after checking it.
        conn = http.client.HTTPConnection(host, port, timeout=self.remaining())
        for family, kind, proto, _, addr in socket.getaddrinfo(
            host, conn.port, type=socket.SOCK_STREAM
        ):
            if not private_address(addr[0]):
                continue
            timeout = self.remaining()
            self.sock = socket.socket(family, kind, proto)
            try:
                self.sock.settimeout(timeout)
                self.sock.connect(addr)
                if private_address(self.sock.getpeername()[0]):
                    conn.sock = self.sock
                    return conn
            except OSError:
                pass
            self.sock.close()
        raise _Failure("No reachable private HTTP address. Check /nodes status.")

    def run(self):
        conn = None
        try:
            headers = _key(self.node, self.dest)
            if self.body is not None:
                headers["Content-Type"] = "application/json"
                headers["Accept"] = (
                    "text/event-stream"
                    if self.node.stream and self.post_path == "/chat/completions"
                    else "application/json"
                )
                if self.attempt:
                    headers["X-PatchDawn-Request-Id"] = self.attempt
            with _lock:
                conn, idle = _idle.pop(self.key, (None, 0))
            # An idle socket has nothing to read unless the server closed it.
            # Check before sending, since a failed POST must never be replayed.
            if conn and (
                time.monotonic() - idle > 30 or select.select([conn.sock], [], [], 0)[0]
            ):
                conn.close()
                conn = None
            for attempt in range(2):
                reused = conn is not None
                if not reused:
                    conn = self.connect()
                self.sock = conn.sock
                self.sock.settimeout(self.remaining())
                try:
                    method, suffix = (
                        ("GET", self.get_path)
                        if self.body is None
                        else ("POST", self.post_path)
                    )
                    conn.request(
                        method, self.dest.path.rstrip("/") + suffix, self.body, headers
                    )
                    response = conn.getresponse()
                except (ConnectionError, http.client.RemoteDisconnected):
                    if not reused or attempt or self.body is not None:
                        raise
                    conn.close()
                    conn = None
                    continue
                with response:
                    if response.status != 200:
                        raise _Failure(
                            f"Node HTTP {response.status}. Check /nodes status."
                        )
                    _framing(response)
                    value = self.parse(response)
                    self.remaining()
                    self.result = value
                    if response.isclosed() and conn.sock and not response.will_close:
                        with _lock:
                            if (
                                not self.cancelled
                                and len(_idle) < MAX_CONNECTIONS
                                and self.key not in _idle
                            ):
                                _idle[self.key] = conn, time.monotonic()
                                conn = None
                return
        except _Failure as exc:
            self.error = str(exc)
        except TimeoutError:
            self.error = "Node request timed out."
        except (
            OSError,
            ValueError,
            TypeError,
            RecursionError,
            OverflowError,
            http.client.HTTPException,
        ):
            pass
        finally:
            if conn:
                conn.close()
            with _lock:
                _active.discard(self)
                self.done.set()

    def wait(self):
        if self.dest.hostname != "127.0.0.1" or self.dest.port not in network.PORTS:
            network.require("Node " + self.node.name)
        with _lock:
            if len(_active) >= MAX_CONNECTIONS:
                raise _Failure("Node request capacity reached. Retry later.")
            _active.add(self)
            try:
                threading.Thread(
                    target=self.run, daemon=True, name="continuum-node"
                ).start()
            except BaseException:
                _active.discard(self)
                raise
        try:
            if not self.done.wait(self.remaining()):
                raise _Failure("Node request timed out.")
        except BaseException:
            with _lock:
                if self in _active:
                    self.cancel()
            raise
        if self.cancelled:
            raise _Failure("Node request cancelled.")
        if self.result is None:
            raise _Failure(self.error)
        return self.result


def _models(response):
    from continuum_code.models.providers import usable_model

    data = response.read(LIMIT + 1)
    if len(data) > LIMIT or response.length:
        raise _Failure("Incomplete or oversized node catalog.")
    obj = parse_json(data.decode("utf-8"))
    items = obj.get("data") if isinstance(obj, dict) else None
    if not isinstance(items, list) or len(items) > 4096:
        raise _Failure("Invalid node catalog.")
    return list(
        dict.fromkeys(
            m["id"]
            for m in items
            if isinstance(m, dict)
            and usable_model(m.get("id"))
            and not m.get("remote_model")
            and not m.get("remote_host")
        )
    )


def models(node):
    return _Request(validate(node), None, _models).wait()


def cancel_job(node, attempt):
    """Optional cancellation extension. Only an exact positive receipt counts."""
    if not isinstance(attempt, str) or not re.fullmatch("[0-9a-f]{32}", attempt):
        raise ValueError("Invalid fleet attempt.")

    def receipt(response):
        data = response.read(1025)
        if (
            len(data) > 1024
            or response.length
            or response.headers.get_content_type() != "application/json"
        ):
            raise _Failure("Invalid cancellation receipt.")
        obj = parse_json(data.decode("utf-8"))
        return (
            isinstance(obj, dict)
            and set(obj) == {"id", "cancelled"}
            and obj["id"] == attempt
            and obj["cancelled"] is True
        )

    return _Request(
        fleet_endpoint(node),
        json.dumps({"id": attempt}).encode(),
        receipt,
        stopping=True,
    ).wait()


def metrics(node) -> bytes:
    """Read one small snapshot at the registered base, with normal node policy."""

    def read(response):
        limit = 8192
        data = response.read(limit + 1)
        if len(data) > limit or response.length:
            raise _Failure("Incomplete or oversized node snapshot.")
        if response.headers.get_content_type() != "application/json":
            raise _Failure("Expected a JSON node snapshot.")
        return data

    return _Request(validate(node), None, read, metrics=True).wait()


def local_embeddings(model, texts):
    """One approved loopback request with a total deadline and no redirects."""
    from continuum_code.integrations.nodes.node_registry import Node

    def read(response):
        payload = response.read(LIMIT + 1)
        if len(payload) > LIMIT or response.length:
            raise _Failure("Incomplete or oversized embedding response.")
        return parse_json(payload.decode("utf-8"))

    node = Node(
        "local-embeddings", "http://127.0.0.1:1234/v1", timeout=20, stream=False
    )
    body = json.dumps({"model": model, "input": texts}).encode()
    return _Request(node, body, read, embeddings=True).wait()


def _check_content(content, schema):
    # Inspect decoded values, including Unicode escapes inside JSON tool arguments.
    pending = [parse_json(content) if schema else content]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and has_secret(clean(value)):
            raise _Failure("Sensitive node response rejected.")


def chat(node, model_name, messages, schema, limit):
    from continuum_code.integrations.nodes.node_stream import parse
    from continuum_code.models.providers import usable_model

    node = fleet_endpoint(node) if fleet_id.get() else validate(node)
    if not usable_model(model_name):
        raise ValueError("Unsupported node model.")
    data = {
        "model": model_name,
        "messages": messages,
        "max_tokens": limit,
        "stream": node.stream,
        "temperature": 0,
    }
    if not node.reasoning and "qwen3.5" in model_name.lower():
        # Qwen through LM Studio can otherwise put schema-constrained output
        # entirely in reasoning_content, leaving no final answer to validate.
        data["reasoning_effort"] = "none"
    if node.tools and schema:
        tool = {
            "name": "submit_result",
            "description": "Return the structured answer.",
            "parameters": schema,
        }
        data["tools"] = [{"type": "function", "function": tool}]
        # A single available function makes "required" unambiguous. LM Studio
        # rejects the named object form used by some other providers.
        data["tool_choice"] = "required"
    elif schema:
        data["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "proposal", "schema": schema},
        }
    if any(has_credential(clean(item["content"])) for item in messages):
        raise ValueError("Sensitive node request rejected.")
    body = json.dumps(data, allow_nan=False, ensure_ascii=False).encode()
    if len(body) > LIMIT:
        raise ValueError("Node request is too large.")
    started = time.monotonic()
    try:
        result = _Request(
            node, body, lambda r: parse(r, node.stream, bool(node.tools and schema))
        ).wait()
        try:
            _check_content(result["choices"][0]["message"]["content"], schema)
        except (ValueError, TypeError, RecursionError):
            raise ValueError("Invalid or sensitive node response.") from None
        usage.record(result, "Node " + node.name, data.get("model", ""))
        return result
    finally:
        task_resources.record_latency(started)
