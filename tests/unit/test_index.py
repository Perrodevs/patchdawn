import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import excerpts
from continuum_code.workspace.project_index import Index


class ProjectIndexTests(unittest.TestCase):
    def setUp(self):
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(parent / "state")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.root = parent / "one"
        self.root.mkdir()
        (self.root / "main.py").write_text("from price import total\nprint(total(4))\n")
        self.source = self.root / "price.py"
        self.source.write_text("def total(n):\n    return n*4\n")
        self.s = Session(self.root)
        self.addCleanup(self.s.store.db.close)

    def test_incremental_add_delete_and_rename(self):
        self.s.command("/index total")
        self.assertIn("price.py:1 · disk · definition", self.out.getvalue())
        self.s.command("/refs total")
        self.assertIn("main.py:2 · disk · reference", self.out.getvalue())
        self.assertEqual(self.s.index.changed, 0)
        self.s.command("/deps main.py")
        self.assertIn("import · price", self.out.getvalue())
        self.source.rename(self.root / "renamed.py")
        self.s.command("/index")
        self.assertEqual(self.s.index.changed, 1)
        self.assertNotIn("price.py", self.s.index.entries)
        (self.root / "renamed.py").write_text("def broken(\n")
        self.s.command("/index")
        self.assertEqual(self.s.index.skipped, ["renamed.py"])
        self.assertEqual(list(self.s.index.matches("total", "definition")), [])

    def test_scope_and_proposal(self):
        self.s.files["price.py"] = "def proposal(): pass"
        self.s.command("/index proposal")
        self.assertIn("price.py:1 · proposal", self.out.getvalue())
        self.s.files = self.s.base.copy()
        self.source.write_text('password="sensitive"\n')
        (self.root / "other.py").symlink_to(self.source)
        self.s.command("/index")
        self.assertEqual(list(self.s.index.entries), ["main.py"])
        self.assertEqual(self.s.history, [])

    def test_local_budget_focus(self):
        files = {f"{i}.py": "x=1\n" * 120 for i in range(10)}
        files["large.py"] = "# padding\n" * 500 + "def calculate_total(n): return n\n"
        context, names = excerpts(
            files, "Explain calculate_total", "", Budget(), Index()
        )
        self.assertEqual(names[0], "large.py")
        self.assertIn("def calculate_total", context)
        self.assertIn("lines 500-501 of 501", context)
        self.assertLessEqual(Budget().tokens(context), Budget().capacity // 2)
