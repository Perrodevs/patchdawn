"""The few things PatchDawn asks the desktop for, on macOS and on Linux."""

import os
import re
import subprocess
import sys
from pathlib import Path

from continuum_code.terminal.language import t

MAC = sys.platform == "darwin"
NAME = "macOS" if MAC else "Linux"
COPY = (
    ("/usr/bin/wl-copy",),
    ("/usr/bin/xclip", "-selection", "clipboard"),
    ("/usr/bin/xsel", "--clipboard", "--input"),
)
REVEAL = "/usr/bin/xdg-open"
NOTIFY = "/usr/bin/notify-send"


def pick(question, script, failure):
    """Return a chosen path, or an empty text. Linux asks for it in the console."""
    if not MAC:
        from continuum_code.terminal import console_view

        value = console_view.ask(
            t("{question} (full path, empty to cancel) ", question=question)
        ).strip()
        return os.path.expanduser(value) if value else ""
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        detail = os.fsdecode(result.stderr).strip()
        raise ValueError(failure + (" " + detail if detail else ""))
    # Strip only osascript's line ending. Spaces are valid in a name.
    return os.fsdecode(result.stdout.removesuffix(b"\n"))


def copy(text):
    env = {"LANG": "en_US.UTF-8"}
    command = ("/usr/bin/pbcopy",)
    if not MAC:
        env = {**os.environ, "LANG": "C.UTF-8"}
        wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
        found = [
            c for c in COPY if os.access(c[0], os.X_OK) and (wayland or c != COPY[0])
        ]
        if not found:
            raise ValueError("Install wl-clipboard, xclip or xsel to copy.")
        command = found[0]
    # These programs may stay in the background to serve the clipboard.
    pipes = {"capture_output": True} if MAC else {"stdout": -3, "stderr": -3}
    result = subprocess.run(
        list(command),
        input=text.encode("utf-8"),
        env=env,
        check=False,
        timeout=3,
        **pipes,
    )
    if result.returncode:
        raise ValueError("Clipboard unavailable.")


def reveal(path):
    if MAC:
        subprocess.run(["/usr/bin/open", "-R", str(path)], check=True)
        return
    if not os.access(REVEAL, os.X_OK):
        raise ValueError(f"The file is in {Path(path).parent}")
    subprocess.run([REVEAL, str(Path(path).parent)], check=True)


def notify(text):
    command = (
        [
            "/usr/bin/osascript",
            "-e",
            f'display notification "{text}" with title "PatchDawn"',
        ]
        if MAC
        else [NOTIFY, "--app-name=PatchDawn", "PatchDawn", text]
    )
    subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=False,
    )


def screen_reader():
    """Tell whether VoiceOver or Orca is running."""
    if MAC:
        try:
            found = subprocess.run(
                ["/bin/ps", "-axco", "comm"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=2,
                check=False,
            ).stdout
        except (OSError, ValueError, subprocess.SubprocessError):
            return False
        return b"VoiceOver" in found.split(b"\n")
    for entry in Path("/proc").glob("[0-9]*/comm"):
        try:
            if entry.read_bytes().strip() == b"orca":
                return True
        except OSError:
            continue
    return False


def connections():
    """This process's own network connections on Linux, as lsof would list them."""
    inodes = set()
    for entry in Path("/proc/self/fd").iterdir():
        try:
            link = os.readlink(entry)
        except OSError:
            continue
        if match := re.fullmatch(r"socket:\[(\d+)\]", link):
            inodes.add(match[1])
    names = []
    for table in ("tcp", "tcp6", "udp", "udp6"):
        for line in Path("/proc/self/net", table).read_text().splitlines()[1:]:
            fields = line.split()
            if fields[9] not in inodes:
                continue
            address, port = fields[2].split(":")
            host = address
            if len(address) == 8:
                host = ".".join(str(b) for b in reversed(bytes.fromhex(address)))
            names.append(f"{table}->{host}:{int(port, 16)}")
    return names


def memory():
    """Physical memory in MiB on Linux."""
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 1024**2
    except (OSError, ValueError):
        return None
