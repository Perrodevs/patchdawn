"""Local hardware readings. Only an explicit GPU query starts a subprocess."""

import os
import re
import subprocess

from continuum_code.core import desktop


def hardware() -> tuple[int | None, int | None, int | None]:
    """Return physical MiB, logical CPUs and the current macOS pressure level."""
    cpus = os.cpu_count()
    if not desktop.MAC:
        return desktop.memory(), cpus, None

    try:
        import ctypes

        sysctl = ctypes.CDLL(None).sysctlbyname
    except (AttributeError, ImportError, OSError):
        return None, cpus, None

    sysctl.argtypes = (
        ctypes.c_char_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_void_p,
        ctypes.c_size_t,
    )
    sysctl.restype = ctypes.c_int

    def read(name, value):
        size = ctypes.c_size_t(ctypes.sizeof(value))
        if sysctl(name, ctypes.byref(value), ctypes.byref(size), None, 0) != 0:
            return None
        if size.value != ctypes.sizeof(value):
            return None
        return value.value

    memory = read(b"hw.memsize", ctypes.c_uint64())
    pressure = read(b"kern.memorystatus_vm_pressure_level", ctypes.c_int())
    return memory // (1024**2) if memory else None, cpus, pressure


def gpu_percent() -> float | None:
    """Highest reported device utilization, or None if the driver omits it."""
    if not desktop.MAC:
        return None
    try:
        result = subprocess.run(
            ["/usr/sbin/ioreg", "-r", "-d", "1", "-c", "IOAccelerator", "-l"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=0.5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    values = re.findall(
        rb'"Device Utilization %"\s*=\s*(\d{1,3}(?:\.\d+)?)\s*(?=[,}]|$)',
        result.stdout,
        re.MULTILINE,
    )
    return max((n for n in map(float, values) if 0 <= n <= 100), default=None)
