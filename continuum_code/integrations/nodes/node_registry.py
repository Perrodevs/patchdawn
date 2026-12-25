"""Global node profiles in the private session database. No networking or credentials."""

import ipaddress
import json
import math
import re
import sqlite3
from dataclasses import asdict, dataclass, replace
from urllib.parse import urlsplit

from continuum_code.integrations.mcp.mcp_client import parse_json
from continuum_code.workspace.workspace import has_secret


@dataclass(frozen=True)
class Node:
    name: str
    url: str
    timeout: int = 90
    key: str = ""
    stream: bool = True
    tools: bool = False
    context: int = 8192
    reasoning: bool = False
    cost: float | None = None
    ram: int | None = None


# ipaddress.is_private also includes documentation and reserved ranges.
_PRIVATE = tuple(
    ipaddress.ip_network(prefix)
    for prefix in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "::1/128",
        "fc00::/7",
    )
)
_INTS = {"timeout": (1, 600), "context": (512, 2097152), "ram": (0, 2**40)}
_FLAGS = ("stream", "tools", "reasoning")


def private_address(ip: str) -> bool:
    """Allow loopback, LAN and private overlay peers. Recheck the connected peer."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return any(addr in network for network in _PRIVATE)


def _name(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,31}", value)
        or has_secret(value)
    ):
        raise ValueError("Expected a short node name starting with a letter.")
    return value


def _base(url, key):
    if (
        not isinstance(url, str)
        or len(url) > 512
        or not re.fullmatch(r"[a-zA-Z0-9.:/\[\]_-]+", url)
    ):
        raise ValueError(
            "Expected an HTTP(S) base URL without credentials, query or fragment."
        )
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise ValueError("Invalid node URL.") from None
    if parts.scheme not in ("http", "https") or not host or port == 0:
        raise ValueError("Expected an HTTP(S) host and valid port.")
    authority = f"[{host}]" if ":" in host else host
    if port:
        authority += f":{port}"
    path = parts.path.removesuffix("/") or "/v1"
    if (
        parts.netloc.lower() != authority
        or "//" in parts.path
        or any(p in (".", "..") for p in path.split("/"))
        or has_secret(path)
        or has_secret(parts.netloc)
        or has_secret(host)
    ):
        raise ValueError("Invalid node host or API path.")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        addr = None
        if (
            len(host) > 253
            or re.fullmatch(
                r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*", host
            )
            or not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in host.split(".")
            )
        ):
            raise ValueError("Invalid node hostname.")
    if parts.scheme == "http":
        if key and not (addr and addr.is_loopback):
            raise ValueError("Credentials require HTTPS or numeric loopback.")
        if (
            addr
            and not private_address(host)
            or not addr
            and "." in host
            and not host.endswith((".local", ".ts.net"))
        ):
            raise ValueError("Use HTTPS outside private networks.")
    return f"{parts.scheme}://{authority}{path}"


def validate(node: Node) -> Node:
    _name(node.name)
    if not isinstance(node.key, str) or (
        node.key and not re.fullmatch(r"CONTINUUM_NODE_[A-Z0-9_]{1,64}", node.key)
    ):
        raise ValueError(
            "Use key=CONTINUUM_NODE_VAR to reference an environment variable."
        )
    for field, (lo, hi) in _INTS.items():
        value = getattr(node, field)
        if field == "ram" and value is None:
            continue
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError(f"Expected {field} between {lo} and {hi}.")
    if any(type(getattr(node, field)) is not bool for field in _FLAGS):
        raise ValueError("Expected on or off.")
    if node.cost is not None and (
        type(node.cost) not in (int, float)
        or not 0 <= node.cost <= 1e9
        or not math.isfinite(node.cost)
    ):
        raise ValueError("Expected a nonnegative USD cost per million tokens.")
    return replace(node, url=_base(node.url, node.key))


def unencrypted(node: Node) -> bool:
    """Tell if text for this node would cross a network in the clear."""
    url = urlsplit(node.url)
    if url.scheme == "https":
        return False
    try:
        return not ipaddress.ip_address(url.hostname).is_loopback
    except ValueError:
        return True


def fleet_endpoint(node: Node) -> Node:
    """Fleet can carry project text. Never send it over plaintext LAN HTTP."""
    node = validate(node)
    if unencrypted(node):
        raise ValueError("Fleet requires HTTPS or numeric loopback.")
    return node


def parse(arg: str) -> Node:
    if not arg.isprintable() or len(arg) > 1024:
        raise ValueError("Invalid node arguments.")
    words = arg.split()
    if len(words) < 2:
        raise ValueError("Use /nodes add NAME URL [option=value ...].")
    options = {}
    for word in words[2:]:
        field, _, value = word.partition("=")
        if field in options or not value:
            raise ValueError("Supply each option once with a value.")
        if field == "key":
            options[field] = value
        elif field in _FLAGS and value in ("on", "off"):
            options[field] = value == "on"
        elif field in _INTS and re.fullmatch(r"[0-9]+", value):
            options[field] = int(value)
        elif field == "cost" and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
            options[field] = float(value)
        else:
            raise ValueError("Invalid node option or value.")
    return validate(Node(*words[:2], **options))


def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS inference_nodes(
        name TEXT PRIMARY KEY COLLATE NOCASE NOT NULL, config TEXT NOT NULL)""")


def register(db, node):
    node = validate(node)
    _ensure(db)
    try:
        with db:
            db.execute(
                "INSERT INTO inference_nodes VALUES (?,?)",
                (node.name, json.dumps(asdict(node))),
            )
    except sqlite3.IntegrityError:
        raise ValueError(
            "Node name already registered. Remove it before replacing it."
        ) from None


def remove(db, name):
    _ensure(db)
    with db:
        if not db.execute(
            "DELETE FROM inference_nodes WHERE name=?", (_name(name),)
        ).rowcount:
            raise ValueError("Unknown node.")


def _decode(name, config):
    # Refuse malformed, edited or older partial entries rather than filling in defaults.
    try:
        if type(config) is not str or len(config) > 2048:
            raise ValueError
        data = parse_json(config)
        if (
            not isinstance(data, dict)
            or data.keys() != Node.__dataclass_fields__.keys()
            or data["name"] != name
        ):
            raise ValueError
        return validate(Node(**data))
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid stored node. Remove it and register again.") from None


def get(db, name):
    _ensure(db)
    row = db.execute(
        "SELECT name,config FROM inference_nodes WHERE name=?", (_name(name),)
    ).fetchone()
    if not row:
        raise ValueError("Unknown node.")
    return _decode(*row)


def nodes(db):
    _ensure(db)
    return {
        name: _decode(name, config)
        for name, config in db.execute(
            "SELECT name,config FROM inference_nodes ORDER BY name"
        )
    }
