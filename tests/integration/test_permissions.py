"""Exercise approval decisions at the retry, check and write boundaries."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.terminal import settings


def reply(path, before, after):
    return {"reply": "Proposed", "file": path, "before": before, "after": after}


HELLO = reply("hello.py", "", 'print("Hello, World!")\n')
ORIGINAL = "def total(items):\n    return sum(items)\n"
FIX = reply("carrito.py", "sum(items)", "sum(items) * 0.9")
TEST = """import unittest
from carrito import total
class Cart(unittest.TestCase):
    def test_discount(self):
        self.assertEqual(total([600, 400]), 900)
"""


class Permissions(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(temp / "data")))
        self.root = temp / "project"
        self.root.mkdir()
        self.cart = self.root / "carrito.py"
        self.cart.write_text(ORIGINAL)
        self.s = app.Session(self.root)
        self.addCleanup(self.s.store.db.close)

    def select(self, name):
        with patch.object(app, "yes", return_value=True):
            self.s.command("/permissions " + name)

    def test_hello_retry_cannot_silently_change_carrito(self):
        (self.root / "test_carrito.py").write_text(TEST)
        self.s.mode = "direct"
        with (
            patch.object(app, "propose", side_effect=[HELLO, FIX]),
            patch.object(
                app, "yes", side_effect=lambda q: q.startswith("Run ")
            ) as consent,
        ):
            self.s.run("Create a Python Hello World")
        self.assertEqual(self.cart.read_text(), ORIGINAL)
        self.assertFalse((self.root / "hello.py").exists())
        self.assertEqual(set(self.s.pending()), {"hello.py"})
        self.assertIn("carrito.py", consent.call_args_list[-1].args[0])
        self.assertIsNone(self.s.verified)

    def test_explicit_expansion_is_checked_before_applying(self):
        (self.root / "test_carrito.py").write_text(TEST)
        self.select("auto")
        with (
            patch.object(app, "propose", side_effect=[HELLO, FIX]),
            patch.object(app, "yes", return_value=True) as consent,
        ):
            self.s.run("Create a Python Hello World")
        consent.assert_called_once()
        self.assertIn("carrito.py", consent.call_args.args[0])
        self.assertIn("0.9", self.cart.read_text())
        self.assertTrue((self.root / "hello.py").exists())

    def test_auto_allows_new_but_asks_for_unverified_existing(self):
        self.select("auto")
        with (
            patch.object(app, "yes", return_value=False) as consent,
            patch.object(app, "propose", side_effect=[HELLO, FIX]),
        ):
            self.s.run("create")
            consent.assert_not_called()
            self.s.run("edit")
            consent.assert_called_once()
        self.assertTrue((self.root / "hello.py").exists())
        self.assertEqual(self.cart.read_text(), ORIGINAL)

    def test_full_is_explicit_and_only_for_this_chat(self):
        with patch.object(app, "yes", return_value=False):
            self.s.command("/permissions full")
        self.assertEqual(self.s.mode, "isolated")
        self.select("full")
        with (
            patch.object(app, "yes", return_value=False) as consent,
            patch.object(app, "propose", return_value=FIX),
        ):
            self.s.run("edit")
            consent.assert_not_called()
        self.assertIn("0.9", self.cart.read_text())
        self.s.start_fresh(choose=False)
        self.assertEqual(self.s.permission, "ask")

    def test_ask_never_writes_without_approval(self):
        self.select("full")
        self.select("ask")
        with (
            patch.object(app, "yes", return_value=False),
            patch.object(app, "propose", return_value=HELLO),
        ):
            self.s.run("create")
        self.assertFalse((self.root / "hello.py").exists())
        self.assertTrue(self.s.pending())
        with self.assertRaises(ValueError):
            self.s.command("/permissions full")

    def test_auto_does_not_authorize_modified_tests(self):
        self.select("auto")
        with (
            patch.object(app, "yes", return_value=False) as consent,
            patch.object(app, "propose", return_value=reply("test_cart.py", "", TEST)),
            patch.object(app.project_tests, "run") as run,
            self.assertRaisesRegex(ValueError, "protected"),
        ):
            self.s.run("fix the total")
        run.assert_not_called()
        consent.assert_not_called()
        self.assertFalse((self.root / "test_cart.py").exists())

    def test_auto_still_asks_before_running_tests_the_ai_wrote(self):
        self.select("auto")
        with (
            patch.object(app, "yes", return_value=False) as consent,
            patch.object(app, "propose", return_value=reply("test_cart.py", "", TEST)),
            patch.object(app.project_tests, "run") as run,
        ):
            self.s.run("add tests")
        run.assert_not_called()
        consent.assert_called_once()
        self.assertIn("test_cart.py", self.s.pending())
        self.assertFalse((self.root / "test_cart.py").exists())

    def test_changed_test_inputs_require_new_consent_even_in_full(self):
        self.select("full")
        self.s.files["test_cart.py"] = TEST
        with patch.object(app, "yes", return_value=False) as consent:
            self.assertFalse(self.s.authorize())
        consent.assert_called_once()
        self.assertIsNone(self.s.verified)

    def test_plan_denied_exit_and_reset_full_on_resume(self):
        self.select("full")
        self.s.log("user", "hello", kind="request")
        self.s.save()
        self.s.resume(str(self.s.store.id))
        self.assertEqual(self.s.permission, "ask")
        self.s.command("/plan")
        with patch.object(app, "yes", return_value=False):
            for mode in ("full", "auto", "ask"):
                self.s.command("/permissions " + mode)
                self.assertEqual(self.s.mode, "plan")

    def test_full_still_blocks_unapproved_expansion(self):
        (self.root / "test_carrito.py").write_text(TEST)
        self.select("full")
        with (
            patch.object(app, "propose", side_effect=[HELLO, FIX]),
            patch.object(
                app.project_tests, "run", return_value=(False, "1000 != 900")
            ) as run,
            patch.object(app, "yes", return_value=False) as consent,
        ):
            self.s.run("create")
        run.assert_called_once()
        consent.assert_called_once()
        self.assertIn("carrito.py", consent.call_args.args[0])
        self.assertEqual(self.cart.read_text(), ORIGINAL)
        self.assertEqual(set(self.s.pending()), {"hello.py"})

    def test_no_elevation_from_invalid_mode_or_cancel(self):
        with self.assertRaises(ValueError):
            self.s.command("/permissions unknown")
        with patch("builtins.input", return_value=""):
            self.s.command("/permissions")
        self.assertEqual(self.s.permission, "ask")
        self.select("full")
        with patch("builtins.input", return_value=""):
            self.s.command("/workspace")
        self.assertEqual(self.s.permission, "ask")

    def test_selector_arrows_tab_paste_escape(self):
        menu = settings.PermissionMenu("ask")
        for key in ("\033[200~", "3", "\n", "\033[201~"):
            self.assertIsNone(menu.handle(key))
        self.assertEqual(menu.handle("\n"), "ask")
        menu.handle("\033[B")
        self.assertEqual(menu.handle("\n"), "auto")
        menu.handle("\t")
        self.assertEqual(menu.handle("\n"), "full")
        menu.handle("\033[Z")
        self.assertEqual(menu.handle("\n"), "auto")
        self.assertEqual(menu.handle("\033"), "close")
