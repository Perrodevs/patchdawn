"""The map separates links that imports prove from guesses, and hides exclusions."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.workspace import project_map
from continuum_code.workspace.project_index import Index


def built(files):
    index = Index()
    return project_map.build(files, index), index


class ProjectMap(unittest.TestCase):
    def test_python_links_are_exact_or_marked_as_guesses(self):
        files = {
            "shop/__init__.py": "",
            "shop/prices.py": "def total(x):\n    return x\n",
            "shop/cart.py": "from .prices import total\nimport json\n",
            "shop/api.py": "from shop import cart\nfrom flask import Flask\n",
            "lib/deep/util.py": "A = 1\n",
            "tool.py": "import deep.util\n",
            "tests/test_cart.py": "from shop.cart import total\n",
        }
        found, _ = built(files)
        self.assertEqual(found.links["shop/cart.py"], {"shop/prices.py": True})
        self.assertEqual(found.links["shop/api.py"], {"shop/cart.py": True})
        self.assertEqual(found.links["tool.py"], {"lib/deep/util.py": False})
        self.assertEqual(found.outside["shop/cart.py"], {"json"})
        self.assertEqual(found.outside["shop/api.py"], {"flask"})
        near = project_map.reach(found, ["shop/prices.py"])
        self.assertEqual(near["shop/cart.py"], (1, True))
        self.assertEqual(near["tests/test_cart.py"], (2, True))

    def test_impact_keeps_unrelated_names_apart(self):
        files = {
            "prices.py": "def total(x):\n    return x\n",
            "cart.py": "import prices\nprint(prices.total(2))\n",
            "page.py": "import cart\n",
            "report.py": "def show(total):\n    return total\n",
            "test_cart.py": "import cart\n",
        }
        found, index = built(files)
        out = "\n".join(project_map.impact("total", files, index, found))
        before, _, after = out.partition("Same name, no import found")
        self.assertIn("Defined in prices.py", before)
        self.assertIn("cart.py:2", before)
        self.assertNotIn("report.py", before)
        self.assertRegex(after, r"report\.py:\d+ · guess")
        self.assertIn("page.py · 2 steps", after)
        self.assertIn("test_cart.py", after.partition("Tests that reach it")[2])
        with self.assertRaisesRegex(ValueError, "No file or symbol"):
            list(project_map.impact("nothing", files, index, found))

    def test_other_languages(self):
        files = {
            "index.html": '<script src="src/app.js"></script><a href="https://x.y">',
            "src/app.js": "import { a } from './util';\nimport React from 'react';\n",
            "src/util/index.ts": "export const a = 1;\n",
            "src/alias.ts": "import { a } from '@/util';\n",
            "go.mod": "module example.com/shop\n",
            "main.go": 'package main\nimport "example.com/shop/store"\n',
            "store/store.go": "package store\n",
            "src/main.rs": "mod cart;\nuse crate::cart::Cart;\nuse serde::Ser;\n",
            "src/cart.rs": "pub struct Cart;\n",
        }
        found, _ = built(files)
        self.assertEqual(found.links["index.html"], {"src/app.js": True})
        self.assertEqual(found.links["src/app.js"], {"src/util/index.ts": True})
        self.assertEqual(found.links["src/alias.ts"], {"src/util/index.ts": False})
        self.assertEqual(found.links["main.go"], {"store/store.go": True})
        self.assertEqual(found.links["src/main.rs"], {"src/cart.rs": True})
        self.assertEqual(found.outside["src/app.js"], {"react"})
        self.assertEqual(found.outside["src/main.rs"], {"serde"})
        self.assertIn("main.go", [entry[0] for entry in found.entries])

    def test_routes(self):
        files = {
            "api.py": (
                "@app.get('/items')\ndef items(): pass\n"
                "@app.route('/pay', methods=['POST'])\ndef pay(): pass\n"
                "@cache.get('no-route')\ndef other(): pass\n"
            ),
            "shop/urls.py": "urlpatterns = [path('home/', views.home)]\n",
            "server.js": "app.post('/login', go)\nmap.get('/no', 1)\n",
            "app/(site)/blog/page.tsx": "export default 1\n",
        }
        found, _ = built(files)
        rows = {(verb, path, name) for verb, path, name, *_ in found.routes}
        self.assertEqual(
            rows,
            {
                ("GET", "/items", "api.py"),
                ("POST", "/pay", "api.py"),
                ("ANY", "/home/", "shop/urls.py"),
                ("POST", "/login", "server.js"),
                ("PAGE", "/blog", "app/(site)/blog/page.tsx"),
            },
        )

    def test_loops_and_long_chains(self):
        files = {f"m{n}.py": f"import m{n + 1}\n" for n in range(3000)}
        files |= {"a.py": "import b\n", "b.py": "import a\n"}
        found, _ = built(files)
        self.assertEqual(project_map.cycles(found), [["a.py", "b.py"]])
        self.assertEqual(len(project_map.reach(found, ["m2999.py"])), 2999)

    def test_broken_files_are_named_and_never_stop_the_map(self):
        found, _ = built({"bad.py": "def (", "ok.py": "import bad\n"})
        self.assertEqual(found.unread, ["bad.py"])
        self.assertEqual(found.links["ok.py"], {"bad.py": True})

    def test_command_never_reads_excluded_files(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        project = root / "p"
        (project / "private").mkdir(parents=True)
        (project / ".agentignore").write_text("private/\n")
        (project / "private/plans.py").write_text("import cart\nSECRET_PLAN = 1\n")
        (project / "cart.py").write_text("import private.plans\n\nclass Cart: pass\n")
        (project / "page.py").write_text("from cart import Cart\nCart()\n")
        session = Session(project)
        self.addCleanup(session.store.db.close)

        def run(line):
            with redirect_stdout(io.StringIO()) as out:
                session.command(line)
            return out.getvalue()

        for line in ("/map", "/map cart.py", "/map impact Cart", "/map impact cart.py"):
            out = run(line)
            self.assertNotIn("plans", out, line)
            self.assertNotIn("SECRET_PLAN", out)
        self.assertRegex(run("/map impact Cart"), r"page\.py:1, 2")
        self.assertIn("Used by", run("/map cart.py"))
        self.assertIn("No loops", run("/map cycles"))
        self.assertIn("No routes", run("/map routes"))
        with self.assertRaisesRegex(ValueError, "Use /map"):
            session.command("/map private/plans.py")


if __name__ == "__main__":
    unittest.main()


class IncrementalMapTests(unittest.TestCase):
    def test_reuse_syntax_and_resolve_against_current_inventory(self):
        import ast

        index = Index()
        files = {"app.py": "from prices import total\n", "broken.py": "def bad("}
        with patch.object(ast, "parse", wraps=ast.parse) as parse:
            first = project_map.build(files, index)
            self.assertEqual(parse.call_count, 2)
            self.assertEqual(first.unread, ["broken.py"])
            self.assertEqual(first.outside["app.py"], {"prices"})
            second = project_map.build(files.copy(), index)
            self.assertEqual(parse.call_count, 2)
            self.assertEqual(second.unread, ["broken.py"])
            files["prices.py"] = "total=12"
            self.assertEqual(
                project_map.build(files, index).links["app.py"], {"prices.py": True}
            )
            self.assertEqual(parse.call_count, 3)
            files["prices.py"] = "other=12"
            self.assertEqual(
                project_map.build(files, index).links["app.py"], {"prices.py": False}
            )
            self.assertEqual(parse.call_count, 4)
            del files["prices.py"]
            self.assertFalse(project_map.build(files, index).links["app.py"])
            self.assertNotIn("prices.py", index.python_facts)
            self.assertEqual(parse.call_count, 4)

    def test_rerank_only_changed_sources_and_drop_masked_or_removed(self):
        from continuum_code.workspace.workspace import masked_source

        index = Index()
        files = {"a.py": "def total(): pass", "b.py": "value=0"}
        hits = index.focus(files, "total")
        hits.clear()
        self.assertEqual(index.focus(files.copy(), "total"), {"a.py": (0, 1)})
        self.assertEqual(index.changed, 0)
        files["b.py"] = "total=0"
        self.assertEqual(len(index.focus(files, "total")), 2)
        self.assertEqual(index.changed, 1)
        self.assertFalse(index.focus(files, "value"))
        files["a.py"] = masked_source("a.py", 'password="sensitive"\ntotal=2')[0]
        del files["b.py"]
        self.assertEqual(index.focus(files, "total"), {})
        self.assertFalse(index.entries)
