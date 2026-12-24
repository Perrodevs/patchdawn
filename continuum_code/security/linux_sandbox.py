"""Isolate one program on Linux with kernel features and no other packages.

This file runs by itself in a separate Python, before the program starts. It
makes private namespaces for users, files, processes and connections, builds a
root folder that holds only what was granted, and filters system calls. If any
step fails, the program does not start.
"""

import ctypes
import json
import os
import platform
import resource
import select
import signal
import struct
import sys

FAILED = 125
NAMESPACES = 0x10000000 | 0x00020000 | 0x20000000 | 0x40000000 | 0x08000000 | 0x04000000
MS_NOSUID, MS_NODEV, MS_NOEXEC = 2, 4, 8
MS_BIND, MS_REC, MS_PRIVATE = 4096, 16384, 1 << 18
MNT_DETACH = 2
SET_PDEATHSIG, SET_SECCOMP, CAPBSET_DROP, SET_NO_NEW_PRIVS = 1, 22, 24, 38
AT_RECURSIVE, ATTR_RDONLY, ATTR_NOSUID, ATTR_NODEV = 0x8000, 1, 2, 4
# (x86_64, aarch64) numbers of calls no test, tool or server needs here.
REFUSED = {
    "socket": (41, 198),
    "add_key": (248, 217),
    "request_key": (249, 218),
    "keyctl": (250, 219),
    "mount": (165, 40),
    "umount2": (166, 39),
    "pivot_root": (155, 41),
    "chroot": (161, 51),
    "unshare": (272, 97),
    "setns": (308, 268),
    "bpf": (321, 280),
    "perf_event_open": (298, 241),
    "userfaultfd": (323, 282),
    "io_uring_setup": (425, 425),
    "open_by_handle_at": (304, 265),
    "open_tree": (428, 428),
    "move_mount": (429, 429),
    "fsopen": (430, 430),
    "fsmount": (432, 432),
    "mount_setattr": (442, 442),
}
CLONE, CLONE3, FORK, VFORK = (56, 220), (435, 435), 57, 58
THREAD = 0x00010000
ARCH = {"x86_64": (0, 0xC000003E), "aarch64": (1, 0xC00000B7)}

libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long


def check(result, step):
    if result < 0:
        number = ctypes.get_errno()
        raise OSError(number, f"{step}: {os.strerror(number)}")
    return result


def prctl(option, value=0, extra=0):
    word = ctypes.c_ulong
    zero = word(0)
    return libc.prctl(ctypes.c_int(option), word(value), word(extra), zero, zero)


def mount(source, target, kind, flags, options=None):
    check(
        libc.mount(
            os.fsencode(source),
            os.fsencode(target),
            kind and kind.encode(),
            ctypes.c_ulong(flags),
            options and options.encode(),
        ),
        f"mount {target}",
    )


def restrict(path, attributes, recursive=True):
    """Seal a mount. Unlike a remount, this also reaches the ones inside it."""
    fields = struct.pack("=QQQQ", attributes, 0, 0, 0)
    flags = AT_RECURSIVE if recursive else 0
    word = ctypes.c_long
    check(
        libc.syscall(
            word(442), word(-100), os.fsencode(path), word(flags), fields, word(32)
        ),
        f"seal {path}",
    )


# Files ------------------------------------------------------------------------


class Root:
    """A new root folder where only the granted paths exist."""

    def __init__(self, base):
        self.base = base
        self.done = set()

    def inside(self, path):
        return self.base + path

    def real(self, path):
        """Recreate the folders and links on the way, and return the real path."""
        walked, rest, hops = "", [p for p in path.split("/") if p], 0
        while rest:
            step = walked + "/" + rest.pop(0)
            if os.path.islink(step):
                hops += 1
                if hops > 40:
                    raise OSError(40, "Too many links.")
                target = os.readlink(step)
                if not os.path.lexists(self.inside(step)):
                    os.symlink(target, self.inside(step))
                joined = os.path.normpath(os.path.join(walked or "/", target))
                walked, rest = "", [p for p in joined.split("/") if p] + rest
                continue
            walked = step
            if rest and not os.path.lexists(self.inside(step)):
                os.mkdir(self.inside(step), 0o755)
        return walked

    def bind(self, path, writable=False, device=False):
        if not os.path.lexists(path):
            return
        real = self.real(path)
        if not os.path.exists(real or "/") or (real, writable) in self.done:
            return
        target = self.inside(real)
        if not os.path.lexists(target):
            if os.path.isdir(real):
                os.mkdir(target, 0o755)
            else:
                os.close(os.open(target, os.O_CREAT | os.O_WRONLY, 0o644))
        mount(real, target, None, MS_BIND | MS_REC)
        if not device:
            restrict(
                target, ATTR_NOSUID | ATTR_NODEV | (0 if writable else ATTR_RDONLY)
            )
        self.done.add((real, writable))


def build(config):
    base = config["root"]
    mount("none", "/", None, MS_REC | MS_PRIVATE)
    if config["everything"]:
        mount("/", base, None, MS_BIND | MS_REC)
        if config["everything"] == "read":
            restrict(base, ATTR_RDONLY)
    else:
        mount("tmpfs", base, "tmpfs", MS_NOSUID | MS_NODEV, "size=16m,mode=0755")
        root = Root(base)
        for name in ("null", "zero", "full", "random", "urandom"):
            root.bind("/dev/" + name, writable=True, device=True)
        for path in sorted(config["read"], key=len):
            root.bind(path)
        for path in sorted(config["write"], key=len):
            root.bind(path, writable=True)
        os.makedirs(base + "/dev/shm", exist_ok=True)
        mount("tmpfs", base + "/dev/shm", "tmpfs", MS_NOSUID | MS_NODEV, "size=64m")
        os.makedirs(base + "/proc", exist_ok=True)
        for name, target in (("fd", "fd"), ("stdin", "fd/0"), ("stdout", "fd/1")):
            os.symlink("/proc/self/" + target, base + "/dev/" + name)
        restrict(base, ATTR_RDONLY, recursive=False)
    try:
        mount("proc", base + "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC)
    except OSError:
        # Some containers hide parts of /proc and then refuse a new one. The
        # program sees an empty folder, never the processes outside.
        mount("tmpfs", base + "/proc", "tmpfs", MS_NOSUID | MS_NODEV, "size=1m")
    os.chdir(base)
    word = ctypes.c_long
    number = (155, 41)[ARCH[platform.machine()][0]]
    check(libc.syscall(word(number), b".", b"."), "new root")
    check(libc.umount2(b".", MNT_DETACH), "old root")
    os.chdir("/")


# System calls -----------------------------------------------------------------


def filter_calls(fork):
    """Refuse calls with EPERM. The program keeps running and sees the error."""
    column, arch = ARCH[platform.machine()]

    def line(code, value, yes=0, no=0):
        return struct.pack("=HBBI", code, yes, no, value)

    load, equal, above, bits, end = 0x20, 0x15, 0x35, 0x45, 0x06
    allow, refuse, stop = 0x7FFF0000, 0x00050001, 0x80000000
    missing = 0x00050000 | 38
    program = [
        line(load, 4),
        line(equal, arch, 1, 0),
        line(end, stop),
        line(load, 0),
    ]
    if column == 0:
        # The x32 table would repeat every call under other numbers.
        program += [line(above, 0x40000000, 0, 1), line(end, stop)]
    refused = [numbers[column] for numbers in REFUSED.values()]
    if not fork and column == 0:
        refused += [FORK, VFORK]
    for number in refused:
        program += [line(equal, number, 0, 1), line(end, refuse)]
    # A filter cannot read what clone3 points to. Programs fall back to clone.
    program += [line(equal, CLONE3[column], 0, 1), line(end, missing)]
    # clone may start processes and threads, but no new namespaces.
    program += [line(equal, CLONE[column], 0, 3 if fork else 4), line(load, 16)]
    if fork:
        program += [line(bits, 0x7E020080, 0, 1), line(end, refuse)]
    else:
        program += [
            line(bits, 0x7E020080, 1, 0),
            line(bits, THREAD, 1, 0),
            line(end, refuse),
        ]
    program.append(line(end, allow))
    code = b"".join(program)
    buffer = ctypes.create_string_buffer(code, len(code))

    class Program(ctypes.Structure):
        _fields_ = (("length", ctypes.c_ushort), ("filter", ctypes.c_void_p))

    ready = Program(len(program), ctypes.addressof(buffer))
    check(prctl(SET_SECCOMP, 2, ctypes.addressof(ready)), "call filter")


# Processes --------------------------------------------------------------------


def first(config, alive, argv, env, cwd):
    """Process 1 of the new space. When it ends, the kernel ends all the others."""
    check(prctl(SET_PDEATHSIG, signal.SIGKILL), "parent")
    if select.select([alive], [], [], 0)[0]:
        return FAILED
    build(config)
    for number in range(64):
        prctl(CAPBSET_DROP, number)
    check(prctl(SET_NO_NEW_PRIVS, 1), "privileges")
    if argv is None:
        filter_calls(True)
        return 0
    child = os.fork()
    if not child:
        try:
            os.chdir(cwd)
            filter_calls(config["fork"])
            for number in (signal.SIGPIPE, signal.SIGXFSZ, signal.SIGTERM):
                signal.signal(number, signal.SIG_DFL)
            os.execve(argv[0], argv, env)
        except OSError as exc:
            os.write(2, f"Could not start the program: {exc.strerror}\n".encode())
        finally:
            os._exit(127)
    signal.signal(signal.SIGTERM, lambda *_: os.kill(child, signal.SIGTERM))
    while True:
        pid, status = os.waitpid(-1, 0)
        if pid == child:
            code = os.waitstatus_to_exitcode(status)
            return 128 - code if code < 0 else code


def main():
    config = json.loads(sys.argv[1])
    argv = sys.argv[2:] or None
    mark = "PATCHDAWN_RUN_"
    env = {k[len(mark) :]: v for k, v in os.environ.items() if k.startswith(mark)}
    cwd = os.getcwd()
    check(prctl(SET_PDEATHSIG, signal.SIGKILL), "parent")
    if os.getppid() != config["parent"]:
        return FAILED
    if platform.machine() not in ARCH or struct.calcsize("P") != 8:
        raise OSError(38, "this processor is not supported")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    user, group = os.getuid(), os.getgid()
    check(libc.unshare(NAMESPACES), "namespaces")
    for name, text in (
        ("setgroups", "deny"),
        ("uid_map", f"{user} {user} 1"),
        ("gid_map", f"{group} {group} 1"),
    ):
        with open("/proc/self/" + name, "w") as stream:
            stream.write(text)
    alive, keep = os.pipe()
    child = os.fork()
    if not child:
        code = FAILED
        try:
            os.close(keep)
            code = first(config, alive, argv, env, cwd)
        except (OSError, ValueError, KeyError) as exc:
            os.write(2, f"Isolation failed: {exc}\n".encode(errors="replace"))
        finally:
            os._exit(code)
    os.close(alive)
    signal.signal(signal.SIGTERM, lambda *_: os.kill(child, signal.SIGTERM))
    code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    return 128 - code if code < 0 else code


if __name__ == "__main__":
    try:
        status = main()
    except (OSError, ValueError) as error:
        os.write(2, f"Isolation failed: {error}\n".encode(errors="replace"))
        status = FAILED
    os._exit(status)
