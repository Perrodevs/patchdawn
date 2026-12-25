"""Put a file in place, or take it away, without losing what somebody just saved.

Looking at a file and then replacing it leaves a moment in between. So nothing is
replaced or deleted directly. What is there moves to a private name first, is looked
at again, and only goes away when it is still the text that the person approved. If
it is anything else, it goes back.

The private name is written down before it exists. Cleaning up after a closed program
uses that name and never the look of a name or of a text.
"""

import ctypes
import errno
import functools
import os
import secrets
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

from continuum_code.terminal.language import t

_SWAP = 2  # RENAME_SWAP on a Mac, RENAME_EXCHANGE on Linux.
_UNSUPPORTED = {errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL, errno.ENOSYS}
_GONE = {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}


class Trace:
    """What one write leaves written down. This one is only for private folders."""

    def __init__(self):
        self.hidden = ".continuum-" + secrets.token_hex(12)

    def made(self, mark):
        """Our file is complete and does not have its name yet."""

    def taken(self):
        """The file is out of its place, under the private name."""


@contextmanager
def parent_fd(root, name, create):
    """Walk under the authorized root without following symlinked directories."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in Path(name).parts[:-1]:
            if create:
                try:
                    os.mkdir(part, mode=0o755, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _look(directory, name):
    try:
        return os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None


def mark(info):
    """Tell one file from another with the same text. None is no file."""
    if info is None or not stat.S_ISREG(info.st_mode):
        return ""
    return f"{info.st_ino}:{info.st_mtime_ns}:{info.st_size}"


def _bytes(directory, name, limit):
    """The start of a regular file, or None."""
    try:
        fd = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        return f.read(limit) if stat.S_ISREG(os.fstat(fd).st_mode) else None


@functools.cache
def _swapper():
    try:
        library = ctypes.CDLL(None, use_errno=True)
        call = getattr(
            library, "renameatx_np" if sys.platform == "darwin" else "renameat2"
        )
    except (OSError, AttributeError):
        return None
    number, text = ctypes.c_int, ctypes.c_char_p
    call.argtypes = [number, text, number, text, ctypes.c_uint]
    return call


def exchange(directory, one, other):
    """Swap two names in one step. False when this system or disk cannot."""
    if not (call := _swapper()):
        return False
    if call(directory, os.fsencode(one), directory, os.fsencode(other), _SWAP) == 0:
        return True
    if (number := ctypes.get_errno()) in _UNSUPPORTED:
        return False
    raise OSError(number, os.strerror(number), other)


def _name(directory, source, target):
    """Give one more name to a file. It never replaces another file."""
    os.link(
        source,
        target,
        src_dir_fd=directory,
        dst_dir_fd=directory,
        follow_symlinks=False,
    )


def _move(directory, source, target):
    """Rename without replacing. False when the new name is taken."""
    try:
        _name(directory, source, target)
    except FileExistsError:
        return False
    except OSError:
        # Such as a folder, or a disk without second names.
        if _look(directory, target):
            return False
        os.rename(source, target, src_dir_fd=directory, dst_dir_fd=directory)
        return True
    os.unlink(source, dir_fd=directory)
    return True


def _prepare(directory, text, mode, trace):
    fd = os.open(
        trace.hidden, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory
    )
    with os.fdopen(fd, "wb") as f:
        f.write(text.encode())
        f.flush()
        if mode is not None:
            os.fchmod(f.fileno(), mode & 0o777)
        os.fsync(f.fileno())
    ours = mark(_look(directory, trace.hidden))
    trace.made(ours)
    return ours


def _aside(trace):
    return trace.hidden + ".old"


def _approved(directory, name, before, old):
    """Tell whether what was moved away is the same file with the approved text."""
    now, data = _look(directory, name), old.encode()
    return (
        now is not None
        and os.path.samestat(before, now)
        and stat.S_IMODE(before.st_mode) == stat.S_IMODE(now.st_mode)
        and _bytes(directory, name, len(data) + 1) == data
    )


def _changed(target):
    return ValueError(
        t("{target} changed at the last moment. Your file is kept.", target=target)
    )


def create(directory, target, text, mode, trace):
    """Create a file that is complete, permissions too, before it gets its name."""
    ours = ""
    try:
        ours = _prepare(directory, text, mode, trace)
        # Fails when a file with that name appeared after the last check.
        _name(directory, trace.hidden, target)
        os.unlink(trace.hidden, dir_fd=directory)
    except BaseException:
        _give_up(directory, target, trace, ours, [text])
        raise


def replace(directory, target, old, new, check, trace):
    """Replace one file. `check` runs last, with the new text ready."""
    before = os.stat(target, dir_fd=directory, follow_symlinks=False)
    ours = ""
    try:
        ours = _prepare(directory, new, before.st_mode, trace)
        check()
        away = trace.hidden
        if not exchange(directory, trace.hidden, target):
            away = _aside(trace)
            os.rename(target, away, src_dir_fd=directory, dst_dir_fd=directory)
            _name(directory, trace.hidden, target)
            os.unlink(trace.hidden, dir_fd=directory)
        if not _approved(directory, away, before, old):
            raise _changed(target)
        os.unlink(away, dir_fd=directory)
    except BaseException:
        _give_up(directory, target, trace, ours, [new])
        raise


def remove(directory, target, old, trace):
    """Take one file away."""
    before = os.stat(target, dir_fd=directory, follow_symlinks=False)
    away = _aside(trace)
    try:
        os.rename(target, away, src_dir_fd=directory, dst_dir_fd=directory)
        trace.taken()  # First, so that nothing slow comes after the last look.
        if not _approved(directory, away, before, old):
            raise _changed(target)
        os.unlink(away, dir_fd=directory)
    except BaseException:
        _give_up(directory, target, trace, "", [])
        raise


def _give_up(directory, target, trace, own, texts):
    try:
        settle(directory, target, trace.hidden, own, [own], texts)
    except OSError:
        pass  # The first error matters more. The journal tries again.


def settle(directory, target, hidden, own, marks, texts):
    """Finish what an interrupted write left under its private names.

    Our own copy goes away. A file that was moved away goes back, over our new text
    if needed. A file of somebody else in that place stays, and then the one that was
    moved away gets a name that can be seen. `own` is the mark of the copy that this
    write prepared, empty when it was not ready. `marks` are all the files that we made.
    """
    marks = {m for m in marks if m}
    names = (hidden, hidden + ".old")

    def ours(name):
        return mark(_look(directory, name)) in marks

    def unfinished():
        # Closed while writing it, so it has no mark and never got its name.
        data = _bytes(directory, hidden, -1)
        return data is not None and any(t.encode().startswith(data) for t in texts)

    def drop():
        for name in names:
            if ours(name) or name == hidden and not own and unfinished():
                os.unlink(name, dir_fd=directory)

    drop()
    left = [name for name in names if _look(directory, name)]
    if len(left) == 1 and ours(target):
        spare = names[1 - names.index(left[0])]
        os.rename(target, spare, src_dir_fd=directory, dst_dir_fd=directory)
        drop()  # Not ours any more when somebody saved it right now.
        left = [name for name in names if _look(directory, name)]
    # The newest one gets the name back.
    left.sort(key=lambda name: -_look(directory, name).st_mtime_ns)
    for name in left:
        if _move(directory, name, target):
            continue
        number, copy = 1, target + ".kept"
        while not _move(directory, name, copy):
            number += 1
            copy = f"{target}.kept{number}"
        print(
            t(
                "  ▲ Somebody saved {target} twice while it was changing. The other version is in {copy}",
                target=target,
                copy=copy,
            )
        )


def settle_in(root, name, hidden, own, marks, texts):
    """The same from outside. A folder that is gone has nothing to settle."""
    try:
        with parent_fd(root, name, False) as directory:
            settle(directory, Path(name).name, hidden, own, marks, texts)
    except OSError as exc:
        if exc.errno not in _GONE:
            raise


def current(root, name):
    """The mark of the file that has this name now."""
    try:
        with parent_fd(root, name, False) as directory:
            return mark(_look(directory, Path(name).name))
    except OSError:
        return ""
