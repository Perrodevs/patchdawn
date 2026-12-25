"""Start from source, or pin the installed archive before importing the app."""

import fcntl
import os
import re
import shutil
import signal
import stat
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path


def _private(path):
    info = path.lstat()
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o077
    )


def _partial(fd, original):
    """Match a copy cut short by comparing it with the start of the original."""
    copy = os.open("continuum", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(copy, "rb") as source, original.open("rb") as installed:
        size = os.fstat(source.fileno()).st_size
        return size < os.fstat(installed.fileno()).st_size and (
            source.read(size + 1) == installed.read(size)
        )


def _reap(root, original):
    # Hold a lease on the directory itself. Never recursively remove unknown data.
    for folder in root.iterdir():
        if not re.fullmatch(r"run-[a-z0-9_]{8}", folder.name):
            continue
        try:
            if not _private(folder):
                continue
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                names = os.listdir(fd)
                if not names:
                    # A new session may not have locked its directory yet.
                    if time.time() - os.fstat(fd).st_mtime > 3600:
                        folder.rmdir()
                    continue
                if "continuum" not in names or not all(
                    re.fullmatch(r"continuum(?:-index-[a-f0-9]{64}\.(?:dylib|so))?", n)
                    and stat.S_ISREG(
                        os.stat(n, dir_fd=fd, follow_symlinks=False).st_mode
                    )
                    for n in names
                ):
                    continue
                if names == ["continuum"] and _partial(fd, original):
                    os.unlink("continuum", dir_fd=fd)
                    folder.rmdir()
                    continue
                # A matching path alone is not evidence that we created the file.
                archive_fd = os.open(
                    "continuum", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
                )
                with (
                    os.fdopen(archive_fd, "rb") as source,
                    zipfile.ZipFile(source) as archive,
                ):
                    if (
                        archive.comment
                        not in (b"PatchDawn local CLI", b"Continuum Code local CLI")
                        or "__main__.py" not in archive.namelist()
                        or archive.getinfo("__main__.py").comment
                        != b"session-snapshot-v1"
                    ):
                        continue
                for name in names:
                    os.unlink(name, dir_fd=fd)
                folder.rmdir()
            finally:
                os.close(fd)
        except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError):
            # Active session, concurrent exit, or an inaccessible directory.
            continue


def _hangup(signum, frame):
    # After its window closes, every write to the terminal fails. Those errors
    # would replace this exit during cleanup and send the chat loop spinning.
    # A closed window still counts as a terminal on macOS, but not on Linux. An
    # empty write fails on macOS and succeeds on Linux.
    try:
        os.write(1, b"")
        closed = not os.isatty(1)
    except OSError:
        closed = True
    if closed:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.dup2(null, 2)
        os.close(null)
    raise SystemExit(128 + signum)


@contextmanager
def _runtime(original):
    place = "Library/Application Support/Continuum Code/Runtime"
    if sys.platform != "darwin":
        place = ".local/state/patchdawn/runtime"
    root = Path.home() / place
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not _private(root) or root.parent.is_symlink():
        raise SystemExit("PatchDawn needs a private Runtime directory (0700).")
    _reap(root, original)
    previous = signal.signal(signal.SIGHUP, _hangup)
    try:
        with tempfile.TemporaryDirectory(prefix="run-", dir=root) as directory:
            folder = Path(directory)
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield folder / "continuum"
            finally:
                os.close(fd)
    finally:
        signal.signal(signal.SIGHUP, previous)


def run():
    # Before any other import, so it also works when a new version is broken.
    if sys.argv[1:] == ["rollback"]:
        from continuum_code.core.previous import command

        return command()
    if sys.argv[1:] in (["--version"], ["-V"]):
        from continuum_code.terminal.terminal_ui import VERSION

        print("PatchDawn", VERSION)
        return 0
    archive = getattr(getattr(__spec__, "loader", None), "archive", None)
    if not archive:
        from continuum_code.core.app import main

        return main()

    # zipimport caches offsets but reopens the file for lazy imports. Take a
    # private copy from one open file, so an atomic replacement cannot mix builds.
    original = Path(archive).resolve(strict=True)
    with _runtime(original) as snapshot:
        with original.open("rb") as source, snapshot.open("xb") as destination:
            shutil.copyfileobj(source, destination)
        sys.path[0] = str(snapshot)
        from continuum_code.workspace.native_index import pin_library

        pin_library(original, snapshot)
        from continuum_code.core.app import main, yes
        from continuum_code.core.updates import startup
        from continuum_code.terminal.language import t

        restart = t("Update installed. Open PatchDawn again.")

        # An editor owns the pipes, so it cannot answer an update question.
        if sys.argv[1:] == ["acp"] or not startup(original, snapshot, yes):
            return main()

    # Close the snapshot lease before replacing this process.
    try:
        os.execv(sys.executable, [sys.executable, "-I", str(original)])
    except (OSError, ValueError):
        print(restart, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(run())
