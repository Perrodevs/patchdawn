"""Run one program without connections and with only the files it was granted.

macOS applies a sandbox-exec profile. Linux uses linux_sandbox.py, which grants
the same folders with kernel namespaces. If neither works, nothing runs.
"""

import atexit
import functools
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

LINUX = sys.platform.startswith("linux")
EXEC = "/usr/bin/sandbox-exec"
# Any program can ask macOS for the arguments and environment of another one of
# the same user. The two calls behind it are covered by different rules, and both
# are needed. Place this after every allow rule, since the last match wins.
PRIVATE_PROCESSES = (
    '(deny sysctl-read (sysctl-name-prefix "kern.proc"))'
    "(deny process-info*)(allow process-info* (target same-sandbox))"
)
# Apple's own library that runs Intel programs on a newer Mac. Nothing private in it.
ROSETTA = "/Library/Apple/usr/libexec/oah/libRosettaRuntime"
# Programs and libraries of the distribution. None of them holds user data.
SYSTEM = (
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib32",
    "/lib64",
    "/nix/store",
    "/etc/alternatives",
    "/etc/ld.so.cache",
    "/etc/localtime",
    "/etc/nsswitch.conf",
    "/etc/passwd",
    "/etc/group",
    "/etc/ssl/openssl.cnf",
    "/etc/pki/tls/openssl.cnf",
)


@functools.cache
def helper():
    """The exact start of every isolated command on Linux."""
    name = f"{__package__}.linux_sandbox"
    source = importlib.util.find_spec(name).loader.get_source(name)
    python = os.path.realpath(sys.executable)
    return (python, "-I", "-S", "-B", "-X", "utf8", "-c", source)


@functools.cache
def _mountpoint():
    # An empty folder to build the new root on. The mounts are private, so other
    # programs never see anything in it.
    folder = tempfile.mkdtemp(prefix="patchdawn-root-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return folder


def _linux(args, *, read=(), write=(), everything=None, fork=True):
    config = {
        "read": [*SYSTEM, *map(str, read)],
        "write": [*map(str, write)],
        "everything": everything,
        "fork": fork,
        "root": _mountpoint(),
        "parent": os.getpid(),
    }
    return [*helper(), json.dumps(config), *map(str, args)]


def wrap(profile, args, env, **grants):
    """Return the command and environment that run `args` in isolation."""
    if not LINUX:
        if os.path.exists(ROSETTA):
            profile += f'(allow file-read* (literal "{ROSETTA}"))'
        return [EXEC, "-p", profile, *map(str, args)], env
    # The program's variables must not affect the helper that isolates it.
    marked = {"PATCHDAWN_RUN_" + key: value for key, value in env.items()}
    return _linux(args, **grants), marked


@functools.cache
def _linux_problem():
    try:
        result = subprocess.run(
            _linux([]),
            env={},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    if not result.returncode:
        return ""
    text = (
        result.stderr.decode(errors="replace")
        .strip()
        .removeprefix("Isolation failed: ")
    )
    return text[-200:] or f"exit status {result.returncode}"


def problem():
    """Say why programs cannot be isolated here, or return an empty text."""
    if LINUX:
        found = _linux_problem()
        return found and (
            f"This Linux cannot isolate programs ({found}). It needs kernel 5.12 or "
            "later and unprivileged user namespaces."
        )
    return "" if os.access(EXEC, os.X_OK) else "This Mac lacks sandbox-exec."


def isolated(args):
    """Tell whether a command is exactly the Linux helper, which has no network."""
    return LINUX and tuple(args[: len(helper())]) == helper()
