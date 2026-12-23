"""Read one operator-approved sample from an optional node telemetry agent."""

import json
import time

from continuum_code.integrations.nodes import node_transport
from continuum_code.integrations.nodes.node_registry import Node


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _readings(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        raise ValueError
    if data.pop("version") != 1:
        raise ValueError
    stamp = data.pop("timestamp", None)
    now = time.time()
    if type(stamp) not in (int, float) or not now - 60 <= stamp <= now + 5:
        raise ValueError

    lines = []
    for key, label in (("ram", "RAM"), ("storage", "Storage")):
        used, total = key + "_used_mib", key + "_total_mib"
        if used in data or total in data:
            n, capacity = data.pop(used, None), data.pop(total, None)
            if (
                type(n) is not int
                or type(capacity) is not int
                or not 0 < capacity <= 2**40
                or not 0 <= n <= capacity
            ):
                raise ValueError
            lines.append(f"{label} · {n} / {capacity} MiB used")
    for key, label, low, high, unit in (
        ("cpu_percent", "CPU", 0, 100, "%"),
        ("gpu_percent", "GPU", 0, 100, "%"),
        ("cpu_temp_c", "CPU temperature", -100, 200, " °C"),
        ("gpu_temp_c", "GPU temperature", -100, 200, " °C"),
    ):
        if key in data:
            value = data.pop(key)
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError
            lines.append(f"{label} · {value:.1f}{unit}")
    if "active_requests" in data:
        count = data.pop("active_requests")
        if type(count) is not int or not 0 <= count <= 2**31 - 1:
            raise ValueError
        lines.append(f"Active requests · {count}")
    if data or not lines:
        raise ValueError
    return lines


def sample(node: Node) -> list[str]:
    """Display only current readings. Never echo server text or profile estimates."""
    raw = node_transport.metrics(node)
    try:
        return _readings(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (ValueError, RecursionError):
        raise ValueError(
            "Invalid or stale node telemetry. Check protocol v1 and clocks."
        ) from None
