"""Stop only the programs that one run started.

A run begins with one child in a group of its own. From there, each new program is
written down when the system says that a known one started it. The system gives every
program a number that is never used again and keeps the number of who started it, so
another program can never be taken for one of ours. Nothing here looks through the
other programs of the computer, and nothing is stopped by its name or its folder.
"""

import ctypes
import functools
import os
import select
import signal
import sys
import threading
from dataclasses import dataclass

_GROUP, _CHILDREN = 2, 6
_BSD, _UNIQUE = 3, 17
ROUNDS = 50


class _Bsd(ctypes.Structure):
    """struct proc_bsdinfo of <sys/proc_info.h>."""

    _fields_ = [
        ("head", ctypes.c_uint32 * 4),
        ("parent", ctypes.c_uint32),
        ("ids", ctypes.c_uint32 * 7),
        ("names", ctypes.c_char * 48),
        ("files", ctypes.c_uint32),
        ("group", ctypes.c_uint32),
        ("rest", ctypes.c_uint32 * 4),
        ("started", ctypes.c_uint64 * 2),
    ]


class _Unique(ctypes.Structure):
    """struct proc_uniqidentifierinfo of the same system file."""

    _fields_ = [
        ("image", ctypes.c_uint8 * 16),
        ("number", ctypes.c_uint64),
        ("starter", ctypes.c_uint64),
        ("rest", ctypes.c_uint64 * 3),
    ]


@dataclass(frozen=True)
class Program:
    """`number` and `starter` are never used again. The group can change."""

    pid: int
    number: int
    starter: int
    group: int


@functools.cache
def _system():
    """The two questions of this module, or None where they do not exist."""
    if sys.platform != "darwin":
        return None
    try:
        library = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        ask, find = library.proc_pidinfo, library.proc_listpids
    except (OSError, AttributeError):
        return None
    number, size, room = ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p
    ask.argtypes = [number, number, size, room, number]
    find.argtypes = [ctypes.c_uint32, ctypes.c_uint32, room, number]
    return ask, find


def look_up(pid):
    """Describe one program, also one that ended and nobody collected yet."""
    if not (system := _system()):
        return None
    basic, unique = _Bsd(), _Unique()
    for kind, answer in ((_BSD, basic), (_UNIQUE, unique)):
        size = ctypes.sizeof(answer)
        if system[0](pid, kind, 1, ctypes.byref(answer), size) != size:
            return None
    return Program(pid, unique.number, unique.starter, basic.group)


def _listed(kind, pid):
    """The members of one group, or the children of one program."""
    pids = (ctypes.c_int * 4096)()
    used = _system()[1](kind, pid, pids, ctypes.sizeof(pids))
    count = max(0, used) // ctypes.sizeof(ctypes.c_int)
    return [other for other in pids[:count] if other > 1 and other != os.getpid()]


class Family:
    """The programs that began with `proc`, a child started in its own group."""

    def __init__(self, proc):
        self.proc = proc
        self.known = {}
        self.first = 0
        self.first_group = True
        self.lock = threading.Lock()
        self.events = self.wake = None
        me, first = look_up(os.getpid()), look_up(proc.pid)
        if me and first and first.starter == me.number and first.group == proc.pid:
            self.known[first.number] = first
            self.first = first.number
            self._watch()
            self.look()

    def _watch(self):
        """Hear about each start at once. A program may leave its group and its parent.

        If the system refuses, what is still in the group at the end counts.
        """
        quiet, wake = os.pipe()
        try:
            events = select.kqueue()
            events.control(
                [select.kevent(quiet, select.KQ_FILTER_READ, select.KQ_EV_ADD)], 0
            )
            self.events = events
            self._follow(self.proc.pid)
            threading.Thread(
                target=self._listen, args=(events, quiet), daemon=True
            ).start()
        except (OSError, RuntimeError):
            self.events = None
            os.close(quiet)
            os.close(wake)
        else:
            self.wake = wake

    def _follow(self, pid):
        if self.events is None:
            return
        try:
            self.events.control(
                [
                    select.kevent(
                        pid,
                        select.KQ_FILTER_PROC,
                        select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                        select.KQ_NOTE_FORK,
                    )
                ],
                0,
            )
        except (OSError, ValueError):
            pass

    def _listen(self, events, quiet):
        try:
            while all(e.ident != quiet for e in events.control([], 64, None)):
                self.look()
        finally:
            events.close()
            os.close(quiet)

    def look(self):
        """Write down what started since the last time. Say whether there was any."""
        with self.lock:
            before = len(self.known)
            if self.first_group and not self._keeps_group():
                self.first_group = False
            queue = list(self.known.values())
            while queue:
                one = queue.pop()
                for pid in _listed(_CHILDREN, one.pid) + _listed(_GROUP, one.pid):
                    found = look_up(pid)
                    if not found or found.number in self.known:
                        continue
                    # The system says who started it. In the first group, which only
                    # this run can join, the one in between may be gone already.
                    if found.starter in self.known or self._in_first_group(found):
                        self.known[found.number] = found
                        self._follow(pid)
                        queue.append(found)
            return len(self.known) > before

    def _keeps_group(self):
        """Tell whether the first group still belongs to this run.

        Its number stays taken while the first program or any member is there. Once
        both are gone it may be given to another program, so it never counts again.
        """
        root = self.proc.pid
        if owner := look_up(root):
            return owner.number in self.known
        return bool(_listed(_GROUP, root))

    def _in_first_group(self, found):
        """A member whose starter is gone. The numbers only grow, so whoever started
        it began after this run. The system starts its services and the apps itself,
        and it is older than any run, so none of them can ever count.
        """
        return (
            self.first_group
            and found.group == self.proc.pid
            and found.starter > self.first
        )

    def alive(self):
        """The ones that are still there. A reused pid has another number."""
        with self.lock:
            known = list(self.known.values())
        return [
            one
            for one in known
            if (now := look_up(one.pid)) and now.number == one.number
        ]

    def _send(self, number):
        for one in self.alive():
            try:
                os.kill(one.pid, number)
            except (ProcessLookupError, PermissionError):
                pass

    def stop(self):
        """End this run. A paused program cannot start another one meanwhile."""
        try:
            if self.known:
                for _ in range(ROUNDS):
                    self._send(signal.SIGSTOP)
                    if not self.look():
                        break
                self._send(signal.SIGKILL)
            elif self.proc.returncode is None:
                # Linux ends the private space with its first program. Its number
                # cannot belong to another one until it is collected.
                os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            if self.wake is not None:
                wake, self.wake = self.wake, None
                os.close(wake)
