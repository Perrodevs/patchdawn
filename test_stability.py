"""Failure cases on disposable projects. No inference, real browser or MCP."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import usage
from console_view import Composer
from continuum import Session
from providers import Model, request, vision_available


class Stability(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = directory / "Proyecto local"
        self.root.mkdir()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(directory / "state"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.path = self.root / "a.py"
        self.path.write_text("x=1")
        self.s = self.open()
        self.s.mode = "directo"

    def open(self):
        s = Session(self.root)
        self.addCleanup(s.store.db.close)
        return s

    def propose(self, extra=()):
        return patch(
            "continuum.propose",
            return_value={
                "reply": "cambio",
                "edits": [{"file": "a.py", "before": "1", "after": "2"}, *extra],
            },
        )

    def test_no_suite_mixed_denial(self):
        with (
            self.propose([{"file": "b.txt", "before": "", "after": "nuevo"}]),
            patch("builtins.input", return_value="n") as ask,
        ):
            self.s.command("modifica ambos")
        ask.assert_called_once()
        self.assertEqual(self.path.read_text(), "x=1")
        self.assertFalse((self.root / "b.txt").exists())
        self.assertEqual(len(self.s.pending()), 2)

    def test_create_without_suite(self):
        with (
            patch(
                "continuum.propose",
                return_value={
                    "reply": "ok",
                    "edits": [{"file": "b.txt", "before": "", "after": "nuevo"}],
                },
            ),
            patch("builtins.input", side_effect=AssertionError),
        ):
            self.s.command("crea")
        self.assertEqual((self.root / "b.txt").read_text(), "nuevo")

    def test_failure_needs_explicit_override(self):
        (self.root / "test_a.py").write_text("pass")
        with (
            patch(
                "continuum.propose",
                side_effect=[
                    {
                        "reply": "cambio",
                        "edits": [
                            {"file": "a.py", "before": str(i), "after": str(i + 1)}
                        ],
                    }
                    for i in range(1, 4)
                ],
            ),
            patch("builtins.input", return_value="s") as ask,
            patch("continuum.test", return_value=(False, "error")),
        ):
            self.s.command("corrige")
        self.assertEqual(self.path.read_text(), "x=1")
        ask.assert_called_once()
        with patch("builtins.input", return_value="n"):
            self.s.command("/apply")
        self.assertEqual(self.path.read_text(), "x=1")
        with patch("builtins.input", return_value="s") as confirm:
            self.s.command("/apply")
            self.assertIn("fallidas", confirm.call_args.args[0])
            self.assertEqual(self.path.read_text(), "x=4")
            self.s.command("/batch undo")
        self.assertEqual(self.path.read_text(), "x=1")

    def test_concurrent_dependency(self):
        (self.root / "test_a.py").write_text("pass")
        other = self.root / "b.py"
        seen = []

        def run(files, root):
            seen.append(files.get("b.py"))
            other.write_text("cambio externo")
            return True, "ok"

        with (
            self.propose(),
            patch("builtins.input", return_value="s") as ask,
            patch("continuum.test", side_effect=run),
        ):
            self.s.command("cambia")
        self.assertEqual(seen, [None, "cambio externo"])
        ask.assert_called_once()
        self.assertEqual(self.path.read_text(), "x=2")

    def test_new_tests_require_new_consent(self):
        (self.root / "test_a.py").write_text("pass")

        def run(files, root):
            (self.root / "test_other.py").write_text("pass")
            return True, "ok"

        with (
            self.propose(),
            patch("builtins.input", return_value="s"),
            patch("continuum.test", side_effect=run) as execute,
            self.assertRaisesRegex(ValueError, "Autoriza"),
        ):
            self.s.command("cambia")
        execute.assert_called_once()
        self.assertEqual(self.path.read_text(), "x=1")

    def test_concurrent_target(self):
        (self.root / "test_a.py").write_text("pass")

        def run(files, root):
            self.path.write_text("manual")
            return True, "ok"

        with (
            self.propose(),
            patch("builtins.input", return_value="s"),
            patch("continuum.test", side_effect=run),
            self.assertRaisesRegex(ValueError, "Conflicto"),
        ):
            self.s.command("cambia")
        self.assertEqual(self.path.read_text(), "manual")

    def test_resume_and_undo_three(self):
        self.s.files.update({"a.py": "x=2", "b.md": "two", "c.txt": "three"})
        self.s.apply()
        again = self.open()
        again.resume("")
        self.assertEqual(len(again.store.last_batch()), 3)
        self.path.write_text("manual")
        with patch("builtins.input", return_value="s"), self.assertRaises(ValueError):
            again.command("/batch undo")
        self.assertEqual((self.root / "c.txt").read_text(), "three")
        self.path.write_text("x=2")
        with patch("builtins.input", return_value="s"):
            again.command("/batch undo")
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(self.path.read_text(), "x=1")

    def test_plugin_refresh_and_exclusion(self):
        self.s.stage_plugin("demo", "fix", "a.py", "x=1", "x=2")
        (self.root / "test_a.py").write_text("pass")
        with (
            patch("builtins.input", return_value="s"),
            patch("continuum.test", return_value=(True, "ok")) as run,
        ):
            self.s.command("/test")
            self.assertIn("test_a.py", run.call_args.args[0])
            (self.root / ".continuumignore").write_text("a.py")
            with self.assertRaises(ValueError):
                self.s.command("/apply")
        self.assertEqual(self.path.read_text(), "x=1")

    def test_browser_declined(self):
        (self.root / "index.html").write_text("<button>OK</button>")
        with (
            patch("continuum.web_ready", return_value=True),
            patch("builtins.input", return_value="n"),
            patch("continuum.inspect_web") as web,
        ):
            self.s.command("/web")
        web.assert_not_called()
        self.assertFalse(self.s.pending())

    def test_web_drift(self):
        (self.root / "index.html").write_text('<script src="a.js"></script>')
        (self.root / "a.js").write_text("first")
        self.s.reset()
        self.s.files["a.js"] = "next"
        snapshots = []

        def inspect(files, page, model):
            snapshots.append(files[page])
            (self.root / page).write_text('<script src="a.js"></script>updated')
            return True, "ok"

        with (
            patch("continuum.web_ready", return_value=True),
            patch("builtins.input", return_value="s"),
            patch("continuum.inspect_web", side_effect=inspect),
        ):
            self.s.command("/web")
        self.assertEqual(len(snapshots), 2)
        self.assertIn("updated", snapshots[-1])

    def test_no_remote_content(self):
        for provider, path in (
            ("Ollama", "/api/chat"),
            ("LM Studio", "/v1/chat/completions"),
        ):
            with (
                patch("providers.models", return_value=[]),
                patch("http.client.HTTPConnection") as transport,
                self.assertRaisesRegex(ValueError, "remoto"),
            ):
                request(provider, path, {"model": "local", "messages": ["private"]})
            transport.assert_not_called()
        self.assertFalse(vision_available(Model("OpenAI", "external")))

    def test_usage_persists_without_double_counting(self):
        with usage.capture() as counts:
            usage.record(
                {
                    "usage": {
                        "prompt_tokens": 9,
                        "completion_tokens": 4,
                        "prompt_tokens_details": {"cached_tokens": 3},
                    }
                }
            )
            usage.record({"prompt_eval_count": 8, "eval_count": 1})
            usage.record({})
        usage.save(self.s, counts)
        again = self.open()
        for _ in range(2):
            again.resume("")
            total = usage.summary(again.store)
            self.assertIn("total 22", total)
            self.assertIn("incluida 3", total)
            self.assertIn("parcial", total)

    def test_keyboard(self):
        editor = Composer()
        editor.commands = {"/context": "uso", "/compact": "resumen"}
        editor.edit("/")
        editor.edit("\033[B")
        editor.edit("\t")
        self.assertEqual(editor.text, "/compact")
        editor.edit("\x15")
        editor.edit("\033[200~")
        for char in "hola\n/exit":
            self.assertFalse(editor.edit(char))
        editor.edit("\033[201~")
        self.assertEqual(editor.text, "hola /exit")

    def test_unrelated_suite_does_not_trigger_web_repair(self):
        (self.root / "index.html").write_text("<p>OK</p>")
        (self.root / "test_a.py").write_text("pass")
        with (
            patch("continuum.web_ready", return_value=True),
            patch("builtins.input", return_value="s"),
            patch("continuum.test", return_value=(False, "unrelated failure")),
            patch("continuum.inspect_web", return_value=(True, "ok")),
            patch("continuum.propose") as propose,
        ):
            self.s.command("/web index.html")
        propose.assert_not_called()
        self.assertFalse(self.s.pending())

    def test_local_one_line_with_echo(self):
        import json

        from parallel_edits import messages
        from providers import ask

        source = "def f():\n    return 1\n# fin\n"
        prompt = messages("a.py", "Change 'return 1' to 'return 2'", source)
        for tail in ("# fin", "# unrelated"):
            edit = {
                "file": "a.py",
                "before": "    return 1",
                "after": "return 2\n" + tail,
            }
            result = {
                "message": {"content": json.dumps({"edits": [edit], "reply": "ok"})}
            }
            with patch("providers.request", return_value=result):
                if tail == "# fin":
                    change = ask(Model("Ollama", "local"), prompt, edit_path="a.py")
                    self.assertEqual(change["edits"][0]["after"], "    return 2")
                else:
                    with self.assertRaisesRegex(ValueError, "una sola línea"):
                        ask(Model("Ollama", "local"), prompt, edit_path="a.py")

    def test_finder_denial_and_outside(self):
        with (
            patch("builtins.input", return_value="n"),
            patch("continuum.subprocess.run") as run,
        ):
            self.s.command("/finder a.py")
            with self.assertRaises((OSError, ValueError)):
                self.s.command("/finder ../outside.py")
        run.assert_not_called()
