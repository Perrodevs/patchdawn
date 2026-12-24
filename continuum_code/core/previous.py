"""Keep the command that was installed before, and go back to it on request.

This module needs only the standard library. The installer loads it by path, and
`patchdawn rollback` loads it before anything else, so a broken version can still
be replaced by the one that worked.
"""

import hashlib
import os
import re
import stat
import sys
import tempfile
import zipfile
from contextlib import suppress
from pathlib import Path

NAME = ".patchdawn-previous"
MARKER = b"PatchDawn local CLI"
PINNED = b"session-snapshot-v1"
SUFFIX = "dylib" if sys.platform == "darwin" else "so"


def place(target):
    return target.with_name(NAME)


def _member(path, name, pattern):
    try:
        with zipfile.ZipFile(path) as archive, archive.open(name) as file:
            found = re.search(pattern, file.read(200_000), re.MULTILINE)
    except (OSError, KeyError, zipfile.BadZipFile):
        return ""
    return found[1].decode() if found else ""


def version(path):
    """Read the version without running anything from the file."""
    return _member(
        path,
        "continuum_code/terminal/terminal_ui.py",
        rb'^VERSION = "([0-9.]{5,20})"$',
    )


def _library(path):
    digest = _member(
        path,
        "continuum_code/workspace/native_index.py",
        rb'^NATIVE_SHA256 = "([a-f0-9]{64})"$',
    )
    return path.with_name(f"continuum-index-{digest}.{SUFFIX}") if digest else None


def _ours(path):
    """A private, unlinked PatchDawn launcher in a folder only the user can write."""
    try:
        info, parent = path.lstat(), path.parent.stat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or parent.st_uid != os.getuid()
            or (info.st_mode | parent.st_mode) & 0o022
            or not zipfile.is_zipfile(path)
        ):
            return False
        with zipfile.ZipFile(path) as archive:
            return (
                archive.comment == MARKER
                and archive.getinfo("__main__.py").comment == PINNED
            )
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


def _copy(source, folder):
    copy = Path(folder) / "copy"
    with source.open("rb") as data, copy.open("xb") as out:
        while chunk := data.read(1 << 20):
            out.write(chunk)
        out.flush()
        os.fsync(out.fileno())
    copy.chmod(0o755)
    return copy


def keep(target, new):
    """Save the installed command before `new` replaces it.

    Installing the same version again, also another build of it, keeps the older
    one that is already saved.
    """
    if target.name != "patchdawn" or not _ours(target):
        return
    if target.read_bytes() == new.read_bytes():
        return
    saved = place(target)
    if os.path.lexists(saved) and not _ours(saved):
        return
    now = version(target)
    if now and now == version(new) and version(saved) not in ("", now):
        return
    unused = _library(saved)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        os.replace(_copy(target, folder), saved)
    # Only the library of the version that is now two steps back can go.
    if unused and unused not in (_library(target), _library(saved), _library(new)):
        _discard(unused)


def _sound(library):
    digest = library.name.removeprefix("continuum-index-").split(".")[0]
    try:
        info = library.lstat()
        return (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and not info.st_mode & 0o022
            and hashlib.sha256(library.read_bytes()).hexdigest() == digest
        )
    except OSError:
        return False


def _discard(library):
    if _sound(library):
        with suppress(OSError):
            library.unlink()


def used(target, library):
    """Tell whether the saved command still needs this native library."""
    saved = place(target)
    return _ours(saved) and _library(saved) == library


def forget(target):
    saved = place(target)
    if _ours(saved):
        library = _library(saved)
        saved.unlink()
        if library and library != _library(target):
            _discard(library)


def rollback(target, confirm):
    """Swap the installed and the saved command. Repeat it to undo."""
    saved = place(target)
    if not _ours(target) or not _ours(saved):
        raise ValueError("No earlier version is saved here.")
    library = _library(saved)
    if library and not _sound(library):
        raise ValueError("The earlier version lost its native library. Not changed.")
    before = target.read_bytes(), saved.read_bytes()
    now, then = version(target), version(saved)
    if not confirm(
        f"Go from PatchDawn {now or 'unknown'} back to {then or 'an earlier version'}? "
        "Your chats, settings and projects stay where they are."
    ):
        return False
    if (target.read_bytes(), saved.read_bytes()) != before:
        raise ValueError("The command changed meanwhile. Nothing replaced.")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        current = _copy(target, folder)
        # The command exists at every moment, also if this stops halfway.
        os.replace(saved, target)
        os.replace(current, saved)
    return True


def command():
    """Run `patchdawn rollback` from the terminal."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Run patchdawn rollback in a terminal.", file=sys.stderr)
        return 2

    def confirm(question):
        return input(question + " [y/N] ").strip().lower() in ("y", "yes")

    target = Path.home() / ".local/bin/patchdawn"
    try:
        if not rollback(target, confirm):
            print("Nothing changed.")
            return 0
    except (EOFError, KeyboardInterrupt):
        print("\nNothing changed.")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Could not go back · {exc}", file=sys.stderr)
        return 1
    print(f"Ready · PatchDawn {version(target)} · open windows keep their version")
    return 0
