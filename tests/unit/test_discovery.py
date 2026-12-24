"""Run real unittest discovery on disposable projects under the macOS sandbox."""

import unittest
from unittest.mock import patch

from continuum_code.execution.runner import describe_suites, test

PASS = """import unittest
class Smoke(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(True)
"""
FAIL = PASS.replace("self.assertTrue(True)", "self.fail('pedido incorrecto')")


class DiscoveryTests(unittest.TestCase):
    def test_printed_output_cannot_hide_a_passing_summary(self):
        noisy = PASS.replace("self.assert", "print('x' * 3000); self.assert")
        passed, log = test({"test_noisy.py": noisy})
        self.assertTrue(passed, log)
        self.assertIn("Ran 1 test", log)

    def test_missing_import_keeps_its_own_error(self):
        passed, log = test({"test_root.py": "import modulo_ausente\n" + PASS})
        self.assertFalse(passed)
        self.assertIn("No module named 'modulo_ausente'", log)

    def test_nested_failure_cannot_hide_behind_smoke_test(self):
        files = {"test_root.py": PASS, "tests/pedidos/test_order.py": FAIL}
        self.assertIn("2 files", describe_suites(files))
        passed, log = test(files)
        self.assertFalse(passed)
        self.assertIn("Ran 2 tests", log)
        self.assertIn("pedido incorrecto", log)

    def test_mixed_tree_no_duplicate_runs_or_broken_relative_imports(self):
        files = {
            "test_root.py": PASS,
            "ventas/__init__.py": "",
            "ventas/test_precio.py": PASS,
            "entrega.py": "costo = 4",
            "sin paquete/tests/__init__.py": "",
            "sin paquete/tests/sub/__init__.py": "",
            "sin paquete/tests/sub/check.py": "from entrega import costo",
            "sin paquete/tests/sub/test_envio.py": "from .check import costo\n"
            + PASS.replace("True)", "costo == 4)"),
            "sin paquete/tests/otro/test_tercero.py": PASS,
        }
        passed, log = test(files)
        self.assertTrue(passed, log)
        self.assertIn("Ran 4 tests", log)

    def test_do_not_import_packages_outside_test_paths(self):
        for name in ("test_root.py", "tests/test_nested.py", "ventas/test_total.py"):
            with self.subTest(name=name):
                files = {
                    name: PASS,
                    "ventas/__init__.py": "",
                    "ventas/no_usado/__init__.py": "raise ImportError('ajeno')",
                    "otro/__init__.py": "raise ImportError('ajeno')",
                }
                passed, log = test(files)
                self.assertTrue(passed, log)
                self.assertIn("Ran 1 test", log)

    def test_same_module_in_two_non_packages_cannot_shadow(self):
        passed, log = test({"uno/test_total.py": PASS, "dos/test_total.py": FAIL})
        self.assertFalse(passed)
        self.assertIn("Incomplete discovery", log)

    def test_load_tests_cannot_silently_omit_submodule(self):
        passed, log = test(
            {
                "test_root.py": PASS,
                "ventas/__init__.py": "def load_tests(loader, tests, pattern): return tests",
                "ventas/test_x.py": FAIL,
            }
        )
        self.assertFalse(passed)
        self.assertIn("ventas/test_x.py", log)

    def test_invalid_module_name_is_reported(self):
        passed, log = test({"test_root.py": PASS, "tests/test-con-guion.py": FAIL})
        self.assertFalse(passed)
        self.assertIn("tests/test-con-guion.py", log)

    def test_empty_or_skipped_suite_is_incomplete(self):
        for content in (
            "",
            PASS.replace("class Smoke", "@unittest.skip('pending')\nclass Smoke"),
        ):
            with self.subTest(content=content):
                passed, log = test({"tests/test_empty.py": content})
                self.assertFalse(passed)
                self.assertIn("No effective unittest cases", log)

    def test_no_sandbox_no_execution(self):
        with (
            patch(
                "continuum_code.execution.runner.sandbox.problem", return_value="No."
            ),
            patch("continuum_code.execution.runner.subprocess.Popen") as spawn,
        ):
            self.assertFalse(test({"tests/test_envio.py": PASS})[0])
        spawn.assert_not_called()

    def test_function_only_module_cannot_be_reported_as_verified(self):
        passed, log = test(
            {
                "test_root.py": PASS,
                "qa/test_extra.py": "def test_prices(): assert False",
            }
        )
        self.assertFalse(passed)
        self.assertIn("without unittest cases", log)
        self.assertIn("qa/test_extra.py", log)

    def test_syntax_error_keeps_the_failure_visible(self):
        passed, log = test(
            {"test_root.py": PASS, "qa/test_other.py": "def syntax error"}
        )
        self.assertFalse(passed)
        self.assertIn("SyntaxError", log)
