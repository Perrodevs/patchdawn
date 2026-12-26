import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.integrations.procedures import find, names, save
from continuum_code.models.providers import Model, propose

EDIT = {
    "reply": "proposal",
    "edits": [{"file": "main.py", "before": "x=1", "after": "x=2"}],
}


class Skills(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name).resolve()
        env = patch.dict(os.environ, CONTINUUM_HOME=str(self.base / ".settings"))
        env.start()
        self.addCleanup(env.stop)
        self.s = self.project("a")
        self.db = self.s.store.db
        self.path = self.s.root / "main.py"

    def project(self, name):
        folder = self.base / name
        folder.mkdir()
        (folder / "main.py").write_text("x=1")
        session = Session(folder)
        self.addCleanup(session.store.db.close)
        return session

    def test_personal_across_projects(self):
        with patch("builtins.input", side_effect=["Explica el resultado", "", "y"]):
            self.s.command("/skill add summary")
        with patch("continuum_code.core.app.propose", return_value=EDIT) as ask:
            for s in (self.s, self.project("b")):
                s.mode = "direct"
                s.command("/skill summary main.py")
                self.assertEqual(s.mode, "direct")
                self.assertIn("Explica el resultado", ask.call_args.args[3])
                self.assertIn("main.py", ask.call_args.args[3])
                self.assertEqual((s.root / "main.py").read_text(), "x=1")
                self.assertFalse(s.pending())
        self.assertEqual(ask.call_count, 2)

    def test_edit_in_plan(self):
        self.s.command("/plan")
        with patch("continuum_code.core.app.propose", return_value=EDIT):
            self.s.command("/skill fix x debe valer 2")
        self.assertEqual(self.path.read_text(), "x=1")
        self.assertFalse(self.s.pending())
        self.assertEqual(self.s.mode, "plan")

    def test_editable_isolated_pending_review(self):
        save(self.db, "arreglar", "Corrige la constante", True)
        with (
            patch("continuum_code.core.app.propose", return_value=EDIT) as ask,
            patch("builtins.input", return_value="n") as confirm,
        ):
            self.s.command("/skill arreglar")
            self.s.command("/skill review")
            self.assertEqual(ask.call_args.args[1]["main.py"], "x=2")
            self.assertEqual(confirm.call_count, 1)
            self.assertEqual(self.s.pending(), {"main.py": ["x=1", "x=2"]})
            self.assertEqual(self.path.read_text(), "x=1")
            with self.assertRaises(ValueError):
                self.s.command("/skill arreglar")

    def test_editable_direct(self):
        self.s.mode = "direct"
        with (
            patch("continuum_code.core.app.propose", return_value=EDIT),
            patch("builtins.input", return_value="s") as consent,
        ):
            self.s.command("/skill fix usa x=2")
            consent.assert_called_once()
        self.assertEqual(self.path.read_text(), "x=2")
        self.assertEqual(len(self.s.store.active()), 1)

    def test_delete_requires_approval(self):
        save(self.db, "personal", "Instrucción", False)
        with patch("builtins.input", side_effect=["", "s"]):
            self.s.command("/skill remove personal")
            self.assertIn("personal", names(self.db))
            self.s.command("/skill remove personal")
            self.assertNotIn("personal", names(self.db))
        with self.assertRaises(ValueError):
            self.s.command("/skill remove review")

    def test_validation(self):
        for name, prompt in [
            ("remove", "x"),
            ("review", "x"),
            ("../x", "x"),
            ("a", "/apply"),
            ("a", "s" * 1201),
            ("a", "password = prueba"),
            ("a", "x\n/exit"),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                save(self.db, name, prompt, False)
        save(self.db, "ejemplo", "primera", False)
        with self.assertRaises(ValueError):
            save(self.db, "ejemplo", "segunda", True)
        self.assertEqual(find(self.db, "ejemplo").prompt, "primera")

    def test_info_never_sends(self):
        with (
            patch("continuum_code.core.app.propose") as ask,
            redirect_stdout(io.StringIO()) as out,
        ):
            self.s.command("/skills")
            self.s.command("/skill show review")
            with self.assertRaises(ValueError):
                self.s.command("/skill ausente")
        ask.assert_not_called()
        self.assertIn("read-only", out.getvalue())

    def test_no_cloud_on_denial(self):
        self.s.model = Model("OpenAI", "model")
        with (
            patch("continuum_code.models.providers.approve_cloud", return_value=False),
            patch("continuum_code.models.providers.request") as call,
        ):
            self.s.command("/skill explain")
        call.assert_not_called()
        self.assertEqual(self.s.model, Model())

    def test_single_read(self):
        def answer(name):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"read": name, "reply": "ok", "edits": []}
                            )
                        }
                    }
                ]
            }

        with patch(
            "continuum_code.models.providers.request",
            side_effect=[answer("main.py"), answer("")],
        ) as call:
            result = propose(Model(), {"main.py": "x=1"}, [], "lee main.py")
        self.assertEqual(result["reply"], "ok")
        data = call.call_args.args[2]
        self.assertEqual(
            data["response_format"]["json_schema"]["schema"]["properties"]["read"][
                "enum"
            ],
            [""],
        )
        self.assertIn("x=1", data["messages"][-1]["content"])

    def test_old_personal_skill_sharing_a_new_builtin_name(self):
        with self.db:
            self.db.execute("INSERT INTO skills VALUES ('review','Read carefully',0)")
        self.assertIn("personal:review", names(self.db))
        self.assertEqual(find(self.db, "personal:review").prompt, "Read carefully")
        self.assertNotEqual(find(self.db, "review").prompt, "Read carefully")
        with patch("builtins.input", return_value="yes"):
            self.s.command("/skill remove personal:review")
        self.assertNotIn("personal:review", names(self.db))
        self.assertIn("review", names(self.db))
