import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.execution import runner
from continuum_code.workspace.workspace import PROTECTED

TYPESCRIPT = """import test from 'node:test';
import assert from 'node:assert/strict';
const double = (n: number): number => n * 2;
test('double', () => assert.equal(double(3), 6));
"""


class AdapterTests(unittest.TestCase):
    def test_discovery(self):
        files = {
            "test_app.py": "",
            "main.js": "",
            "cost.test.ts": "",
            "unit.spec.mts": "",
            "app.test.js": "",
            "app_test.go": "",
            "lib.rs": "#[test] fn test_add() {}",
        }
        self.assertEqual(
            runner.suites(files), ["unittest", "node", "typescript", "rust", "go"]
        )
        self.assertEqual(set(runner.scripts(files)), set(files) - {"main.js"})
        self.assertTrue(PROTECTED.search("app_test.go"))
        self.assertIn("rustc", runner.describe_suites(files))
        self.assertIn("read the environment", runner.describe_suites(files))

    def test_approval_is_for_the_detected_inputs(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, CONTINUUM_HOME=tmp + "/state"),
            redirect_stdout(io.StringIO()),
        ):
            root = Path(tmp, "app").resolve()
            root.mkdir()
            source = root / "unit.test.ts"
            source.write_text(TYPESCRIPT)
            session = Session(root)
            self.addCleanup(session.store.db.close)
            with (
                patch("continuum_code.core.app.test") as run,
                patch("builtins.input", return_value="n") as consent,
            ):
                session.command("/test")
                self.assertIn("TypeScript", consent.call_args.args[0])
                run.assert_not_called()
                consent.return_value = "y"
                self.assertTrue(session.authorize())
                source.write_text(TYPESCRIPT + "\n// changed")
                with self.assertRaisesRegex(ValueError, "authorize"):
                    session.check()
                run.assert_not_called()

    @unittest.skipUnless(runner.node_executable(), "Node unavailable")
    def test_native_typescript(self):
        passed, log = runner.test({"price.test.mts": TYPESCRIPT})
        self.assertTrue(passed, log)
        passed, log = runner.test(
            {"price.test.mts": TYPESCRIPT.replace(", 6)", ", 9)")}
        )
        self.assertFalse(passed)
        self.assertIn("ERR_ASSERTION", log)
