"""Offline mode. While it is on, only the local model server can be reached.

A Python audit hook sees every connection, name lookup and new program in this
process, including those from code added later. It cannot be removed once set,
and it reads the setting each time, so a change reaches every open window.
"""

import os
import re
import socket
import subprocess
import sys
import threading
from contextlib import suppress

from continuum_code.core import desktop
from continuum_code.memory.session_schema import home, location
from continuum_code.security import sandbox
from continuum_code.terminal.language import t

# LM Studio and Ollama. Any other port on this Mac could lead elsewhere, for
# example through an SSH tunnel.
PORTS = (1234, 11434)
NAME = "offline"
USAGE = "Use /offline, /offline on or /offline off."
OFF = "Offline mode is on. "
LOOKUPS = {
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.getnameinfo",
}
CONNECTIONS = {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.bind"}
PROGRAMS = {"subprocess.Popen", "os.posix_spawn"}
SHELLS = {"os.system", "os.exec", "os.spawn"}
EVENTS = LOOKUPS | CONNECTIONS | PROGRAMS | SHELLS
SANDBOX = sandbox.EXEC
# macOS tools the app starts itself, with fixed arguments and no connections.
TOOLS = {
    "/usr/bin/caffeinate",
    "/usr/bin/lsappinfo",
    "/usr/bin/pmset",
    "/usr/bin/osascript",
    "/usr/sbin/ioreg",
    "/usr/sbin/lsof",
    "/bin/ps",
}
# Apple's optional container tool, where its installers put it.
CONTAINERS = ("/usr/local/bin/container", "/opt/homebrew/bin/container")
# Waits beside a run. If PatchDawn disappears, its pipe closes and the machine is
# deleted. The tool may still be creating it, so try for a few seconds.
WATCH = 'read -r _ && exit 0; for _ in 1 2 3 4 5; do "$0" delete --force "$1"; sleep 2; done'
_installed = False
_lock = threading.Lock()
_setting = threading.local()


class OfflineError(ValueError):
    """Refused before anything left this computer."""


def _enabled():
    if os.environ.get("CONTINUUM_OFFLINE", "") not in ("", "0"):
        return True
    try:
        # Reading the setting must not create the data folder.
        return os.path.lexists(location()) and os.path.lexists(home() / NAME)
    except (OSError, ValueError):
        # An unreadable setting cannot show that connections are allowed.
        return True


def active():
    """Tell whether offline mode is on, and guard this process if so."""
    if not _enabled():
        return False
    guard()
    return True


def guard():
    """Watch this process from now on, so another window can turn the mode on."""
    global _installed
    with _lock:
        if not _installed:
            sys.addaudithook(_audit)
            _installed = True


def _local(host, port):
    return host == "127.0.0.1" and port in PORTS


def _isolated(args):
    """Accept sandbox-exec only with a profile that leaves out every connection."""
    if len(args) < 3 or args[1] != "-p":
        return False
    profile = str(args[2])
    if re.search(r"\(\s*allow\s[^()]*network", profile):
        return False
    return "(deny default)" in profile or "(deny network*)" in profile


def _contained(args):
    """Accept a machine only without a network, and questions that stay local."""
    if args[1:4] == ["run", "--network", "none"]:
        return args.count("--network") == 1 and "--ssh" not in args
    local = (["system", "status"], ["image", "inspect"], ["delete", "--force"])
    return args[1:3] in local or args[1:2] == ["inspect"]


def _program(path, args):
    path = os.fsdecode(path)
    args = [os.fsdecode(a) for a in args] if isinstance(args, (list, tuple)) else []
    if path == SANDBOX:
        return _isolated(args)
    if sandbox.isolated(args):
        return True
    if path in (desktop.NOTIFY, *(command[0] for command in desktop.COPY)):
        return True
    if path == desktop.REVEAL:
        # A local folder only. A web address would open the browser.
        return len(args) == 2 and os.path.isabs(args[1])
    # Reveal a file in Finder. Without -R, open could load a web address.
    if path in CONTAINERS:
        return _contained(args)
    if path == "/bin/sh":
        return len(args) == 5 and args[1:3] == ["-c", WATCH] and args[3] in CONTAINERS
    return path in TOOLS or (path == "/usr/bin/open" and args[1:2] == ["-R"])


def _trial(event, args):
    """Accept only the trial of doctor mode, which starts in offline mode too."""
    from continuum_code.core import selftest

    return (
        event == "subprocess.Popen"
        and list(args[1]) == selftest.arguments()
        and (args[3] or {}).get("CONTINUUM_OFFLINE") == "1"
    )


def _audit(event, args):
    # Called for every import and file too, so leave at once when unrelated.
    if event not in EVENTS or getattr(_setting, "busy", False):
        return
    _setting.busy = True
    try:
        if not _enabled():
            return
        if event in CONNECTIONS:
            address = args[1]
            if (
                event == "socket.connect"
                and isinstance(address, tuple)
                and _local(*address[:2])
            ):
                return
            raise OfflineError(OFF + "Connection refused. Nothing was sent.")
        if event in LOOKUPS:
            if event == "socket.getaddrinfo" and _local(*args[:2]):
                return
            raise OfflineError(OFF + "Name lookup refused. Nothing was sent.")
        if event in PROGRAMS and (_program(args[0], args[1]) or _trial(event, args)):
            return
        raise OfflineError(OFF + "This program could connect, so it did not start.")
    finally:
        _setting.busy = False


def require(name):
    """Refuse a remote service early, including over a connection opened before."""
    if active():
        raise OfflineError(
            f"{OFF}{name} was not contacted. Choose a local model with /setup, or use "
            "/offline off."
        )


# Command ----------------------------------------------------------------------


def _open_connections():
    """Ask the system, not this program, which connections this process has open."""
    if not desktop.MAC:
        names = desktop.connections()
        allowed = tuple(f"->127.0.0.1:{port}" for port in PORTS)
        return names, [name for name in names if not name.endswith(allowed)]
    result = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-p", str(os.getpid()), "-Fftn"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={},
        timeout=5,
        check=False,
    )
    text = result.stdout.decode(errors="replace")
    # Every process has a working folder. Without it the list is not complete.
    if "fcwd\n" not in text:
        raise OSError("lsof failed")
    names = re.findall(r"(?m)^tIPv[46]\nn(.+)$", text)
    allowed = tuple(f"->127.0.0.1:{port}" for port in PORTS)
    return names, [name for name in names if not name.endswith(allowed)]


def _refused(attempt):
    try:
        attempt()
    except OfflineError:
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return False


def _reach():
    # 192.0.2.1 is reserved for documentation and belongs to nobody.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        probe.connect(("192.0.2.1", 443))


def _send():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.sendto(b"", ("192.0.2.1", 53))


def checks():
    """Try each way out and report what happened."""
    yield t("Connection to an outside address"), _refused(_reach)
    yield t("Datagram to an outside address"), _refused(_send)
    yield (
        t("Name lookup"),
        _refused(lambda: socket.getaddrinfo("offline-check.invalid", 443)),
    )
    yield (
        t("Program outside a sandbox"),
        _refused(lambda: subprocess.run(["/usr/bin/true"], check=False)),
    )
    if desktop.MAC:
        yield (
            t("Sandbox that allows connections"),
            _refused(
                lambda: subprocess.run(
                    [SANDBOX, "-p", "(version 1)(allow default)", "/usr/bin/true"],
                    check=False,
                )
            ),
        )


def report():
    if not active():
        yield t("Offline mode · off · /offline on refuses every outside connection")
        return
    yield t("Offline mode · on · tried just now")
    for label, refused in checks():
        yield f"  {'✓' if refused else '×'} {label} · " + (
            t("refused") if refused else t("NOT refused. Do not rely on offline mode")
        )
    try:
        names, outside = _open_connections()
    except (OSError, ValueError, subprocess.SubprocessError):
        yield t("  · {name} could not list the open connections", name=desktop.NAME)
    else:
        yield (
            t(
                "  × {name} lists {outside} other connection(s) from PatchDawn",
                name=desktop.NAME,
                outside=len(outside),
            )
            if outside
            else t(
                "  ✓ {name} lists {names} open connection(s), none outside",
                name=desktop.NAME,
                names=len(names),
            )
        )
    yield t("  Allowed · 127.0.0.1 ports ") + " and ".join(map(str, PORTS))
    yield t("  Tests, checks and MCP tools run in a sandbox without connections.")
    yield t("  LM Studio and Ollama are separate programs with their own settings.")


def _write():
    path = home() / NAME
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    os.close(os.open(path, flags, 0o600))


def command(session, text, yes):
    from continuum_code.core.onboarding import preferred_model
    from continuum_code.integrations.nodes import nodes
    from continuum_code.models.providers import LOCAL

    if text == "on":
        _write()
        active()
        # Connections opened earlier would otherwise stay usable.
        nodes.close()
        if session.model.provider not in LOCAL:
            session.model = preferred_model()
            session.prompt_tokens = None
            print(t("  Switched to the local model."))
        print(t("  ✓ Offline in every PatchDawn window, also after a restart."))
        print(
            t(
                "  Remote models, nodes, web research and browser checks are off. See /doctor."
            )
        )
    elif text == "off":
        if os.environ.get("CONTINUUM_OFFLINE", "") not in ("", "0"):
            raise ValueError("CONTINUUM_OFFLINE keeps offline mode on. Unset it first.")
        if not _enabled():
            print(t("  Offline mode is already off."))
        elif yes(t("Allow outside connections again? Each one still asks first.")):
            with suppress(FileNotFoundError):
                (home() / NAME).unlink()
            print(t("  Offline mode off."))
    elif not text:
        for line in report():
            print(" ", line)
    else:
        raise ValueError(USAGE)
