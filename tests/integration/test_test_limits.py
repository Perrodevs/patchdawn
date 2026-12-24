"""Real sandboxed runs that reach a limit or try to read another process."""

import io
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.execution import runner

CASE = "import unittest\nclass T(unittest.TestCase):\n def test_it(self):\n"


class Limits(unittest.TestCase):
    def run_case(self, body):
        with redirect_stdout(io.StringIO()):
            return runner.test({"test_case.py": CASE + body})

    def test_endless_loop_is_a_failed_check(self):
        start = runner.time.monotonic
        # Move the clock instead of waiting twenty real seconds.
        ticks = iter([0, 0, *[30] * 1000])
        base = start()
        with patch.object(
            runner.time, "monotonic", side_effect=lambda: base + next(ticks)
        ):
            passed, log = self.run_case("  while True: pass\n")
        self.assertFalse(passed)
        self.assertIn("20 seconds", log)
        self.assertIn("endless loop", log)

    def test_endless_output_is_a_failed_check(self):
        passed, log = self.run_case("  while True: print('x' * 9999)\n")
        self.assertFalse(passed)
        self.assertIn("1 MiB", log)

    @unittest.skipUnless(sys.platform == "darwin", "macOS call")
    def test_code_under_test_cannot_read_other_processes(self):
        probe = (
            "import ctypes\n"
            "def read(pid):\n"
            " data = ctypes.create_string_buffer(1 << 20)\n"
            " size = ctypes.c_size_t(len(data))\n"
            " mib = (ctypes.c_int * 3)(1, 49, pid)\n"  # KERN_PROCARGS2
            " code = ctypes.CDLL(None).sysctl(mib, 3, data, ctypes.byref(size), None, 0)\n"
            " return code == 0 and b'FICTIONAL_MARK' in data.raw[:size.value]\n"
        )
        with subprocess.Popen(
            [sys.executable, "-c", "print(1, flush=True); input()"],
            env={"FICTIONAL_MARK": "1"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as other:
            other.stdout.readline()
            scope = {}
            exec(probe, scope)  # noqa: S102 - fixed text above
            # Without the sandbox the mark is visible, so the probe works.
            self.assertTrue(scope["read"](other.pid))
            with redirect_stdout(io.StringIO()):
                passed, log = runner.test(
                    {
                        "probe.py": probe,
                        "test_case.py": CASE
                        + f"  import probe\n  self.assertFalse(probe.read({other.pid}))\n",
                    }
                )
            other.communicate(b"\n")
        self.assertTrue(passed, log)

    def test_every_profile_ends_with_the_privacy_rule(self):
        root = Path(__file__).resolve().parents[2] / "continuum_code"
        found = [
            path.name
            for path in root.rglob("*.py")
            if "(version 1)(deny default)" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(len(found), 4)
        for path in root.rglob("*.py"):
            if path.name in found:
                self.assertIn("+ PRIVATE_PROCESSES", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
