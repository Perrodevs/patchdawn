"""Real sandboxed runs that reach a limit or try to read another process."""

import io
import unittest
from contextlib import redirect_stdout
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

    def test_code_under_test_cannot_call_the_system_directly(self):
        passed, log = self.run_case(
            "  with self.assertRaises(ImportError): import ctypes\n"
        )
        self.assertTrue(passed, log)


if __name__ == "__main__":
    unittest.main()
