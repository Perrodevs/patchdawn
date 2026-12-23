"""Measure the renderer and optional installed CLI in a disposable local PTY."""

import os
import shlex
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from continuum_code.terminal.sky_ui import header_height
from continuum_code.worlds.engine.singularity import DEFAULTS, WR124, Engine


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


def reactive(theme=WR124, color="256", columns=254, lines=66):
    """Replay equal 50 ms steps. Report scheduled gaps separately from CPU time."""
    height = lines - 5
    engine = Engine(dict(DEFAULTS, theme=theme, color=color))
    frame = {"chat": True, "inset": header_height(columns, height), "force": True}
    start = engine.react.last
    engine.draw(1, 1, columns, height, now=start, **frame)
    states = {1: "THINKING", 31: "EXECUTING", 61: "SUCCESS", 81: "IDLE"}
    gaps, sizes, costs = [], [], []
    for i in range(1, 121):
        now = start + i / 20
        if i in states:
            engine.react.set(states[i])
            engine.react.since = now
        prior = engine.elapsed
        output = engine.draw(1, 1, columns, height, now=now, **frame)
        costs.append((engine.elapsed - prior) * 1000)
        gaps.append((engine.due - now) * 1000)
        sizes.append(len(output.encode()))
    return {
        "chat": theme,
        "terminal": f"{columns}x{lines}",
        "color": engine.mode,
        "compute_p95_ms": round(statistics.quantiles(costs, n=100)[94], 2),
        "peak_scheduled_gap_ms": round(max(gaps), 2),
        "mean_delta_bytes": round(statistics.mean(sizes)),
        "peak_delta_bytes": max(sizes),
    }


def counters(pid):
    """Sample the CLI process only. ps reports cumulative CPU time and RSS in KiB."""
    cpu, rss = subprocess.check_output(
        ["/bin/ps", "-p", str(pid), "-o", "time=", "-o", "rss="], text=True
    ).split()
    seconds = 0.0
    for part in cpu.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds, int(rss) / 1024


def terminal(binary, columns, lines, low_power=False, *, chat=False, focus=False):
    import pexpect

    from continuum_code.terminal.preferences import write

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        work = base / "work"
        work.mkdir()
        settings = base / "private"
        settings.mkdir(mode=0o700)
        write(
            settings / "settings.json",
            {"low_power": low_power, **({"focus": True} if focus else {})},
        )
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
            if chat:
                child.sendline(b"/status")
                child.expect_exact(b"pending")
                child.expect_exact(b"Type a message")

            def drain(seconds):
                data = bytearray()
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    try:
                        data.extend(child.read_nonblocking(65536, timeout=0.08))
                    except pexpect.TIMEOUT:
                        pass
                return data

            drain(1.5)
            cpu, rss = counters(child.pid)
            start = time.monotonic()
            data = drain(4)
            duration = time.monotonic() - start
            total, final = counters(child.pid)
            samples = []
            for n in range(20):
                draft = f"typed-draft-{n:02}".encode()
                t = time.monotonic()
                child.send(b"\x15" + draft)
                child.expect_exact(draft)
                samples.append(1000 * (time.monotonic() - t))
            child.send(b"\x15/exit\r")
            child.expect_exact(b"\x1b[?1049l")
            child.expect(pexpect.EOF)
            return {
                "terminal": f"{columns}x{lines}",
                "power": "low" if low_power else "normal",
                "emitted_fps": round(data.count(b"\x1b[?25h") / duration, 1),
                "KiB/s": round(len(data) / 1024 / duration, 1),
                "scene": "focus" if focus else "chat" if chat else "welcome",
                "cpu_percent": round(100 * (total - cpu) / duration, 2),
                "rss_MiB": [round(rss, 1), round(final, 1)],
                "draft_median_ms": round(statistics.median(samples), 2),
                "draft_p95_ms": round(sorted(samples)[18], 2),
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
        (262, 64),
    ]:
        print(sample(*size), flush=True)
    for color in ("256", "truecolor"):
        print(reactive(color=color), flush=True)
    if len(sys.argv) > 1:
        executable = Path(sys.argv[1]).resolve(strict=True)
        for layout in [(80, 24), (126, 66), (165, 49), (220, 68, True)]:
            print(terminal(executable, *layout), flush=True)
        for mode in ({"chat": True}, {"chat": True, "focus": True}):
            print(terminal(executable, 165, 49, **mode), flush=True)
