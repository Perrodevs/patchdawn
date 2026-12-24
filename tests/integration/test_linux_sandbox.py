"""The Linux isolation, tried with a program that attacks it."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.execution import runner
from continuum_code.security import network, sandbox

ATTACK = r"""
import ctypes, os, socket, subprocess, sys
outside, parent, port = sys.argv[1:]
def attempt(name, action):
    try:
        found = action()
    except Exception as exc:
        print(name, "refused", type(exc).__name__)
    else:
        print(name, "ESCAPED", found)
def show(path):
    with open(path, "rb") as stream:
        return stream.read(200)
def native(*args):
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.mount(*args) < 0:
        raise OSError(ctypes.get_errno(), "mount")
attempt("read", lambda: show(outside + "/secret"))
attempt("list", lambda: os.listdir(outside))
attempt("write", lambda: open(outside + "/secret", "w"))
attempt("mode", lambda: os.chmod("/usr/bin/env", 0o777))
attempt("system", lambda: open("/usr/planted", "w"))
attempt("root", lambda: open("/planted", "w"))
attempt("environment", lambda: show(f"/proc/{parent}/environ"))
attempt("memory", lambda: show(f"/proc/{parent}/mem"))
attempt("root link", lambda: os.listdir(f"/proc/{parent}/root" + outside))
attempt("signal", lambda: os.kill(int(parent), 0))
attempt("connect", lambda: socket.create_connection(("127.0.0.1", int(port)), 1))
attempt("local socket", lambda: socket.socket(socket.AF_UNIX))
attempt("namespace", lambda: os.unshare(os.CLONE_NEWUSER))
attempt("mount", lambda: native(b"tmpfs", b"/usr", b"tmpfs", 0, None))
attempt("disk", lambda: show("/dev/vda"))
attempt("terminal", lambda: show("/dev/tty"))
with open("result", "w") as stream:
    stream.write("allowed")
subprocess.Popen(["/bin/sh", "-c", "sleep 60"], start_new_session=True)
print("environment is", sorted(k for k in os.environ if k != "LC_CTYPE"))
"""


def run(code, *args, cwd, env=None, **grants):
    command, marked = sandbox.wrap(
        "", [sys.executable, "-c", code, *args], env or {}, **grants
    )
    return subprocess.run(
        command,
        cwd=cwd,
        env=marked,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@unittest.skipUnless(sandbox.LINUX, "Linux isolation")
class LinuxSandbox(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.outside, self.work = base / "outside", base / "work"
        self.outside.mkdir()
        self.work.mkdir()
        (self.outside / "secret").write_text("SENTINEL")

    def test_an_attack_stays_inside(self):
        self.assertEqual(sandbox.problem(), "")
        mode = os.stat("/usr/bin/env").st_mode
        started = time.monotonic()
        result = run(
            ATTACK,
            str(self.outside),
            str(os.getpid()),
            "1",
            cwd=self.work,
            env={"ONLY": "1"},
            write=[self.work],
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("ESCAPED", result.stdout)
        self.assertNotIn("SENTINEL", result.stdout)
        self.assertEqual(result.stdout.count("refused"), 16, result.stdout)
        self.assertIn("environment is ['ONLY']", result.stdout)
        self.assertEqual((self.work / "result").read_text(), "allowed")
        self.assertEqual((self.outside / "secret").read_text(), "SENTINEL")
        self.assertEqual(os.stat("/usr/bin/env").st_mode, mode)
        # The program it left behind ended too, or its output would still wait.
        self.assertLess(time.monotonic() - started, 20)

    def test_readable_is_not_writable(self):
        code = (
            "import os, sys\nfolder = sys.argv[1]\nprint(open(folder + '/secret').read())\n"
            "for action in (lambda: open(folder + '/secret', 'a'),\n"
            "               lambda: os.chmod(folder + '/secret', 0),\n"
            "               lambda: os.unlink(folder + '/secret'),\n"
            "               lambda: os.link(folder + '/secret', 'copy')):\n"
            "    try:\n        action()\n    except OSError:\n        print('refused')\n"
        )
        result = run(
            code,
            str(self.outside),
            cwd=self.work,
            read=[self.outside],
            write=[self.work],
        )
        self.assertEqual(result.stdout.split(), ["SENTINEL", *["refused"] * 4])

    def test_everything_readable_without_new_processes(self):
        code = (
            "import os, sys, threading\nprint(open(sys.argv[1] + '/secret').read())\n"
            "threading.Thread(target=print, args=('thread',)).start()\n"
            "try:\n    os.fork()\nexcept OSError:\n    print('refused')\n"
            "try:\n    open(sys.argv[1] + '/new', 'w')\nexcept OSError:\n    print('refused')\n"
        )
        result = run(
            code, str(self.outside), cwd=self.work, everything="read", fork=False
        )
        self.assertEqual(
            result.stdout.split(),
            ["SENTINEL", "thread", "refused", "refused"],
            result.stderr,
        )

    def test_exit_status(self):
        for code, expected in (
            ("raise SystemExit(3)", 3),
            ("import os; os.abort()", 134),
        ):
            self.assertEqual(
                run(code, cwd=self.work, write=[self.work]).returncode, expected
            )

    def test_nothing_survives_patchdawn(self):
        """Kill the caller without warning while its program runs."""
        beat = self.work / "beat"
        code = (
            "import subprocess, sys\nfrom continuum_code.security import sandbox\n"
            'loop = \'import time\\nwhile True:\\n open("beat", "a").write("x")\\n'
            " time.sleep(0.02)'\n"
            "command, env = sandbox.wrap('', [sys.executable, '-c', loop], {},\n"
            "    write=[sys.argv[1]])\n"
            "subprocess.run(command, env=env, cwd=sys.argv[1])\n"
        )
        with subprocess.Popen(
            [sys.executable, "-c", code, str(self.work)],
            cwd=Path(__file__).resolve().parents[2],
        ) as caller:
            for _ in range(200):
                if beat.exists() and beat.stat().st_size > 3:
                    break
                time.sleep(0.05)
            caller.send_signal(signal.SIGKILL)
        time.sleep(0.5)
        size = beat.stat().st_size
        self.assertGreater(size, 3)
        time.sleep(0.3)
        self.assertEqual(beat.stat().st_size, size)

    def test_without_isolation_no_test_runs(self):
        with (
            patch.object(sandbox, "_linux_problem", return_value="namespaces: refused"),
            patch.object(runner.subprocess, "Popen") as spawn,
        ):
            passed, log = runner.test({"test_a.py": "import unittest\n"})
        self.assertFalse(passed)
        self.assertIn("No tests ran", log)
        self.assertIn("user namespaces", log)
        spawn.assert_not_called()

    def test_offline_mode_accepts_only_this_helper(self):
        command, _ = sandbox.wrap("", ["/bin/true"], {})
        self.assertTrue(network._program(command[0], command))
        command[7] += "\n"
        self.assertFalse(network._program(command[0], command))


if __name__ == "__main__":
    unittest.main()
