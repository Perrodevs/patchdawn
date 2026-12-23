import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as cli
from continuum_code.execution.web_assets import missing_assets
from continuum_code.execution.web_check import WebResult
from continuum_code.memory.context_window import Budget, active, condense, percentage
from continuum_code.models import providers


def create(name="app/main.js", content="const x = 1;"):
    return {"file": name, "before": "", "after": content}


class Workflows(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        env = patch.dict(os.environ, CONTINUUM_HOME=str(self.root / ".state"))
        env.start()
        self.addCleanup(env.stop)
        self.s = self.session()
        self.path = self.root / "app/main.js"

    def session(self):
        s = cli.Session(self.root)
        self.addCleanup(s.store.db.close)
        return s

    def test_startup_and_new(self):
        with (
            patch("builtins.input", side_effect=["2", "s", "/new", "3", "/exit"]),
            patch.object(Budget, "for_model", return_value=Budget()),
        ):
            self.assertEqual(cli.chat(self.s), 0)
        self.assertEqual(self.s.mode, "plan")

    def test_denied_returns_to_isolation(self):
        with patch("builtins.input", side_effect=["x", "2", "n", "2", "s", ""]):
            self.s.command("/permissions")
            self.assertEqual(self.s.mode, "isolated")
            self.s.command("/workspace")
            self.assertEqual(self.s.mode, "direct")
            self.s.command("/workspace")
            self.assertEqual(self.s.mode, "isolated")

    def test_slash(self):
        with redirect_stdout(io.StringIO()) as output:
            self.s.command("/co")
        self.assertIn("/compact", output.getvalue())
        self.assertIn("/context", output.getvalue())
        self.assertNotIn("/undo", output.getvalue())

    def test_isolated_resume_apply_undo(self):
        with (
            patch(
                "continuum_code.core.app.propose",
                return_value={"reply": "ok", "edits": [create()]},
            ),
            patch("builtins.input", return_value="n"),
        ):
            self.s.run("crea")
        self.assertFalse(self.path.parent.exists())
        again = self.session()
        again.command("/resume")
        self.assertIsNone(again.pending()["app/main.js"][0])
        with patch("builtins.input", return_value="s"):
            again.command("/apply")
            self.assertEqual(self.path.read_text(), create()["after"])
            again.command("/undo")
        self.assertFalse(self.path.exists())

    def test_discard(self):
        self.s.files = cli.changes({}, [create()])
        with patch("builtins.input", return_value="s"):
            self.s.command("/discard")
        self.assertFalse(self.path.parent.exists() or self.s.pending())

    def test_collision_before_apply(self):
        self.s.files = cli.changes({}, [create("a.js"), create()])
        self.path.parent.mkdir()
        self.path.write_text("manual")
        with self.assertRaises(ValueError):
            self.s.apply()
        self.assertEqual(self.path.read_text(), "manual")
        self.assertFalse((self.root / "a.js").exists())

    def test_manual_after_creation(self):
        self.s.files = cli.changes({}, [create()])
        self.s.apply()
        self.path.write_text("manual")
        with self.assertRaises(ValueError):
            self.s.revert("")
        self.assertEqual(self.path.read_text(), "manual")

    def test_no_overwrite(self):
        for name in (
            "../otro.js",
            "/tmp/hola.js",
            "app//file.txt",
            ".env",
            "a/test.py",
            "AGENTS.md",
            "x/../app/main.js",
            "token.py",
            "boot.command",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                cli.changes({}, [create(name)])
        with self.assertRaises(ValueError):
            cli.changes({"app/main.js": ""}, [create()])

    def test_linked_parents(self):
        (self.root / "folder").mkdir()
        self.path.parent.symlink_to(self.root / "folder")
        self.s.files = cli.changes({}, [create()])
        with self.assertRaises(ValueError):
            self.s.apply()
        self.assertFalse(self.path.exists())

    def test_followup(self):
        page = create("app/index.html", '<script src="./main.js?v=1"></script>')
        with patch(
            "continuum_code.core.app.propose",
            side_effect=[{"reply": "p", "edits": [page]}, {"edits": [create()]}],
        ):
            self.s.mode = "direct"
            with (
                patch("continuum_code.core.app.web_ready", return_value=True),
                patch("builtins.input", return_value="s"),
                patch(
                    "continuum_code.core.app.inspect_web",
                    return_value=WebResult(True, "OK"),
                ),
            ):
                self.s.run("crea una web")
        self.assertTrue(self.path.exists())

    def test_malformed_followup_writes_nothing(self):
        page = create("app/index.html", '<link rel="stylesheet" href="a.css">')
        self.s.mode = "direct"
        with (
            patch(
                "continuum_code.core.app.propose",
                side_effect=[{"reply": "p", "edits": [page]}, {"edits": [create()]}],
            ),
            self.assertRaises(ValueError),
        ):
            self.s.run("crea")
        self.assertFalse(self.path.parent.exists() or self.s.pending())

    def test_duplicate_directory_in_html(self):
        page = create("app/index.html", '<script src="app/main.js?v=1"></script>')
        items = self.s.complete_site("crea una web", [page, create()])
        self.assertIn('src="main.js?v=1"', items["app/index.html"])
        page = create("app/index.html", '<script src="app/main.js"></script>')
        nested = self.s.complete_site("crea una web", [page, create("app/app/main.js")])
        self.assertIn('src="app/main.js"', nested["app/index.html"])

    def test_explicit_split(self):
        page = create(
            "app/index.html", "<style>h1{color:red}</style><script>alert(1)</script>"
        )
        items = self.s.complete_site("en tres archivos", [page])
        self.assertEqual(
            set(items), {"app/index.html", "app/styles.css", "app/game.js"}
        )
        self.assertEqual(
            missing_assets({"app/index.html": items["app/index.html"]}, items), []
        )

    def test_persistent_auto_summary(self):
        with patch.object(Budget, "for_model", return_value=Budget()):
            self.s.log("user", "No tocar las tests")
            for i in range(55):
                self.s.log("assistant", "datos " * 40 + str(i))
            self.s.log("assistant", "FAILED · ejemplo")
            self.s.save()
            self.assertLess(self.s.context_status(), 100)
            again = self.session()
            again.command("/resume")
            self.assertEqual(len(again.history), 58)
            self.assertEqual(len(active(again.history)), 1)
            self.assertIn("No tocar", active(again.history)[0]["content"])
            self.assertIn("FAILED", active(again.history)[0]["content"])
            self.assertEqual(again.history[0], self.s.history[0])


class Window(unittest.TestCase):
    def test_threshold(self):
        b = Budget()
        work = [{"role": "user", "content": "objetivo " * 100}]
        size = b.cost(work)
        self.assertFalse(condense(work, b, size + 1))
        self.assertTrue(condense(work, b, size))
        self.assertLess(percentage(b.cost(active(work)), size), 100)

    def test_auto_compact_twice(self):
        h = [{"role": "user", "content": "No borrar datos"}]
        for n in range(2):
            h.append({"role": "assistant", "content": str(n) * 20000})
            messages = providers.messages_for("sigue", h, "", "")
            self.assertIn("No borrar datos", messages[-1]["content"])
            self.assertTrue(all(set(item) == {"role", "content"} for item in messages))
        self.assertEqual(len(h), 5)

    def test_overflow_blocked(self):
        with self.assertRaises(ValueError):
            providers.messages_for("z" * 25000, [], "", "")
        h = [{"role": "user", "content": "No tocar " + "X" * 22500, "pinned": True}]
        with self.assertRaises(ValueError):
            providers.messages_for("sigue", h, "", "")
        self.assertEqual(len(h), 1)

    def test_old_wishes_never_block_the_chat(self):
        wishes = [f"No tocar {n} " + "x" * 900 for n in range(40)]
        h = [{"role": "user", "content": text} for text in wishes]
        h.insert(0, {"role": "user", "content": "Keep this", "pinned": True})
        out = io.StringIO()
        with redirect_stdout(out):
            messages = providers.messages_for("sigue", h, "", "")
        text = "".join(item["content"] for item in messages)
        self.assertIn("Keep this", text)
        self.assertIn("No tocar 39", text)
        self.assertNotIn("No tocar 5 ", text)
        self.assertIn("older instructions left out", out.getvalue())

    def test_manual(self):
        h = [{"role": "assistant", "content": "x" * 2000}]
        self.assertTrue(condense(h, Budget(), 4000, True))
        self.assertFalse(condense(h, Budget(), 4000, True))
        self.assertEqual(len(h), 2)


class Retry(unittest.TestCase):
    def test_empty_promise(self):
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(
                providers,
                "ask",
                side_effect=[
                    {"reply": "Crearé", "edits": []},
                    {"reply": "Proposal", "edits": [create()]},
                ],
            ) as ask,
        ):
            reply = providers.propose(
                providers.Model(), {}, [], "oye oye, puedes crear un juego en HTML"
            )
            self.assertEqual(ask.call_count, 2)
            self.assertTrue(ask.call_args.kwargs["require_creation"])
            self.assertEqual(reply["edits"], [create()])

    def test_no_forced_writes(self):
        for prompt in [
            "Haz un summary de mi archivo",
            "Crea un plan para un juego",
            "Solo analiza y da un plan sin editar. Crea una web",
            "Crea una web sin escribir files",
            "Hola",
        ]:
            with (
                self.subTest(prompt=prompt),
                patch.object(Budget, "for_model", return_value=Budget()),
                patch.object(
                    providers, "ask", return_value={"reply": "respuesta", "edits": []}
                ) as ask,
            ):
                providers.propose(providers.Model(), {}, [], prompt)
                self.assertEqual(ask.call_count, 1)

    def test_creation_retry_may_not_edit(self):
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(
                providers,
                "ask",
                side_effect=[
                    {"reply": "Crearé", "edits": []},
                    {"reply": "Proposal", "edits": [{**create(), "before": "x"}]},
                ],
            ),
            self.assertRaises(ValueError),
        ):
            providers.propose(providers.Model(), {}, [], "Crea una web")
