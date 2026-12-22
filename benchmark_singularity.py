"""Measure the renderer and optional installed CLI in a disposable local PTY."""

import os
import shlex
import statistics
import sys
import tempfile
import time
from pathlib import Path

from singularity import DEFAULTS, Engine


def sample(width, height, color="256", low_power=False, frames=100):
    """Fixed instants for repeatability. Only measure actual compute time."""
    engine = Engine({**DEFAULTS, "color": color, "low_power": low_power})
    start = engine.react.last
    initial = engine.draw(1, 1, width, height, now=start)
    cold = engine.elapsed
    costs = []
    for i in range(1, frames + 1):
        t = engine.elapsed
        engine.draw(1, 1, width, height, now=start + i / 20, force=True)
        costs.append((engine.elapsed - t) * 1000)
    return {
        "region": f"{width}x{height}",
        "color": engine.mode,
        "power": "low" if low_power else "normal",
        "initial_ms": round(cold * 1000, 2),
        "median_ms": round(statistics.median(costs), 2),
        "p95_ms": round(statistics.quantiles(costs, n=100)[94], 2),
        "initial_bytes": len(initial.encode()),
        "mean_delta_bytes": round((engine.bytes - len(initial.encode())) / frames),
    }


def terminal(binary, columns, lines, low_power=False):
    import pexpect

    from preferences import write

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        work = base / "work"
        work.mkdir()
        settings = base / "private"
        settings.mkdir(mode=0o700)
        write(settings / "settings.json", {"low_power": low_power})
        env = {
            **os.environ,
            "TERM_PROGRAM": "Apple_Terminal",
            "TERM": "xterm-256color",
            "NO_COLOR": "",
            "CONTINUUM_HOME": str(settings),
        }
        for key in (
            "CONTINUUM_REDUCE_MOTION",
            "CONTINUUM_SIMPLE",
            "SSH_TTY",
            "SSH_CONNECTION",
            "COLORTERM",
        ):
            env.pop(key, None)
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(work),
            env=env,
            dimensions=(lines, columns),
            timeout=10,
        )
        child.delaybeforesend = 0
        try:
            child.expect_exact("Project › ".encode())
            child.sendline(b"2")
            child.expect_exact("Mode › ".encode())
            child.sendline(b"1")
            child.expect_exact(b"Type a message")
            child.expect_exact(b"\x1b[?25h")
            data = bytearray()
            start = time.monotonic()
            while time.monotonic() - start < 2.5:
                try:
                    data.extend(child.read_nonblocking(65536, timeout=0.1))
                except pexpect.TIMEOUT:
                    pass
            duration = time.monotonic() - start
            t = time.monotonic()
            child.send(b"typed-draft")
            child.expect_exact(b"typed-draft")
            latency = time.monotonic() - t
            child.send(b"\x15/exit\r")
            child.expect_exact(b"\x1b[?1049l")
            child.expect(pexpect.EOF)
            return {
                "terminal": f"{columns}x{lines}",
                "power": "low" if low_power else "normal",
                "emitted_fps": round(data.count(b"\x1b[?25h") / duration, 1),
                "KiB/s": round(len(data) / 1024 / duration, 1),
                "draft_ms": round(latency * 1000, 2),
            }
        finally:
            child.close(force=True)


if __name__ == "__main__":
    # Only measure strings in memory. Ignore a non-interactive parent shell.
    os.environ.update(TERM="xterm-256color", NO_COLOR="", CONTINUUM_REDUCE_MOTION="")
    for size in [
        (79, 12),
        (125, 53),
        (164, 36),
        (164, 36, "truecolor"),
        (219, 55, "256", True),
        (24, 3),
    ]:
        print(sample(*size), flush=True)
    if len(sys.argv) > 1:
        executable = Path(sys.argv[1]).resolve(strict=True)
        for layout in [(80, 24), (126, 66), (165, 49), (220, 68, True)]:
            print(terminal(executable, *layout), flush=True)
