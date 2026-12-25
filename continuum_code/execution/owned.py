"""Stop only the programs that one run started.

A run begins with one child in a group of its own. From there, each new program is
written down when the system says that a known one started it. The system gives every
program a number that is not used again and keeps the number of who started it. That
number is what tells our programs from the others. Nothing here looks through the
other programs of the computer, and nothing is stopped by its name or its folder.

A signal goes out only with that identity, and the system checks it as it sends it. On
a Mac without that call, the programs that the child started get no signal. Without
proof a program stays open, so one of ours can be left running. The child itself is
different: until this run collects it, its pid belongs to nobody else.
"""

import ctypes
import errno
import functools
import os
import select
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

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
        ("version", ctypes.c_uint32),
        ("before", ctypes.c_uint32),
        ("rest", ctypes.c_uint64 * 2),
    ]


@dataclass(frozen=True)
class Program:
    """`number` and `starter` are never used again. The group can change.

    `version` is new each time that the program loads another one in its place.
    """

    pid: int
    number: int
    starter: int
    group: int
    version: int = field(default=0, compare=False)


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
    return Program(pid, unique.number, unique.starter, basic.group, unique.version)


def _listed(kind, pid):
    """The members of one group, or the children of one program."""
    pids = (ctypes.c_int * 4096)()
    used = _system()[1](kind, pid, pids, ctypes.sizeof(pids))
    count = max(0, used) // ctypes.sizeof(ctypes.c_int)
    return [other for other in pids[:count] if other > 1 and other != os.getpid()]


@functools.cache
def _sender():
    library = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    return getattr(library, "proc_signal_with_audittoken", None)


def _signal(one, number):
    """Send a signal to exactly this program. Return the error number, or 0.

    The system compares the pid and the version itself. If the pid belongs to another
    program by now, it refuses, so nothing can change between looking and sending.
    """
    if not (send := _sender()):
        # A pid alone can belong to another program by the time the signal arrives.
        return errno.ENOTSUP
    sys.audit("os.kill", one.pid, number)
    token = (ctypes.c_uint32 * 8)(0, 0, 0, 0, 0, one.pid, 0, one.version)
    return send(ctypes.byref(token), ctypes.c_int(number))


@functools.cache
def _waiter():
    """The call behind os.waitid. On a Mac, Python has it only since 3.13."""
    if sys.platform != "darwin":
        return None
    library = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    call = getattr(library, "waitid", None)
    if call:
        call.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
    return call


def _finished(pid):
    """Ask about a child without collecting it. None if the system cannot say."""
    how = os.WEXITED | os.WNOHANG | os.WNOWAIT
    if hasattr(os, "waitid"):
        try:
            return os.waitid(os.P_PID, pid, how) is not None
        except ChildProcessError:
            return None
    if not (call := _waiter()):
        return None
    # siginfo_t has 104 bytes. The fourth number is the pid, or 0 while it runs.
    answer = (ctypes.c_int * 32)()
    return None if call(os.P_PID, pid, answer, how) else answer[3] == pid


def ended(proc):
    """Tell whether a child ended, without collecting it.

    Until it is collected, the system gives its number to nobody else.
    """
    if proc.returncode is not None:
        return True
    if (answer := _finished(proc.pid)) is not None:
        return answer
    return proc.poll() is not None


def wait(proc, seconds):
    """Wait for the end of a child without collecting it."""
    limit = time.monotonic() + seconds
    while not ended(proc):
        if time.monotonic() >= limit:
            raise subprocess.TimeoutExpired(proc.args, seconds)
        time.sleep(0.01)


class Family:
    """The programs that began with `proc`, a child started in its own group."""

    def __init__(self, proc):
        self.proc = proc
        self.known = {}
        self.first = 0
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
            queue = list(self.known.values())
            while queue:
                one = queue.pop()
                for pid in _listed(_CHILDREN, one.pid) + _listed(_GROUP, one.pid):
                    found = look_up(pid)
                    if not found or found.number in self.known:
                        continue
                    # The system says who started it. In the first group, the one
                    # in between may be gone already.
                    if found.starter in self.known or self._in_first_group(found):
                        self.known[found.number] = found
                        self._follow(pid)
                        queue.append(found)
            return len(self.known) > before

    def _in_first_group(self, found):
        """Accept a member of the first group, only with one of ours in it now.

        The first program began a session, and the system lets nobody from outside
        that session into its groups. So whoever shares the group with a program of
        this run comes from this run too. A group number that was given to another
        program has none of ours, and then nothing in it counts.
        """
        root = self.proc.pid
        if found.group != root or found.starter <= self.first:
            return False
        return any(
            one and one.number in self.known and one.group == root
            for one in map(look_up, [root, *_listed(_GROUP, root)])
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
        """Look at each one again just before its signal."""
        with self.lock:
            known = list(self.known.values())
        for one in known:
            for _ in range(3):
                now = look_up(one.pid)
                if not now or now.number != one.number:
                    break
                # The version is old when it loaded another program in between.
                if _signal(now, number) != errno.ESRCH:
                    break

    def stop(self):
        """End this run. A paused program cannot start another one meanwhile.

        Without a verified identity only the child itself ends, through its own
        object. On Linux that ends its whole private space.
        """
        try:
            if self.known:
                self.look()
                for _ in range(ROUNDS):
                    self._send(signal.SIGSTOP)
                    if not self.look():
                        break
                self._send(signal.SIGKILL)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            if self.wake is not None:
                wake, self.wake = self.wake, None
                os.close(wake)
