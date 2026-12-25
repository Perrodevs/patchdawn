"""Suggest local coding models that suit this Mac.

Sizes come from the published 4-bit files. Memory and speed are estimates until
/eval measures the model here. Nothing is downloaded or sent.
"""

import ctypes
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from continuum_code.core import telemetry
from continuum_code.models import evaluation
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact

REVIEWED = "2026-12-23"
USAGE = "Use /fit, or /fit GB to preview another Mac, for example /fit 16."
GIB = 1024**3
_HUB = "https://huggingface.co/lmstudio-community/"


@dataclass(frozen=True)
class Entry:
    name: str
    key: str  # Matches installed names after normalization.
    mlx: float  # Published size in GB (10^9 bytes). Zero without an MLX file.
    gguf: float
    active: float  # Share of the weights read per token. Below 1 for experts.
    repo: str
    ollama: str = ""


# Newer and larger models first. This order is a starting point, not a benchmark.
CATALOG = (
    Entry(
        "Qwen3 Coder Next",
        "qwen3-coder-next",
        44.84,
        48.49,
        0.1,
        "Qwen3-Coder-Next-MLX-4bit",
        "qwen3-coder-next",
    ),
    Entry(
        "Qwen4 35B A3B",
        "qwen4-35b",
        32.14,
        36.08,
        0.15,
        "Qwen4-35B-A3B-MLX-4bit",
        "qwen4",
    ),
    Entry(
        "Qwen3.8 27B",
        "qwen3.8-27b",
        16.05,
        16.81,
        1,
        "Qwen3.8-27B-MLX-4bit",
        "qwen3.8:27b",
    ),
    Entry(
        "Qwen3 Coder 30B A3B",
        "qwen3-coder-30b",
        17.17,
        18.63,
        0.15,
        "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit",
        "qwen3-coder:30b",
    ),
    Entry(
        "Gemma 4 26B A4B",
        "gemma-4-26b",
        15.61,
        14.44,
        0.2,
        "gemma-4-26B-A4B-it-QAT-MLX-4bit",
        "gemma4:26b",
    ),
    Entry(
        "gpt-oss 20B", "gpt-oss-20b", 0, 12.11, 0.25, "gpt-oss-20b-GGUF", "gpt-oss:20b"
    ),
    Entry(
        "Gemma 4 12B",
        "gemma-4-12b",
        6.74,
        7.38,
        1,
        "gemma-4-12B-it-MLX-4bit",
        "gemma4:12b",
    ),
    Entry(
        "Qwen3.5 9B",
        "qwen3.5-9b",
        5.95,
        5.63,
        1,
        "Qwen3.5-9B-MLX-4bit",
        "qwen3.5:9b",
    ),
    Entry(
        "Granite 4.2 8B",
        "granite-4.2-8b",
        4.95,
        5.35,
        1,
        "granite-4.2-8b-MLX-4bit",
        "granite4.2:8b",
    ),
    Entry(
        "Qwen3.5 4B", "qwen3.5-4b", 3.03, 2.71, 1, "Qwen3.5-4B-MLX-4bit", "qwen3.5:4b"
    ),
)
# Published memory bandwidth in GB/s. Some Max chips have a slower version.
_BANDWIDTH = {
    "m1": 68,
    "m1 pro": 200,
    "m1 max": 400,
    "m1 ultra": 800,
    "m2": 100,
    "m2 pro": 200,
    "m2 max": 400,
    "m2 ultra": 800,
    "m3": 100,
    "m3 pro": 150,
    "m3 max": 400,
    "m3 ultra": 800,
    "m4": 120,
    "m4 pro": 273,
    "m4 max": 546,
    "m5": 153,
    "m5 pro": 307,
    "m5 max": 614,
}


@dataclass(frozen=True)
class Machine:
    chip: str
    memory: int  # MiB
    limit: int  # MiB that Metal can use for models.
    gpu_cores: int | None
    disk: int | None  # Free bytes on the home volume.

    @property
    def bandwidth(self):
        return _BANDWIDTH.get(self.chip.lower().removeprefix("apple ").strip())


def _chip():
    try:
        call = ctypes.CDLL(None).sysctlbyname
        value, size = ctypes.create_string_buffer(128), ctypes.c_size_t(128)
        if call(
            b"machdep.cpu.brand_string",
            value,
            ctypes.byref(size),
            None,
            ctypes.c_size_t(0),
        ):
            return ""
        return clean(value.value.decode(errors="replace"))
    except (AttributeError, OSError):
        return ""


def _metal_limit():
    """Ask Metal how many MiB this Mac recommends for GPU data."""
    try:
        metal = ctypes.CDLL("/System/Library/Frameworks/Metal.framework/Metal")
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        metal.MTLCreateSystemDefaultDevice.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        device = metal.MTLCreateSystemDefaultDevice()
        if not device:
            return None
        send = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )
        return (
            send(device, objc.sel_registerName(b"recommendedMaxWorkingSetSize"))
            // 1024**2
            or None
        )
    except (AttributeError, OSError):
        return None


def _gpu_cores():
    try:
        output = subprocess.run(
            ["/usr/sbin/ioreg", "-r", "-d", "1", "-c", "AGXAccelerator"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=2,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(rb'"gpu-core-count"\s*=\s*(\d{1,3})\b', output)
    return int(match[1]) if match else None


def share(memory):
    """Typical share of the memory that macOS lends to the GPU."""
    return round(memory * (0.67 if memory < 24 * 1024 else 0.74))


def detect():
    memory = telemetry.hardware()[0]
    if sys.platform != "darwin" or not memory:
        raise ValueError("Hardware not detected. " + USAGE)
    try:
        disk = shutil.disk_usage(Path.home()).free
    except OSError:
        disk = None
    return Machine(_chip(), memory, _metal_limit() or share(memory), _gpu_cores(), disk)


def needed_mb(size):
    """Weights, a working context and server overhead, in MiB."""
    return round(size * 1e9 / 1024**2 * 1.1 + 1500)


def verdict(needed, limit):
    if needed <= limit * 0.8:
        return "fits"
    return "tight" if needed <= limit else "too large"


def speed(entry, machine):
    """Rough tokens per second from memory bandwidth, rounded to avoid precision."""
    if not machine.bandwidth:
        return None
    value = machine.bandwidth * 0.6 / ((entry.mlx or entry.gguf) * entry.active)
    return max(5, round(value / 5) * 5) if value < 100 else 100


def normal(name):
    name = name.lower().rpartition("/")[2].replace(":", "-").replace("_", "-")
    return name.replace("gemma4", "gemma-4").replace("granite4", "granite-4")


def installed(entry, names):
    """The first installed model that belongs to a catalog entry."""
    pattern = re.compile(re.escape(entry.key) + r"(?![0-9a-z.])")
    return next((name for name in names if pattern.match(normal(name))), None)


def plan(machine, names, scores):
    """Classify the catalog. Scores maps an installed name to (passed, total)."""
    rows = []
    for entry in CATALOG:
        needed = needed_mb(entry.mlx or entry.gguf)
        name = installed(entry, names)
        rows.append(
            (entry, needed, verdict(needed, machine.limit), name, scores.get(name))
        )
    return rows


def suggestion(rows):
    """Best measured model that fits, and the first one worth trying next."""
    usable = [r for r in rows if r[2] == "fits"] or [r for r in rows if r[2] == "tight"]
    measured = [r for r in rows if r[4] and r[2] != "too large"]
    best = max(measured, key=lambda r: r[4][0] / r[4][1], default=None)
    return best, next((r for r in usable if not r[4]), None)


def download(entry, provider):
    if provider == "Ollama" and entry.ollama:
        return "ollama pull " + entry.ollama
    return "lms get " + _HUB + entry.repo


def _line(row, machine):
    entry, needed, state, name, score = row
    parts = [t("about {value:.0f} GB in use", value=needed / 1024)]
    if score:
        parts.append(t("{value}/{value2} in /eval", value=score[0], value2=score[1]))
    elif rate := speed(entry, machine):
        parts.append(
            t(
                "about {rate}{value} tokens/s",
                rate=rate,
                value="+" if rate == 100 else "",
            )
        )
    if state == "tight":
        parts.append(t("tight, close other apps"))
    parts.append(
        t("installed")
        if name
        else t("{value:.0f} GB download", value=entry.mlx or entry.gguf)
    )
    return " · ".join(parts)


def command(session, arg, yes):
    from continuum_code.models.providers import LOCAL, Model, models

    provider = session.model.provider
    if provider not in LOCAL:
        provider = "LM Studio"
    preview = arg.strip()
    if preview:
        if not re.fullmatch(r"\d{1,3}", preview) or not 8 <= int(preview) <= 512:
            raise ValueError(USAGE)
        memory = int(preview) * 1024
        machine = Machine("", memory, share(memory), None, None)
        names, scores = [], {}
    else:
        machine = detect()
        try:
            names = models(provider)
        except ValueError:
            names = []
            print(
                t(
                    "  {provider} is not running. Installed models are unknown.",
                    provider=provider,
                )
            )
        scores = {}
        for row in evaluation.latest(session.store):
            if row["provider"] == provider:
                results = json.loads(row["results"])
                scores[row["model"]] = evaluation.passed(results), len(results)
    print(
        "  "
        + " · ".join(
            part
            for part in (
                machine.chip or "Preview",
                t("{value:.0f} GB memory", value=machine.memory / 1024),
                machine.gpu_cores
                and t("{gpu_cores} GPU cores", gpu_cores=machine.gpu_cores),
                machine.disk
                and t("{value:.0f} GB free disk", value=machine.disk / GIB),
            )
            if part
        )
    )
    print(
        t(
            "  Models can use about {value:.0f} GB of memory here.",
            value=machine.limit / 1024,
        )
    )
    rows = plan(machine, names, scores)
    best, following = suggestion(rows)
    if not best and not following:
        print(t("  No listed model fits. Try a smaller model or a node. Check /nodes."))
        return
    if best:
        print(
            t(
                "\n  Best measured here · {name}\n    {best}",
                name=best[0].name,
                best=_line(best, machine),
            )
        )
    if following:
        print(
            f"\n  {t('Worth trying next') if best else t('Suggested')} · {following[0].name}"
            f"\n    {_line(following, machine)}"
        )
        if not following[3]:
            print(t("    Download it yourself · ") + download(following[0], provider))
            size = (following[0].mlx or following[0].gguf) * 1e9
            if machine.disk and machine.disk < size * 1.2:
                print(t("    Not enough free disk for this download."))
    shown = {id(r[0]) for r in (best, following) if r}
    others = [r for r in rows if id(r[0]) not in shown and r[2] != "too large"]
    if others:
        print(t("\n  Other options"))
        for row in others:
            print(f"    {row[0].name} · {_line(row, machine)}")
    if large := [r[0].name for r in rows if r[2] == "too large"]:
        print(t("\n  Too large · ") + ", ".join(large))
    unlisted = [
        name
        for name in names
        if name in scores and name not in {r[3] for r in rows if r[3]}
    ]
    for name in unlisted:
        print(
            t(
                "\n  Not in the list · {value} · {value2}/{value3} in /eval",
                value=clean(redact(name)),
                value2=scores[name][0],
                value3=scores[name][1],
            )
        )
    print(
        t(
            "\n  Estimates from a list reviewed {reviewed}. Run /eval run to measure.",
            reviewed=REVIEWED,
        )
    )
    choice = best or following
    if (
        not preview
        and choice[3]
        and Model(provider, choice[3]) != session.model
        and yes(t("Use {value} now and remember it?", value=clean(choice[3])))
    ):
        from continuum_code.core.app import remember_model

        session.model = Model(provider, choice[3])
        remember_model(session.model)
        session.prompt_tokens = None
        print(t("  ✓ Local model saved ·"), clean(session.model.name))


def local_choice(choices):
    """Estimate from RAM without running external tools or downloading models."""
    memory = telemetry.hardware()[0]
    if not memory or memory <= 0:
        return None
    # On Linux reserve at least a third for the OS and the model server.
    limit = min(share(memory), memory * 2 // 3)
    for entry in CATALOG:
        size = max(entry.mlx, entry.gguf)
        if verdict(needed_mb(size), limit) != "fits":
            continue
        for model in choices:
            if installed(entry, [model.name]):
                return model
    return None
