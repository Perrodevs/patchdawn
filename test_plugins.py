import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum import Session
from plugins import DEMO, complete, entries, lookup, manifest, parse
from providers import Model
from providers import ask as ask_model

EXAMPLE = Path(__file__).resolve().parent / "examples/plugins/notas.json"
FIND = "/plugin run calidad buscar mi archivo.py"
REPLACE = "/plugin run calidad traducir mi archivo.py"
REVIEW = "/plugin run calidad revisar mi archivo.py"


class Plugins(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "proyecto"
        self.root.mkdir()
        self.p = self.root / "mi archivo.py"
        self.original = b"# TODO: uno\r\n# FIXME: dos\r\n"
        self.p.write_bytes(self.original)
        env = patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.session = self.open_session()
        self.store = self.session.store
        self.cmd = self.session.command
        self.out = io.StringIO()
        capture = redirect_stdout(self.out)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def open_session(self, root=None):
        s = Session(root or self.root)
        self.addCleanup(s.store.db.close)
        return s

    def confirm(self, command):
        with patch("builtins.input", side_effect=["s"]) as ask:
            self.cmd(command)
            ask.assert_called_once()

    def demo(self):
        self.confirm("/plugin demo")
        self.confirm("/plugin enable calidad")

    def test_strict_version_and_keys(self):
        for delta in [
            {"api": True},
            {"api": 1.0},
            {"api": 2},
            {"version": "latest"},
            {"name": "../"},
            {"commands": {}},
            {"startup": "x"},
            {"commands": {"cmd": {"type": "exec"}}},
        ]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                parse(json.dumps({**DEMO, **delta}))
        for raw in ('{"api":1,"api":2}', "x" * 17000, "{", "[1]"):
            with self.assertRaises(ValueError):
                parse(raw)

    def test_denied_capabilities(self):
        for permissions in (
            ["read"],
            ["read", "propose", "network"],
            ["local-model", "propose", "read", "shell"],
            [{}, 1, None],
            ["read", "read", "read"],
        ):
            with self.assertRaises(ValueError):
                parse(json.dumps({**DEMO, "permissions": permissions}))
        for op in (
            {"type": "find", "terms": ["x"], "exec": "python"},
            {"type": "review", "prompt": "/apply"},
            {"type": "find", "terms": ["\n"]},
            {"type": "replace", "before": "", "after": "add"},
            {"type": []},
            {"type": "review", "prompt": "password='dummy'"},
        ):
            with self.assertRaises(ValueError):
                parse(json.dumps({**DEMO, "commands": {"x": op}}))

    def test_invalid_install_never_prompts(self):
        p = self.base / "bad.json"
        p.write_text(json.dumps({**DEMO, "permissions": ["write"]}))
        with patch("builtins.input") as ask, self.assertRaises(ValueError):
            self.cmd("/plugin install " + str(p))
        ask.assert_not_called()
        self.assertFalse(entries(self.store))

    def test_manifest_source_checks(self):
        link = self.base / "link.json"
        link.symlink_to(EXAMPLE)
        for path in [link, Path("rel.json"), self.p]:
            with self.assertRaises(ValueError):
                manifest(path)
        large = self.base / "big.json"
        large.write_bytes(b" " * 16385)
        with self.assertRaises(ValueError):
            manifest(large)

    def test_cancel_install_and_picker(self):
        with (
            patch("plugins.select_manifest", return_value=""),
            patch("builtins.input", return_value="") as ask,
        ):
            self.cmd("/plugin install")
            ask.assert_not_called()
            self.cmd("/plugin demo")
        self.assertFalse(entries(self.store))

    def test_disabled_by_default_and_project_specific(self):
        self.confirm("/plugin demo")
        with patch("builtins.input", return_value="n"):
            self.cmd("/plugin enable calidad")
        with (
            patch("plugins.read") as read,
            self.assertRaisesRegex(ValueError, "desactivado"),
        ):
            self.cmd(FIND)
        read.assert_not_called()
        self.confirm("/plugin enable calidad")
        self.assertEqual(lookup(self.open_session().store, "calidad")[0]["enabled"], 1)
        other = self.base / "otro"
        other.mkdir()
        self.assertFalse(entries(self.open_session(other).store))

    def test_example_snapshot_and_duplicate(self):
        source = self.base / "ejemplo de notas.json"
        source.write_bytes(EXAMPLE.read_bytes())
        with patch("plugins.select_manifest", return_value=str(source)):
            self.confirm("/plugin install")
        source.write_text("{}")
        self.confirm("/plugin enable notas")
        with self.assertRaises(ValueError):
            self.confirm("/plugin install " + str(EXAMPLE))
        self.assertEqual(lookup(self.store, "notas")[0]["enabled"], 1)
        self.cmd("/plugin show notas")
        self.assertIn("normalizar", self.out.getvalue())

    def test_remove_disable_and_completion(self):
        self.demo()
        self.assertIn("calidad", complete(self.store, "/plugin run"))
        self.assertIn("buscar", complete(self.store, "/plugin run calidad"))
        self.cmd("/plugin disable calidad")
        self.assertFalse(complete(self.store, "/plugin run calidad"))
        with patch("builtins.input", return_value="n"):
            self.cmd("/plugin remove calidad")
        self.assertTrue(entries(self.store))
        self.confirm("/plugin remove calidad")
        self.assertFalse(entries(self.store))

    def test_per_operation_no_read_on_rejection(self):
        self.demo()
        with (
            patch("builtins.input", return_value="") as ask,
            patch("plugins.read") as read,
            patch("plugins.ask") as propose,
        ):
            for command in (REVIEW, REPLACE, FIND, FIND):
                self.cmd(command)
            self.assertEqual(ask.call_count, 4)
            read.assert_not_called()
            propose.assert_not_called()
        self.assertFalse(self.session.history)
        self.assertFalse(self.session.pending())

    def test_disabled_from_another_session(self):
        self.demo()
        other = self.open_session()

        def revoke(_):
            other.command("/plugin disable calidad")
            return "s"

        with (
            patch("builtins.input", side_effect=revoke),
            patch("plugins.read") as read,
            self.assertRaisesRegex(ValueError, "cambió"),
        ):
            self.cmd(FIND)
        read.assert_not_called()

    def test_find_in_plan(self):
        self.demo()
        self.session.mode = "plan"
        self.confirm(FIND)
        self.assertIn("2 líneas con coincidencias", self.out.getvalue())
        self.assertFalse(self.session.history)
        with patch("builtins.input") as ask, self.assertRaises(ValueError):
            self.cmd(REPLACE)
        ask.assert_not_called()

    def test_no_escape_or_ignored_files(self):
        self.demo()
        (self.root / "link.py").symlink_to(self.p)
        (self.root / ".continuumignore").write_text("mi archivo.py\n")
        (self.root / "suspect.py").write_text("password = 'dummy'")
        for path in (
            "../outside.py",
            str(self.p),
            "link.py",
            "mi archivo.py",
            "suspect.py",
        ):
            with (
                self.subTest(path=path),
                patch("plugins.ask") as propose,
                self.assertRaises(ValueError),
            ):
                self.confirm("/plugin run calidad revisar " + path)
            propose.assert_not_called()

    def test_local_review_cannot_edit_or_expose_history(self):
        self.demo()
        self.session.mode = "directo"
        self.session.log("user", "historial privado")
        result = {
            "reply": "ok",
            "edits": [{"file": "x.py", "before": "", "after": "a"}],
        }
        with patch("plugins.ask", return_value=result) as ask:
            self.confirm(REVIEW)
            _, messages = ask.call_args.args
            self.assertEqual(ask.call_args.kwargs, {"review_only": True})
            self.assertEqual(len(messages), 2)
            prompt = messages[1]["content"]
            self.assertNotIn("historial privado", prompt)
            self.assertIn("FIXME", prompt)
        self.assertEqual(len(self.session.history), 1)
        self.assertFalse(self.session.pending())
        self.assertFalse((self.root / "x.py").exists())

    def test_cloud_and_local_failure(self):
        self.demo()
        with patch("plugins.ask", side_effect=ValueError("desconexión")) as ask:
            with self.assertRaisesRegex(ValueError, "desconexión"):
                self.confirm(REVIEW)
            self.assertEqual(self.session.model.provider, "LM Studio")
            self.session.model = Model("OpenAI", "externo")
            with self.assertRaisesRegex(ValueError, "local"):
                self.cmd(REVIEW)
            ask.assert_called_once()

    def test_proposal_resume_apply_undo(self):
        self.demo()
        self.confirm(REPLACE)
        self.assertEqual(self.p.read_bytes(), self.original)
        resumed = self.open_session()
        resumed.command("/resume")
        self.assertEqual(resumed.pending(), self.session.pending())
        with patch("builtins.input", side_effect=["s", "s"]):
            resumed.command("/apply")
            self.assertEqual(
                self.p.read_bytes(), self.original.replace(b"TODO:", b"PENDIENTE:")
            )
            resumed.command("/undo mi archivo.py")
        self.assertEqual(self.p.read_bytes(), self.original)

    def test_direct_mode_requires_diff_and_apply(self):
        self.demo()
        self.session.mode = "directo"
        self.confirm(REPLACE)
        self.assertIn("+# PENDIENTE", self.out.getvalue())
        self.assertEqual(self.p.read_bytes(), self.original)
        with self.assertRaises(ValueError):
            self.cmd(REPLACE)
        self.confirm("/discard")
        self.assertFalse(self.session.pending())
        self.assertEqual(self.p.read_bytes(), self.original)

    def test_manual_change_preserved(self):
        self.demo()
        self.confirm(REPLACE)
        self.p.write_text("edición manual")
        with self.assertRaises(ValueError):
            self.confirm("/apply")
        self.assertEqual(self.p.read_text(), "edición manual")

    def test_save_conflict_rolls_back(self):
        self.demo()
        self.session.log("user", "original")
        self.session.save()
        other = self.open_session()
        other.resume("")
        other.log("user", "concurrente")
        other.save()
        with self.assertRaisesRegex(ValueError, "Otra terminal"):
            self.confirm(REPLACE)
        self.assertFalse(self.session.pending())
        self.assertEqual(len(self.session.history), 1)
        self.assertEqual(self.p.read_bytes(), self.original)

    def test_protected_files_and_no_match(self):
        self.demo()
        (self.root / "test_ejemplo.py").write_bytes(self.original)
        with self.assertRaises(ValueError):
            self.confirm("/plugin run calidad traducir test_ejemplo.py")
        self.p.write_text("ok")
        self.confirm(REPLACE)
        self.assertFalse(self.session.pending())

    def test_incompatible_saved_entry_can_be_removed(self):
        self.demo()
        self.confirm("/plugin install " + str(EXAMPLE))
        with self.store.db:
            self.store.db.execute(
                "UPDATE plugins SET manifest='{}' WHERE name='calidad'"
            )
        self.cmd("/plugins")
        self.assertIn("incompatible", self.out.getvalue())
        self.assertIn("notas 1.0.0", self.out.getvalue())
        with self.assertRaises(ValueError):
            self.cmd(FIND)
        self.cmd("/plugin disable calidad")
        self.confirm("/plugin remove calidad")
        self.assertEqual(len(entries(self.store)), 1)

    def test_reply_schema_has_no_tools(self):
        answer = {
            "reply": "resultado",
            "read": "otra.py",
            "edits": [{"file": "otra.py"}],
        }
        response = {"choices": [{"message": {"content": json.dumps(answer)}}]}
        with patch("providers.request", return_value=response) as request:
            self.assertEqual(
                ask_model(Model(), [], review_only=True), {"reply": "resultado"}
            )
            schema = request.call_args.args[2]["response_format"]["json_schema"][
                "schema"
            ]
            self.assertEqual(list(schema["properties"]), ["reply"])
            with self.assertRaises(ValueError):
                ask_model(Model("OpenAI", "externo"), [], review_only=True)
            request.assert_called_once()

    def test_no_model_for_oversized_review(self):
        self.demo()
        self.p.write_text("z" * 8001)
        with patch("plugins.ask") as ask, self.assertRaisesRegex(ValueError, "8000"):
            self.confirm(REVIEW)
        ask.assert_not_called()

    def test_no_full_scan_to_stage(self):
        self.demo()
        with patch("continuum.snapshot") as scan:
            self.confirm(REPLACE)
        scan.assert_not_called()
        self.assertEqual(list(self.session.pending()), [self.p.name])
