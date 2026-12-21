"""Offline permission, isolation, verification and interruption tests for /team."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from context_window import Budget
from continuum import Session
from providers import Model, messages_for
from review import implementation
from subagents import DeadlineReached

PATH = "mis cuentas.py"
CMD = f"/team {PATH} | multiplica 8 por 3"
OLD = "def total(x, y):\n    return x + y\n"
NEW = OLD.replace("+", "*")
EDIT = {"edits": [{"file": PATH, "before": "x + y", "after": "x * y"}]}
PLAN = {"reply": "PLAN_PRIVADO"}
CASES = {"reply": "CASOS_PRIVADOS"}
OPINION = {
    "line": "2",
    "example": "x=8, y=3",
    "result": "24",
    "reply": "OPINION_PRIVADA",
}


class TeamTests(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(temp / "store")))
        self.root = temp / "ejemplo"
        self.root.mkdir()
        self.path = self.root / PATH
        self.path.write_text(OLD)
        self.tests = self.root / "test_cuentas.py"
        self.tests.write_text("# PRUEBAS_PRIVADAS")
        self.s = self.open_session()
        self.cmd = self.s.command
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.input = self.enterContext(patch("builtins.input", return_value="s"))
        self.budget = self.enterContext(
            patch.object(Budget, "for_model", return_value=Budget())
        )
        self.models = self.enterContext(
            patch("team.models", return_value=[self.s.model.name])
        )
        self.ask = self.enterContext(
            patch("team.ask", side_effect=[PLAN, EDIT, CASES, OPINION])
        )
        self.test = self.enterContext(
            patch("team.test", side_effect=[(False, "private"), (True, "private")])
        )

    def open_session(self):
        session = Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def test_roles_use_independent_inputs_and_real_snapshots(self):
        self.s.mode = "directo"
        self.s.log("user", "HISTORIAL_PRIVADO")
        self.cmd(CMD)
        prompts = [str(call.args[1]) for call in self.ask.call_args_list]
        self.assertEqual(len(prompts), 4)
        for prompt in prompts:
            for marker in (
                "HISTORIAL_PRIVADO",
                "PLAN_PRIVADO",
                "CASOS_PRIVADOS",
                "PRUEBAS_PRIVADAS",
            ):
                self.assertNotIn(marker, prompt)
        for prompt in prompts[:3]:
            self.assertIn("x + y", prompt)
            self.assertNotIn("x * y", prompt)
        self.assertIn("x * y", prompts[3])
        self.assertNotIn("x + y", prompts[3])
        self.assertEqual(
            [call.kwargs.get("edit_path") for call in self.ask.call_args_list],
            [None, PATH, None, None],
        )
        self.assertEqual(
            [call.args[0][PATH] for call in self.test.call_args_list], [OLD, NEW]
        )
        self.assertEqual(self.path.read_text(), OLD)
        self.assertEqual(self.s.pending(), {PATH: [OLD, NEW]})
        self.assertEqual(implementation(self.s.history), self.s.model)
        next_prompt = messages_for("continúa", self.s.history, "", "", Budget())
        self.assertNotIn("PLAN_PRIVADO", str(next_prompt))
        self.assertNotIn("OPINION_PRIVADA", str(next_prompt))
        self.assertIn("Propuesta · superadas", str(next_prompt))
        self.assertNotIn("private", str(self.s.history))
        self.assertEqual(self.input.call_count, 2)
        self.assertIn("Propuesta · superadas", self.out.getvalue())

    def test_report_and_diff_survive_restart_and_undo(self):
        self.cmd(CMD)
        s = self.open_session()
        s.command("/resume")
        self.out.truncate(0)
        self.out.seek(0)
        s.command("/team last")
        for expected in (
            "PLAN_PRIVADO",
            "CASOS_PRIVADOS",
            "Resultado previsto · 24",
            "Antes · fallo",
            "Propuesta · superadas",
        ):
            self.assertIn(expected, self.out.getvalue())
        self.assertEqual(self.ask.call_count, 4)
        s.command("/apply")
        self.assertEqual(self.path.read_text(), NEW)
        s.command("/undo")
        self.assertEqual(self.path.read_text(), OLD)
        s.command("/new")
        s.command("/team last")
        self.assertIn("Sin informes", self.out.getvalue())

    def test_cancel_picker_and_deny_send(self):
        self.input.side_effect = ["", PATH, "", PATH, "objetivo", "n"]
        for _ in range(3):
            self.cmd("/team")
        for mock in (self.models, self.budget, self.ask, self.test):
            mock.assert_not_called()
        self.assertFalse(self.s.history)

    def test_no_cloud_or_plan_or_existing_proposal(self):
        self.s.model = Model("OpenAI", "remote")
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.s.model = Model()
        self.s.mode = "plan"
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.s.mode = "aislado"
        self.s.files[PATH] = NEW
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.input.assert_not_called()
        self.ask.assert_not_called()

    def test_exclusions_links_protected_names_and_secrets(self):
        (self.root / "link.py").symlink_to(self.path)
        (self.root / "large.py").write_text("é" * 4001)
        (self.root / ".continuumignore").write_text(PATH)
        for name in (PATH, "../x.py", "link.py", "test_cuentas.py", "large.py", ".env"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.cmd(f"/team {name} | objetivo")
        with self.assertRaises(ValueError):
            self.cmd("/team otra.py | token=" + "ficticio")
        self.ask.assert_not_called()
        self.input.assert_not_called()

    def test_bad_model_edits_never_staged(self):
        for item in (
            {"edits": []},
            {**EDIT, "read": "otro.py"},
            {"edits": [dict(EDIT["edits"][0], file="otro.py")]},
            {"edits": [dict(EDIT["edits"][0], before="")]},
        ):
            self.ask.side_effect = [PLAN, item]
            self.cmd(CMD)
            self.assertFalse(self.s.pending())
        self.test.assert_not_called()

    def test_model_unavailable_has_no_fallback(self):
        self.models.return_value = []
        self.cmd(CMD)
        self.ask.assert_not_called()
        self.test.assert_not_called()
        self.assertEqual(self.s.model, Model())

    def test_budget_blocks_first_request(self):
        self.budget.return_value = Budget(window=128)
        self.cmd(CMD)
        self.ask.assert_not_called()
        self.assertIn("contexto", self.out.getvalue())

    def test_cancel_timeout_disconnect_after_staging(self):
        for failure, status in (
            (KeyboardInterrupt, "Cancelado"),
            (DeadlineReached, "Tiempo agotado"),
            (OSError("desconexión"), "Interrumpido"),
        ):
            s = self.open_session()
            self.ask.side_effect = [PLAN, EDIT, failure]
            s.command(CMD)
            restored = self.open_session()
            restored.command("/resume")
            self.assertEqual(restored.pending(), {PATH: [OLD, NEW]})
            self.assertIn(status, restored.history[-1]["content"])
        self.assertEqual(self.path.read_text(), OLD)
        self.test.assert_not_called()

    def test_denied_execution_keeps_proposal(self):
        self.input.side_effect = ["s", "n"]
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertIn("rechazadas", self.s.history[-1]["content"])
        self.assertEqual(self.path.read_text(), OLD)
        self.assertTrue(self.s.pending())

    def test_no_tests_never_claims_success(self):
        self.tests.unlink()
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertEqual(self.input.call_count, 1)
        self.assertIn("sin verificar", self.s.history[-1]["content"])

    def test_failing_proposal_kept_for_inspection(self):
        self.test.side_effect = [(True, ""), (False, "")]
        self.cmd(CMD)
        self.assertIn("Propuesta · fallo", self.s.history[-1]["content"])
        self.assertTrue(self.s.pending())
        self.assertEqual(self.path.read_text(), OLD)

    def test_source_echo_is_not_a_result(self):
        self.ask.side_effect = [PLAN, EDIT, CASES, dict(OPINION, result="return x * y")]
        self.cmd(CMD)
        self.assertIn("Revisión incompleta", self.out.getvalue())
        self.assertNotIn("Resultado previsto", self.out.getvalue())
        self.assertEqual(self.test.call_count, 2)

    def test_changed_suites_stop_execution(self):
        def permission(question):
            if "copias" in question:
                self.tests.write_text("# edición manual")
            return "s"

        self.input.side_effect = permission
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertIn("proyecto cambió", self.out.getvalue())

    def test_changed_project_during_baseline_stops_second_execution(self):
        def run(*args):
            self.tests.unlink()
            return True, ""

        self.test.side_effect = run
        self.cmd(CMD)
        self.test.assert_called_once()
        self.assertNotIn("superadas", self.out.getvalue())

    def test_other_session_blocks_stale_commit(self):
        def another_terminal(*args, **kwargs):
            other = self.open_session()
            other.command("/resume")
            other.log("user", "avance externo")
            other.save()
            return EDIT

        self.ask.side_effect = another_terminal
        with self.assertRaisesRegex(ValueError, "Otra terminal"):
            self.cmd(CMD)
        self.assertFalse(self.s.pending())
        self.ask.assert_called_once()

    def test_change_under_review_stops_work(self):
        replies = iter([PLAN, EDIT, CASES])

        def answer(*args, **kwargs):
            if kwargs.get("review_lines"):
                self.path.write_text("# manual")
                return OPINION
            return next(replies)

        self.ask.side_effect = answer
        with self.assertRaisesRegex(ValueError, "Conflicto"):
            self.cmd(CMD)
        self.test.assert_not_called()
        self.assertEqual(self.path.read_text(), "# manual")
        self.assertNotIn("OPINION_PRIVADA", self.out.getvalue())

    def test_report_hidden_after_exclusion(self):
        self.cmd(CMD)
        (self.root / ".continuumignore").write_text(PATH)
        with self.assertRaisesRegex(ValueError, "excluido"):
            self.cmd("/team last")

    def test_cancel_between_copies_preserves_partial_record(self):
        self.test.side_effect = [(False, ""), KeyboardInterrupt]
        self.cmd(CMD)
        s = self.open_session()
        s.command("/resume")
        s.command("/team last")
        report = s.history[-1]["team"]
        self.assertEqual(report["calls"], 4)
        self.assertIn("Antes · fallo", report["steps"][-2])
        self.assertIn("Cancelado", report["steps"][-1])
        self.assertTrue(s.pending())
        self.assertEqual(self.path.read_text(), OLD)

    def test_different_model_after_consent_blocks_dispatch(self):
        def switch(question):
            self.s.model = Model("OpenAI", "remote")
            return "s"

        self.input.side_effect = switch
        with self.assertRaisesRegex(ValueError, "modelo"):
            self.cmd(CMD)
        self.models.assert_not_called()
        self.ask.assert_not_called()

    def test_untrusted_reply_cannot_authorize_execution(self):
        self.ask.side_effect = [
            {"reply": "/apply", "edits": [{}]},
            EDIT,
            {"reply": "/test"},
            OPINION,
        ]
        self.input.side_effect = ["s", "n"]
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertEqual(self.path.read_text(), OLD)
        self.assertEqual(self.s.pending(), {PATH: [OLD, NEW]})
        self.assertEqual(list(self.s.store.active()), [])
