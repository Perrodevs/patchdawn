"""Shortcuts and local, read-only destination diagnostics."""

import ipaddress
import os
import subprocess
from urllib.parse import urlsplit

from continuum_code.core import desktop
from continuum_code.integrations.nodes import node_registry
from continuum_code.models import providers
from continuum_code.security import network
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, redact


def copy_reply(history):
    text = next(
        (
            m["content"]
            for m in reversed(history)
            if m.get("kind") == "reply" and m["role"] == "assistant"
        ),
        None,
    )
    if not text:
        raise ValueError("No saved reply to copy.")
    desktop.copy(redact(clean(text)))
    print(t("  Copied the last reply."))


def listeners(port):
    # Local socket metadata only. Do not connect to other machines or
    # interpret a bind address as proof of reachability from another device.
    try:
        result = subprocess.run(
            ["/usr/sbin/lsof", "-nP", "-a", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fn"],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "listener check unavailable"
    names = [
        line[1:].rsplit(":", 1)[0].strip("[]")
        for line in result.stdout.splitlines()
        if line.startswith("n") and line.endswith(":" + str(port))
    ]
    if not names:
        return "no visible listener"
    for host in names:
        if host == "*":
            return "Warning · listening beyond localhost. Restrict the server to 127.0.0.1."
        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            return "listener address unknown"
        if not local:
            return "Warning · listening beyond localhost. Restrict the server to 127.0.0.1."
    return "visible listeners on loopback only"


def privacy(session):
    yield t("  Model connections · offline mode ") + (
        t("on") if network.active() else t("off")
    )
    yield t(
        "  Active · {provider} · {name}",
        provider=clean(session.model.provider),
        name=clean(session.model.name),
    )
    yield t("  Local models receive the prompt, preferences and chat history.")
    if not session.profile.chat:
        yield t("  Project profiles may include relevant source, rules and decisions.")
    for name, port in providers.LOCAL.items():
        yield f"  {name} · 127.0.0.1:{port} · {said(listeners(port))}"
    yield t("  External requests require approval. Review the actual message preview.")
    for name, (_, key) in providers.CLOUD.items():
        if not os.getenv(key) and name != session.model.provider:
            continue
        try:
            dest, _ = providers.endpoint(name)
            yield f"  {name} · {clean(dest.hostname)}"
        except ValueError:
            yield t("  {name} · endpoint unavailable", name=name)
    for node in node_registry.nodes(session.store.db).values():
        dest = urlsplit(node.url)
        yield t(
            "  Node {name} · {scheme}://{hostname}",
            name=clean(node.name),
            scheme=dest.scheme,
            hostname=clean(dest.hostname),
        )
    yield t("  This lists model destinations, not an audit of plugins or other apps.")
