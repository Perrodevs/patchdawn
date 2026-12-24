"""Offline permission, isolation, verification and interruption tests for /team."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents.review import implementation
from continuum_code.agents.subagents import DeadlineReached
from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model, messages_for

PATH = "mis cuentas.py"
CMD = f"/team {PATH} | multiplica 8 por 3"
OLD = "def total(x, y):\n    return x + y\n"
NEW = OLD.replace("+", "*")
EDIT = {"edits": [{"file": PATH, "before": "x + y", "after": "x * y"}]}
PLAN = {"reply": "PLAN_PRIVADO"}
CASES = {"reply": "CASOS_PRIVADOS", "cases": [{"args": "[8, 3]", "expected": "24"}]}
OPINION = {
    "line": "2",
    "example": "[8, 3]",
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
            patch("continuum_code.agents.team.models", return_value=[self.s.model.name])
        )
        self.ask = self.enterContext(
            patch(
                "continuum_code.agents.team.ask",
                side_effect=[PLAN, EDIT, CASES, OPINION],
            )
        )
        self.test = self.enterContext(
            patch(
                "continuum_code.agents.team.test",
                side_effect=[(False, "private"), (True, "private")],
            )
        )

    def open_session(self):
        session = Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def test_roles_use_independent_inputs_and_real_snapshots(self):
        self.s.mode = "direct"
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
        for prompt in prompts[:2]:
            self.assertIn("x + y", prompt)
            self.assertNotIn("x * y", prompt)
        self.assertNotIn("x + y", prompts[2])
        self.assertNotIn("x * y", prompts[2])
        self.assertIn("multiplica 8 por 3", prompts[2])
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
        self.assertIn("Proposal · passed", str(next_prompt))
        self.assertNotIn("private", str(self.s.history))
        self.assertEqual(self.input.call_count, 2)
        self.assertIn("Proposal · passed", self.out.getvalue())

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
            "Predicted result · 24",
            "Before · failed",
            "Proposal · passed",
        ):
            self.assertIn(expected, self.out.getvalue())
        self.assertEqual(self.ask.call_count, 4)
        s.command("/apply")
        self.assertEqual(self.path.read_text(), NEW)
        s.command("/undo")
        self.assertEqual(self.path.read_text(), OLD)
        s.command("/new")
        s.command("/team last")
        self.assertIn("No team reports", self.out.getvalue())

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
        self.s.mode = "isolated"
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
        self.assertIn("context", self.out.getvalue())

    def test_cancel_timeout_disconnect_after_staging(self):
        for failure, status in (
            (KeyboardInterrupt, "Cancelled"),
            (DeadlineReached, "Timed out"),
            (OSError("desconexión"), "Interrupted"),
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

    def test_only_matching_project_cases_can_demonstrate_a_fix(self):
        from continuum_code.execution.runner import test

        self.tests.write_text(
            f"import runpy, unittest\ntotal = runpy.run_path({self.path.name!r})['total']\n"
            "class Bill(unittest.TestCase):\n"
            "    def test_amount(self):\n        self.assertEqual(total(8, 3), 24)\n"
        )
        self.test.side_effect = test
        self.cmd(CMD)
        report = self.s.history[-1]["team"]
        self.assertIn(
            "Fix verified · test_cuentas.Bill.test_amount", report["steps"][-1]
        )
        self.assertEqual(self.test.call_count, 2)
        self.assertEqual(self.path.read_text(), OLD)

    def test_denied_execution_keeps_proposal(self):
        self.input.side_effect = ["s", "n"]
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertIn("declined", self.s.history[-1]["content"])
        self.assertEqual(self.path.read_text(), OLD)
        self.assertTrue(self.s.pending())

    def test_no_tests_never_claims_success(self):
        self.tests.unlink()
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertEqual(self.input.call_count, 1)
        self.assertIn("unverified", self.s.history[-1]["content"])

    def test_failing_proposal_kept_for_inspection(self):
        self.test.side_effect = [(True, ""), (False, "")]
        self.cmd(CMD)
        self.assertIn("Proposal · failed", self.s.history[-1]["content"])
        self.assertTrue(self.s.pending())
        self.assertEqual(self.path.read_text(), OLD)

    def test_source_echo_is_not_a_result(self):
        self.ask.side_effect = [PLAN, EDIT, CASES, dict(OPINION, result="return x * y")]
        self.cmd(CMD)
        self.assertIn("Incomplete review", self.out.getvalue())
        self.assertNotIn("Predicted result", self.out.getvalue())
        self.assertEqual(self.test.call_count, 2)

    def test_changed_suites_stop_execution(self):
        def permission(question):
            if "copies" in question:
                self.tests.write_text("# edición manual")
            return "s"

        self.input.side_effect = permission
        self.cmd(CMD)
        self.test.assert_not_called()
        self.assertIn("Project changed", self.out.getvalue())

    def test_changed_project_during_baseline_stops_second_execution(self):
        def run(*args, **kwargs):
            self.tests.unlink()
            return True, ""

        self.test.side_effect = run
        self.cmd(CMD)
        self.test.assert_called_once()
        self.assertNotIn("passed", self.out.getvalue())

    def test_other_session_blocks_stale_commit(self):
        def another_terminal(*args, **kwargs):
            other = self.open_session()
            other.command("/resume")
            other.log("user", "avance external")
            other.save()
            return EDIT

        self.ask.side_effect = another_terminal
        with self.assertRaisesRegex(ValueError, "Another terminal"):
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
        with self.assertRaisesRegex(ValueError, "[Cc]onflict"):
            self.cmd(CMD)
        self.test.assert_not_called()
        self.assertEqual(self.path.read_text(), "# manual")
        self.assertNotIn("OPINION_PRIVADA", self.out.getvalue())

    def test_report_hidden_after_exclusion(self):
        self.cmd(CMD)
        (self.root / ".continuumignore").write_text(PATH)
        with self.assertRaisesRegex(ValueError, "excluded"):
            self.cmd("/team last")

    def test_cancel_between_copies_preserves_partial_record(self):
        self.test.side_effect = [(False, ""), KeyboardInterrupt]
        self.cmd(CMD)
        s = self.open_session()
        s.command("/resume")
        s.command("/team last")
        report = s.history[-1]["team"]
        self.assertEqual(report["calls"], 4)
        self.assertIn("Before · failed", report["steps"][-2])
        self.assertIn("Cancelled", report["steps"][-1])
        self.assertTrue(s.pending())
        self.assertEqual(self.path.read_text(), OLD)

    def test_different_model_after_consent_blocks_dispatch(self):
        def switch(question):
            self.s.model = Model("OpenAI", "remote")
            return "s"

        self.input.side_effect = switch
        with self.assertRaisesRegex(ValueError, "model"):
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

    def test_warn_on_apply_after_failed_check_and_resume(self):
        self.test.side_effect = [(False, ""), (False, "")]
        self.cmd(CMD)
        restored = self.open_session()
        restored.command("/resume")
        self.input.return_value = "n"
        restored.command("/apply")
        self.assertIn("Tests failed", self.input.call_args.args[0])
        self.assertEqual(self.path.read_text(), OLD)
        self.input.side_effect = ["s", "n"]
        with patch("continuum_code.core.app.test", return_value=(True, "")):
            restored.command("/test")
        restored.command("/apply")
        self.assertEqual(self.input.call_args.args[0], "Apply to original? [y/N] ")

    def test_warn_if_untested_and_ignore_checks_on_older_batches(self):
        self.input.side_effect = ["s", "n", "n"]
        self.s.history.append(
            {"role": "assistant", "content": "anterior", "pending_test": True}
        )
        self.cmd(CMD)
        self.cmd("/apply")
        self.assertIn("Unverified", self.input.call_args.args[0])
        self.assertEqual(self.path.read_text(), OLD)

    def test_round_final_amount_exposes_passing_but_incorrect_change(self):
        # A whole-number discount masks an error in the order of rounding.
        from continuum_code.execution.runner import test

        original = "def total(precios):\n    return sum(precios)\n"
        edit = {
            "edits": [
                {
                    "file": "cuenta.py",
                    "before": "sum(precios)",
                    "after": "sum(precios) - sum(precios) // 10",
                }
            ]
        }
        (self.root / "cuenta.py").write_text(original)
        self.tests.write_text(
            "import unittest\nfrom cuenta import total\n"
            "class Compra(unittest.TestCase):\n"
            "    def test_importe(self):\n"
            "        self.assertEqual(total([600,400]),900)\n"
        )
        self.assertTrue(
            test(
                {
                    "cuenta.py": original.replace(
                        "sum(precios)", edit["edits"][0]["after"]
                    ),
                    self.tests.name: self.tests.read_text(),
                },
                self.root,
            )[0]
        )
        with self.tests.open("a") as stream:
            stream.write("        self.assertEqual(total([1001]),900)\n")
        self.ask.side_effect = [PLAN, edit, CASES, dict(OPINION, result="900")]
        self.test.side_effect = test
        self.cmd("/team cuenta.py | Redondea hacia abajo el importe tras el descuento.")
        self.assertIn("901 != 900", self.out.getvalue())
        self.assertIs(self.s.history[-1]["team"]["verified"], False)
        self.assertEqual((self.root / "cuenta.py").read_text(), original)

    def pair(self):
        self.other = self.root / "envio.py"
        self.other.write_text("def envio(x):\n    return x - 5\n")
        self.other_edit = {
            "edits": [{"file": "envio.py", "before": "x - 5", "after": "x + 5"}]
        }
        self.replies = [
            PLAN,
            PLAN,
            EDIT,
            self.other_edit,
            CASES,
            OPINION,
            CASES,
            dict(OPINION, example="[24]", result="29"),
        ]
        self.ask.side_effect = self.replies
        return f"/team pair {PATH} | multiplica 8 por 3 | envio.py | agrega cinco"

    def test_continue_pair_keeps_first_draft_private(self):
        cmd = self.pair()
        self.ask.side_effect = [PLAN, PLAN, EDIT, OSError("offline")]
        self.cmd(cmd)
        self.assertFalse(self.s.pending())
        self.ask.reset_mock()
        self.ask.side_effect = self.replies[3:]
        fresh = self.open_session()
        fresh.command("/continue 1")
        self.assertEqual(self.ask.call_count, 5)
        self.assertEqual(self.ask.call_args_list[0].kwargs["edit_path"], "envio.py")
        self.assertEqual(set(fresh.pending()), {PATH, "envio.py"})
        self.assertEqual(self.path.read_text(), OLD)
        self.assertTrue(fresh.history[-1]["team"]["verified"])

    def test_resume_team_after_summary_preserves_sources_and_roles(self):
        self.s.log("assistant", "old message " * 400, kind="reply")
        self.ask.side_effect = [PLAN, EDIT, CASES, KeyboardInterrupt]
        self.cmd(CMD)
        self.cmd("/compact")
        original = list(self.s.history)
        self.assertTrue(original[-1].get("checkpoint"))
        self.ask.reset_mock()
        self.ask.side_effect = [OPINION]
        fresh = self.open_session()
        fresh.command("/continue 1")
        self.ask.assert_called_once()
        self.assertEqual(original, fresh.history[: len(original)])
        self.assertTrue(fresh.history[-1]["team"]["verified"])
        self.assertEqual(fresh.pending()[PATH], [OLD, NEW])
        self.assertNotIn(
            "PLAN_PRIVADO", str(messages_for("next", fresh.history, "", ""))
        )
        self.assertEqual(self.path.read_text(), OLD)

    def test_continue_team_does_not_repeat_baseline(self):
        self.test.side_effect = [
            (False, "baseline"),
            KeyboardInterrupt,
            (True, "fixed"),
        ]
        self.cmd(CMD)
        self.open_session().command("/continue")
        self.assertEqual(self.ask.call_count, 4)
        self.assertEqual(
            [call.args[0][PATH] for call in self.test.call_args_list], [OLD, NEW, NEW]
        )

    def test_resume_team_denial_and_changed_project(self):
        self.ask.side_effect = [PLAN, EDIT, CASES, KeyboardInterrupt]
        self.cmd(CMD)
        self.ask.reset_mock()
        self.input.return_value = "n"
        self.open_session().command("/continue")
        self.input.return_value = "y"
        self.tests.write_text("# changed")
        with self.assertRaisesRegex(ValueError, "Project or model changed"):
            self.open_session().command("/continue")
        self.ask.assert_not_called()
        self.test.assert_not_called()
        self.assertEqual(self.path.read_text(), OLD)

    def test_pair_separate_prompts_and_single_verification(self):
        self.s.mode = "direct"
        self.cmd(self.pair())
        self.assertEqual(self.input.call_count, 2)
        self.assertEqual(self.ask.call_count, 8)
        self.assertEqual(self.test.call_count, 2)
        for i, call in enumerate(self.ask.call_args_list):
            data = str(call.args[1])
            if i in (0, 2, 4, 5):
                for marker in ("envio.py", "agrega cinco", "x - 5", "x + 5"):
                    self.assertNotIn(marker, data)
            else:
                for marker in (PATH, "multiplica 8 por 3", "x + y", "x * y"):
                    self.assertNotIn(marker, data)
            self.assertNotIn("PLAN_PRIVADO", data)
            self.assertNotIn("PRUEBAS_PRIVADAS", data)
        before, after = [call.args[0] for call in self.test.call_args_list]
        self.assertEqual(before[PATH], OLD)
        self.assertEqual(before["envio.py"], self.other.read_text())
        self.assertEqual(after[PATH], NEW)
        self.assertIn("x + 5", after["envio.py"])
        self.assertEqual(self.path.read_text(), OLD)
        self.assertEqual(self.s.pending().keys(), {PATH, "envio.py"})
        self.assertEqual(self.s.history[-1]["team"]["paths"], [PATH, "envio.py"])

    def test_pair_cancel_picker_and_refuse_send(self):
        self.pair()
        self.input.side_effect = [
            PATH,
            "cambia",
            "",
            PATH,
            "cambia",
            "envio.py",
            "agrega",
            "n",
        ]
        self.cmd("/team pair")
        self.cmd("/team pair")
        self.assertIn("envio.py · agrega", self.out.getvalue())
        for mock in (self.ask, self.budget, self.test, self.models):
            mock.assert_not_called()
        self.assertFalse(self.s.history)

    def test_pair_invalid_second_file_blocks_both(self):
        cmd = self.pair()
        (self.root / "enlace.py").symlink_to(self.path)
        (self.root / ".continuumignore").write_text("envio.py")
        for second in (
            PATH,
            PATH.upper(),
            "envio.py",
            "../otra.py",
            "enlace.py",
            "test_cuentas.py",
            "no.py",
        ):
            with self.subTest(second=second), self.assertRaises(ValueError):
                self.cmd(cmd.replace("envio.py", second))
        self.input.assert_not_called()
        self.ask.assert_not_called()

    def test_pair_incomplete_edits_never_stage_a_half(self):
        cmd = self.pair()
        for failed in (
            EDIT,
            {"edits": []},
            KeyboardInterrupt,
            DeadlineReached,
            OSError("offline"),
        ):
            self.ask.side_effect = [PLAN, PLAN, EDIT, failed]
            self.cmd(cmd)
            restored = self.open_session()
            restored.command("/resume")
            self.assertFalse(restored.pending() or self.s.pending())
            self.assertEqual(self.path.read_text(), OLD)
            self.assertNotIn("implementation", restored.history[-1])
        self.test.assert_not_called()

    def test_pair_lost_review_restores_complete_diff_unverified(self):
        cmd = self.pair()
        self.ask.side_effect = [*self.replies[:-1], KeyboardInterrupt]
        self.cmd(cmd)
        restored = self.open_session()
        restored.command("/resume")
        self.assertEqual(restored.pending().keys(), {PATH, "envio.py"})
        self.assertEqual(restored.history, self.s.history)
        self.input.return_value = "n"
        restored.command("/apply")
        self.assertIn("Unverified", self.input.call_args.args[0])
        self.test.assert_not_called()
        (self.root / ".continuumignore").write_text("envio.py")
        with self.assertRaisesRegex(ValueError, "excluded"):
            restored.command("/team last")

    def test_pair_conflict_on_second_path_prevents_first_write(self):
        self.cmd(self.pair())
        self.other.write_text("# otro editor")
        with self.assertRaisesRegex(ValueError, "[Cc]onflict"):
            self.cmd("/apply")
        self.assertEqual(self.path.read_text(), OLD)
        self.assertEqual(self.other.read_text(), "# otro editor")
        self.assertFalse(self.s.store.active())

    def test_pair_partial_apply_warns_then_remaining_restores_tested_tree(self):
        self.cmd(self.pair())
        self.cmd("/apply " + PATH)
        self.assertIn("Partial", self.input.call_args.args[0])
        restored = self.open_session()
        restored.command("/resume")
        self.assertEqual(restored.pending().keys(), {"envio.py"})
        restored.command("/apply")
        self.assertEqual(self.input.call_args.args[0], "Apply to original? [y/N] ")
        self.assertEqual(self.path.read_text(), NEW)
        self.assertIn("x + 5", self.other.read_text())
        restored.command("/undo envio.py")
        restored.command("/undo " + PATH)
        self.assertEqual(self.path.read_text(), OLD)
        self.assertIn("x - 5", self.other.read_text())

    def test_pair_discard_invalidates_result_and_retest_refreshes_project(self):
        self.cmd(self.pair())
        self.cmd("/discard envio.py")
        self.input.return_value = "n"
        self.cmd("/apply")
        self.assertIn("Run /test again", self.input.call_args.args[0])
        self.tests.write_text("# segunda versión")
        self.input.side_effect = ["s", "n"]
        with patch("continuum_code.core.app.test", return_value=(True, "")) as runner:
            self.cmd("/test")
        self.assertEqual(runner.call_args.args[0][self.tests.name], "# segunda versión")
        self.assertEqual(runner.call_args.args[0]["envio.py"], self.other.read_text())
        self.cmd("/apply")
        self.assertEqual(self.input.call_args.args[0], "Apply to original? [y/N] ")

    def test_stale_test_after_resume_and_change_during_confirmation(self):
        self.cmd(CMD)

        def change(question):
            self.tests.write_text("# edición nueva")
            return "s"

        self.input.side_effect = change
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cmd("/apply")
        self.assertEqual(self.path.read_text(), OLD)
        self.input.side_effect = None
        self.input.return_value = "n"
        restored = self.open_session()
        restored.command("/resume")
        restored.command("/apply")
        self.assertIn("Run /test again", self.input.call_args.args[0])

    def test_previous_report_without_fingerprint_remains_readable(self):
        self.cmd(CMD)
        report = self.s.history[-1]["team"]
        report["path"] = report.pop("paths")[0]
        report.pop("snapshot")
        self.s.save()
        restored = self.open_session()
        restored.command("/resume")
        restored.command("/team last")
        self.assertIn("4/4 queries", self.out.getvalue())
        self.input.return_value = "n"
        restored.command("/apply")
        self.assertIn("Unverified", self.input.call_args.args[0])

    def test_pair_shared_deadline_not_reset_for_second_file(self):
        cmd = self.pair()
        with patch(
            "continuum_code.agents.team.time.monotonic", side_effect=[0, 40, 40, 91]
        ):
            self.cmd(cmd)
        self.assertEqual(self.ask.call_count, 2)
        self.assertIn("Timed out", self.out.getvalue())
        self.assertFalse(self.s.pending())
        self.test.assert_not_called()

    def test_pair_second_path_changed_on_consent_blocks_all_queries(self):
        cmd = self.pair()

        def change(question):
            self.other.unlink()
            self.other.symlink_to(self.path)
            return "s"

        self.input.side_effect = change
        with self.assertRaisesRegex(ValueError, "link"):
            self.cmd(cmd)
        self.budget.assert_not_called()
        self.models.assert_not_called()
        self.ask.assert_not_called()
        self.assertFalse(self.s.history)

    def test_recheck_cannot_silently_replace_manual_change(self):
        self.cmd(self.pair())
        self.other.write_text("# avance manual")
        with (
            patch("continuum_code.core.app.test") as run,
            self.assertRaisesRegex(ValueError, "[Cc]onflict"),
        ):
            self.cmd("/test")
        run.assert_not_called()
        self.assertEqual(self.other.read_text(), "# avance manual")
        self.assertEqual(self.s.pending().keys(), {PATH, "envio.py"})

    def test_legacy_check_does_not_cover_nested_tests(self):
        self.cmd(CMD)
        report = self.s.history[-1]["team"]
        report["snapshot"] = report["snapshot"].split(":")[-1]
        self.input.return_value = "n"
        self.cmd("/apply")
        self.assertIn("Unverified", self.input.call_args.args[0])

    def test_cases_are_preview_only_and_persist_without_replay(self):
        self.cmd(CMD)
        self.assertTrue(self.ask.call_args_list[2].kwargs["design_cases"])
        self.assertIn("Input · [8, 3] → Expected · 24", self.out.getvalue())
        self.assertNotIn("CASOS_PRIVADOS", str(self.test.call_args_list))
        restored = self.open_session()
        restored.command("/resume")
        self.out.seek(0)
        self.out.truncate()
        restored.command("/team last")
        self.assertIn("Input · [8, 3] → Expected · 24", self.out.getvalue())
        self.assertEqual(self.ask.call_count, 4)
        self.assertEqual(self.test.call_count, 2)

    def test_bad_examples_omitted_without_blocking_review(self):
        invalid = dict(CASES, cases=[{"args": "[2]", "expected": "not json"}])
        self.ask.side_effect = [PLAN, EDIT, invalid, OPINION]
        self.input.side_effect = ["s", "n"]
        self.cmd(CMD)
        self.assertNotIn("not json", str(self.s.history))
        self.assertIn("Cases omitted", self.out.getvalue())
        self.assertIn("OPINION_PRIVADA", self.out.getvalue())
        self.test.assert_not_called()

    def test_wrong_argument_count_never_reaches_report(self):
        bad = {
            "reply": "EJEMPLO_INVALIDO",
            "cases": [{"args": "[8]", "expected": "24"}],
        }
        self.ask.side_effect = [PLAN, EDIT, bad, dict(OPINION, example="[8]")]
        self.cmd(CMD)
        report = str(self.s.history)
        self.assertIn("Cases omitted", report)
        self.assertIn("Incomplete review", report)
        self.assertNotIn("EJEMPLO_INVALIDO", report)
        self.assertNotIn("OPINION_PRIVADA", report)
        self.assertEqual(self.test.call_count, 2)
        self.assertEqual(self.path.read_text(), OLD)

    def test_argument_check_only_on_unambiguous_plain_functions(self):
        from continuum_code.agents.team import changed_arity

        extra = "def other(): return 0\n"
        self.assertEqual(changed_arity(PATH, OLD + extra, NEW + extra), 2)
        self.assertIsNone(
            changed_arity(PATH, OLD + extra, NEW + extra.replace("0", "1"))
        )
        self.assertIsNone(changed_arity("precio.js", OLD, NEW))
        self.assertIsNone(changed_arity(PATH, OLD, "syntax error"))
        for args in ("x,y=3", "x,*args", "x,**kwargs", "x,*,y"):
            self.assertIsNone(changed_arity(PATH, OLD, NEW.replace("x, y", args)))
        self.assertIsNone(
            changed_arity(PATH, "@decorator\n" + OLD, "@decorator\n" + NEW)
        )

    def test_reject_ambiguous_or_sensitive_cases(self):
        from continuum_code.agents.team import suggested_cases

        first = CASES["cases"][0]
        for items in (
            [first, dict(first, args="[8,3]")],
            [first, dict(first, args="[8]")],
            [dict(first, expected="1e999")],
            [dict(first, args="42")],
            [dict(first, args='["token=ficticio"]')],
            [dict(first, args='["\\ud800"]')],
            [dict(first, expected="2 * 4")],
            [dict(first, read="a.py")],
            [first] * 4,
            None,
        ):
            with self.subTest(items=items), self.assertRaises(ValueError):
                suggested_cases(dict(CASES, cases=items))

    def test_local_design_transport_ignores_edits(self):
        import json

        from continuum_code.models.providers import ask

        payload = json.dumps({**CASES, "edits": EDIT["edits"]})
        with patch(
            "continuum_code.models.providers.request",
            return_value={"choices": [{"message": {"content": payload}}]},
        ) as request:
            with self.assertRaises(ValueError):
                ask(
                    Model("OpenAI", "external"), [], review_only=True, design_cases=True
                )
            request.assert_not_called()
            self.assertEqual(
                ask(Model(), [], review_only=True, design_cases=True), CASES
            )
            schema = request.call_args.args[2]["response_format"]["json_schema"][
                "schema"
            ]
            self.assertEqual(set(schema["properties"]), {"cases", "reply"})
            self.assertEqual(schema["properties"]["cases"]["maxItems"], 3)
