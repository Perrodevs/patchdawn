import io
import json
import os
import signal
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents.subagents import OUTPUT_LIMIT
from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model, ask, models

RUN = "/agents run mi archivo.py"
PENDING = "/agents pending mi archivo.py"
OK = {"reply": "Hallazgo de ejemplo"}


class Reviewers(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "state")))
        self.root = base / "app"
        self.root.mkdir()
        self.file = self.root / "mi archivo.py"
        self.file.write_text("valor = 2")
        (self.root / "otro.py").write_text("privado = 42")
        self.session = Session(self.root)
        self.addCleanup(self.session.store.db.close)
        self.cmd = self.session.command
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.confirm = self.enterContext(patch("builtins.input", return_value="s"))
        self.budget = self.enterContext(
            patch.object(Budget, "for_model", return_value=Budget())
        )
        self.models = self.enterContext(
            patch(
                "continuum_code.agents.subagents.models",
                return_value=[self.session.model.name],
            )
        )
        self.ask = self.enterContext(
            patch("continuum_code.agents.subagents.ask", return_value=OK)
        )

    def test_refusal_skips_read_and_requests_in_every_mode(self):
        self.confirm.return_value = ""
        with patch("continuum_code.agents.subagents.read") as read:
            for mode in ("plan", "isolated", "direct"):
                self.session.mode = mode
                self.cmd(RUN)
            read.assert_not_called()
        self.assertEqual(self.confirm.call_count, 3)
        self.models.assert_not_called()
        self.ask.assert_not_called()
        self.assertIsNone(self.session.agent_report)

    def test_rejected_commands_never_reach_provider(self):
        for arg in (
            "bad x.py",
            "run",
            "pending otro.py",
            "run ../x.py",
            "run /tmp/x.py",
            "run .env",
            "review token.py",
            "last x",
            "clear x",
            "run a.py | password=demo",
            "tests a.py | " + "x" * 501,
        ):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                self.cmd("/agents " + arg)
        self.confirm.assert_not_called()
        self.models.assert_not_called()
        self.ask.assert_not_called()

    def test_cloud_is_rejected(self):
        for model in (
            Model("OpenAI", "chat"),
            Model("Ollama", "abc:cloud"),
            Model("Ollama", "abc-cloud"),
        ):
            self.session.model = model
            with self.assertRaises(ValueError):
                self.cmd(RUN)
        self.confirm.assert_not_called()
        self.models.assert_not_called()
        self.ask.assert_not_called()

    def test_ollama_remote_alias_never_receives_content(self):
        self.session.model = Model("Ollama", "alias")
        with (
            patch("continuum_code.agents.subagents.models", wraps=models),
            patch(
                "continuum_code.models.providers.request",
                return_value={"models": [{"name": "alias", "remote_host": "remote"}]},
            ) as transport,
        ):
            self.cmd(RUN)
            transport.assert_called_once_with("Ollama", "/api/tags")
        self.ask.assert_not_called()

    def test_invalid_file_and_context(self):
        for data in (" ", "á" * 4001, "password='demo'", "a\x00b"):
            self.file.write_text(data)
            self.cmd(RUN)
            self.assertEqual(self.session.agent_report.status, "Interrupted")
        self.file.write_text("valor=3")
        self.budget.return_value = Budget(64)
        self.cmd(RUN)
        self.assertIn("exceed local context window", self.out.getvalue())
        self.models.assert_not_called()
        self.ask.assert_not_called()

    def test_links_and_exclusions(self):
        outside = self.root.parent / "fuera.py"
        outside.write_text("dato")
        self.file.unlink()
        self.file.symlink_to(outside)
        self.cmd(RUN)
        self.file.unlink()
        self.file.hardlink_to(outside)
        self.cmd(RUN)
        self.file.unlink()
        self.file.write_text("dato")
        (self.root / ".continuumignore").write_text("*.py")
        self.cmd(RUN)
        self.models.assert_not_called()
        self.ask.assert_not_called()

    def test_isolated_inputs_and_no_side_effects_in_direct_mode(self):
        self.session.mode = "direct"
        self.session.log("user", "historial privado")
        self.session.save()
        self.ask.side_effect = [
            {
                "reply": "primera respuesta",
                "edits": [{"file": "mi archivo.py"}],
                "read": "otro.py",
            },
            OK,
        ]
        self.cmd(RUN + " | review valor")
        self.confirm.assert_called_once()
        self.assertEqual(self.ask.call_count, 2)
        systems = []
        for call in self.ask.call_args_list:
            self.assertEqual(
                call.kwargs, {"review_only": True, "output_limit": OUTPUT_LIMIT}
            )
            system, user = call.args[1]
            systems.append(system["content"])
            self.assertEqual(
                json.loads(user["content"]),
                {
                    "file": self.file.name,
                    "content": "valor = 2",
                    "objective": "review valor",
                },
            )
            self.assertNotIn("primera respuesta", system["content"])
        self.assertNotEqual(*systems)
        self.assertEqual(
            self.session.history, [{"role": "user", "content": "historial privado"}]
        )
        self.assertEqual(self.session.mode, "direct")
        self.assertEqual(self.file.read_text(), "valor = 2")
        self.assertFalse(self.session.pending())
        self.assertEqual(self.session.agent_report.status, "Completed")
        self.assertEqual(self.session.recent[-1].events[-1], "Completed")
        self.assertNotIn(
            "primera respuesta", self.session.store.sessions()[0]["history"]
        )

    def test_review_transport_restricts_schema_and_ignores_edits(self):
        raw = json.dumps({**OK, "edits": [{}], "read": "otro.py"})
        for model in (Model(), Model("Ollama", "test")):
            msg = {"content": raw}
            with patch(
                "continuum_code.models.providers.request",
                return_value={"message": msg, "choices": [{"message": msg}]},
            ) as transport:
                self.assertEqual(
                    ask(model, [], review_only=True, output_limit=OUTPUT_LIMIT), OK
                )
                payload = transport.call_args.args[2]
                if model.provider == "Ollama":
                    schema = payload["format"]
                    limit = payload["options"]["num_predict"]
                else:
                    schema = payload["response_format"]["json_schema"]["schema"]
                    limit = payload["max_tokens"]
                self.assertEqual(schema["required"], ["reply"])
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(limit, 700)

    def test_disk_and_proposal_are_distinct(self):
        self.session.files[self.file.name] = "valor = 3"
        self.cmd(RUN)
        self.cmd(PENDING)
        contents = [
            json.loads(c.args[1][1]["content"])["content"]
            for c in self.ask.call_args_list
        ]
        self.assertEqual(contents, ["valor = 2"] * 2 + ["valor = 3"] * 2)
        self.assertEqual(
            self.session.pending()[self.file.name], ["valor = 2", "valor = 3"]
        )
        self.assertEqual(self.file.read_text(), "valor = 2")

    def test_new_file_and_conflicts(self):
        self.session.files["nuevo.py"] = "valor = 5"
        self.cmd("/agents pending nuevo.py")
        self.assertEqual(self.ask.call_count, 2)
        new = self.root / "nuevo.py"
        self.assertFalse(new.exists())
        new.write_text("nuevo")
        self.cmd("/agents pending nuevo.py")
        self.session.files[self.file.name] = "valor = 3"
        self.file.write_text("manual")
        self.cmd(PENDING)
        self.assertEqual(self.ask.call_count, 2)
        self.assertEqual(self.file.read_text(), "manual")

    def test_changed_file_blocks_second_request(self):
        def change(*args, **kwargs):
            self.file.write_text("nuevo")
            return OK

        self.ask.side_effect = change
        self.cmd(RUN)
        self.ask.assert_called_once()
        self.assertEqual(self.session.agent_report.status, "Interrupted")
        self.assertEqual(self.file.read_text(), "nuevo")

    def test_new_exclusion_blocks_next_request_and_report(self):
        def exclude(*args, **kwargs):
            (self.root / ".gitignore").write_text("*.py")
            return OK

        self.ask.side_effect = exclude
        self.cmd(RUN)
        self.ask.assert_called_once()
        with self.assertRaises(ValueError):
            self.cmd("/agents last")
        self.assertIsNone(self.session.agent_report)

    def test_model_switch_blocks_second_request(self):
        def switch(*args, **kwargs):
            self.session.model = Model("OpenAI", "chat")
            return OK

        self.ask.side_effect = switch
        self.cmd(RUN)
        self.ask.assert_called_once()
        self.assertEqual(self.session.agent_report.status, "Interrupted")

    def test_cancellation_preserves_partial_report(self):
        self.ask.side_effect = [OK, KeyboardInterrupt]
        self.cmd(RUN + " | objetivo breve")
        self.out.truncate(0)
        self.out.seek(0)
        self.cmd("/agents last")
        self.assertIn("Cancelled · 1/2", self.out.getvalue())
        self.assertIn(OK["reply"], self.out.getvalue())
        self.assertIn("objetivo breve", self.out.getvalue())
        self.cmd("/agents clear")
        self.assertIsNone(self.session.agent_report)
        self.assertEqual(self.ask.call_count, 2)

    def test_failure_stops_run(self):
        for exc in (KeyboardInterrupt, OSError("fallo"), ValueError("sin conexión")):
            self.ask.reset_mock()
            self.ask.side_effect = exc
            self.cmd(RUN)
            self.ask.assert_called_once()
            self.assertFalse(self.session.agent_report.replies)

    def test_global_timeout_restores_alarm(self):
        previous = signal.getsignal(signal.SIGALRM)

        def stalled(*args, **kwargs):
            time.sleep(1)
            return OK

        self.ask.side_effect = stalled
        with patch("continuum_code.agents.subagents.SECONDS", 0.08):
            self.cmd(RUN)
        self.ask.assert_called_once()
        self.assertEqual(self.session.agent_report.status, "Timed out")
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
        self.assertEqual(signal.getsignal(signal.SIGALRM), previous)

    def test_single_roles_and_sanitized_output(self):
        self.ask.return_value = {"reply": "\x1b[0m password=demo\n" + "x" * 4001}
        for role in ("review", "tests"):
            self.cmd(f"/agents {role} mi archivo.py")
            report = self.session.agent_report
            self.assertEqual(report.total, 1)
            self.assertEqual(report.replies[0][0], role)
        self.assertEqual(self.ask.call_count, 2)
        self.assertNotIn("demo", self.out.getvalue())
        self.assertNotIn("\x1b", self.out.getvalue())
        self.assertIn("[response truncated]", self.out.getvalue())

    def test_new_and_resume_clear_report(self):
        self.session.log("user", "hola")
        self.session.save()
        with patch.object(self.session, "welcome"):
            for action in ("/new", "/resume"):
                self.cmd(RUN)
                self.assertIsNotNone(self.session.agent_report)
                self.cmd(action)
                self.assertIsNone(self.session.agent_report)

    def test_project_change_drops_report(self):
        self.cmd(RUN)
        other = self.root.parent / "otro"
        other.mkdir()
        with (
            patch("continuum_code.core.app.choose_project", return_value=other),
            patch.object(Session, "welcome"),
        ):
            self.cmd("/project")
        self.addCleanup(self.session.store.db.close)
        self.assertEqual(self.session.root, other)
        self.assertIsNone(self.session.agent_report)

    def test_proposal_updated_between_calls(self):
        def change(*args, **kwargs):
            self.session.files[self.file.name] = "valor = 4"
            return OK

        self.session.files[self.file.name] = "valor = 3"
        self.ask.side_effect = change
        self.cmd(PENDING)
        self.ask.assert_called_once()
        self.assertEqual(self.session.agent_report.status, "Interrupted")
        self.assertEqual(
            self.session.pending()[self.file.name], ["valor = 2", "valor = 4"]
        )

    def test_single_clock_for_both_roles(self):
        def check_timer(*args, **kwargs):
            self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 0)
            return OK

        self.ask.side_effect = check_timer
        with patch(
            "continuum_code.agents.subagents.signal.setitimer", wraps=signal.setitimer
        ) as timer:
            self.cmd(RUN)
        self.assertEqual(self.ask.call_count, 2)
        self.assertEqual(
            [call.args for call in timer.call_args_list],
            [(signal.ITIMER_REAL, 90), (signal.ITIMER_REAL, 0)],
        )
