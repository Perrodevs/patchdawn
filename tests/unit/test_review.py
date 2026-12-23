import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents.review import implementation, review_messages
from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.models.providers import CLOUD, Model

AUTHOR = Model("LM Studio", "autor")
OLD = "# fuera del fragmento\n# interno\n# uno\n# dos\nreturn a + b\n"
NEW = OLD.replace("+", "*")
CMD = "/review mi tienda.py | Multiplica los valores"
LOCAL = ["1", "1", "s"]
REMOTE = ["e", "1", "otro", "s"]


def response(**changes):
    data = {
        "line": "5",
        "example": "8 por 3",
        "result": "24",
        "reply": "Cumple",
        **changes,
    }
    text = json.dumps(data)
    return {
        "choices": [{"message": {"content": text}}],
        "message": {"content": text},
        "content": [{"type": "text", "text": text}],
    }


class Review(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env = {k: "ficticio-para-tests" for _, k in CLOUD.values()}
        self.enterContext(
            patch.dict(
                os.environ,
                CONTINUUM_HOME=str(base / "estado"),
                CONTINUUM_API_URL="https://example.invalid/chat",
                **env,
            )
        )
        self.root = base / "tienda"
        self.root.mkdir()
        self.file = self.root / "mi tienda.py"
        self.file.write_text(OLD)
        self.s = self.session()
        self.s.model = AUTHOR
        self.s.log("user", "historial privado")
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.budget = self.enterContext(
            patch.object(Budget, "for_model", return_value=Budget())
        )
        self.send = self.enterContext(
            patch("continuum_code.models.providers.request", return_value=response())
        )
        self.catalog = self.enterContext(
            patch("continuum_code.core.app.models", return_value=["autor", "otro"])
        )
        self.available = self.enterContext(
            patch("continuum_code.agents.review.models", return_value=["otro"])
        )
        edit = {"file": self.file.name, "before": "a + b", "after": "a * b"}
        with (
            patch(
                "continuum_code.core.app.propose",
                return_value={"reply": "OK", "edits": [edit]},
            ),
            patch("builtins.input", return_value="n"),
        ):
            self.s.run("cambia")
        self.before = self.s.store.load(self.s.store.id)

    def session(self):
        s = Session(self.root)
        self.addCleanup(s.store.db.close)
        return s

    def run_review(self, inputs=LOCAL, cmd=CMD):
        with patch("builtins.input", side_effect=inputs):
            self.s.command(cmd)

    def intact(self):
        self.assertEqual(self.s.model, AUTHOR)
        self.assertEqual(self.file.read_text(), OLD)
        self.assertEqual((self.s.history, self.s.pending()), self.before)
        self.assertEqual(self.s.store.load(self.s.store.id), self.before)

    def test_second_model_uses_only_proposed_lines(self):
        self.send.return_value = response(edits=[{"file": "oops"}], read="otro.py")
        self.run_review()
        self.send.assert_called_once()
        payload = self.send.call_args.args[2]
        self.assertEqual(payload["model"], "otro")
        self.assertEqual(payload["max_tokens"], 700)
        _, user = payload["messages"]
        self.assertIn("5 │ return a * b", user["content"])
        self.assertIn("Multiplica", user["content"])
        for data in ("historial privado", "fuera del fragmento", "a + b", "oops"):
            self.assertNotIn(data, str(payload))
        self.assertIn("Line 5 · return a * b", self.out.getvalue())
        self.assertIn("Completed · 1/1", self.out.getvalue())
        self.assertIn("Predicted result · 24", self.out.getvalue())
        self.intact()

    def test_resume_uses_author_even_if_active_model_changes(self):
        self.s = self.session()
        with patch.object(self.s, "welcome"):
            self.s.command("/resume")
        self.s.model = Model(name="otro")
        self.assertEqual(implementation(self.s.history), AUTHOR)
        self.run_review()
        self.assertEqual(self.send.call_args.args[2]["model"], "otro")
        self.assertEqual(self.s.model, Model(name="otro"))

    def test_only_author_available(self):
        self.catalog.return_value = ["autor"]
        self.run_review(["1"])
        self.send.assert_not_called()
        self.assertIn("other model", self.out.getvalue())
        self.intact()

    def test_denied_local_or_external_keeps_last_report_and_proposal(self):
        prior = self.s.agent_report = object()
        for answers in (
            [""],
            ["1", ""],
            ["1", "1", "n"],
            ["e", ""],
            [*REMOTE[:-1], ""],
        ):
            self.run_review(answers)
            self.intact()
            self.assertIs(self.s.agent_report, prior)
        self.assertIn("https://api.openai.com/v1/chat/completions", self.out.getvalue())
        self.assertNotIn("ficticio-para-tests", self.out.getvalue())
        self.send.assert_not_called()

    def test_external_transports_simulated(self):
        for index, provider in enumerate(CLOUD, 1):
            with self.subTest(provider=provider):
                self.send.reset_mock()
                self.run_review(["e", str(index), "otro", "s"])
                self.send.assert_called_once()
                dest = providers.endpoint(provider)[0]
                self.assertEqual(
                    self.send.call_args.kwargs["approved_destination"], dest
                )
                name, path, payload, _ = self.send.call_args.args
                self.assertEqual((name, path), (provider, dest.path))
                self.assertEqual(payload["max_tokens"], 700)
                self.assertNotIn("historial privado", str(payload))
                self.assertIn("return a * b", str(payload))
                self.assertEqual(self.s.agent_report.status, "Completed")
                self.intact()

    def test_missing_credentials_and_same_external_author(self):
        with (
            patch.dict(os.environ, OPENAI_API_KEY=""),
            self.assertRaisesRegex(ValueError, "Missing"),
        ):
            self.run_review(REMOTE)
        self.s.history[-1]["implementation"] = ["OpenAI", "otro"]
        with self.assertRaisesRegex(ValueError, "different"):
            self.run_review(REMOTE)
        self.send.assert_not_called()

    def test_endpoint_switch_after_preview(self):
        def changed(_):
            os.environ["CONTINUUM_API_URL"] = "https://other.invalid/path"
            return True

        with patch("continuum_code.core.app.yes", changed):
            self.run_review(["e", str(list(CLOUD).index("Compatible") + 1), "otro"])
        self.assertIn("Authorized destination changed", self.out.getvalue())
        self.send.assert_not_called()
        self.intact()

    def test_local_unavailable_never_calls_cloud(self):
        self.available.return_value = []
        self.run_review()
        self.send.assert_not_called()
        self.assertEqual(self.s.agent_report.status, "Interrupted")
        self.intact()

    def test_secret_checks(self):
        for secret in ("password=demo", "ficticio-para-tests"):
            with self.assertRaises(ValueError):
                self.run_review(REMOTE, CMD + " " + secret)
            self.s.files[self.file.name] = NEW + secret
            with self.assertRaises(ValueError):
                self.run_review(REMOTE)
            self.s.files[self.file.name] = NEW
            self.assertNotIn(secret, self.out.getvalue())
        self.send.assert_not_called()

    def test_conflict_before_send(self):
        def change(_):
            self.file.write_text("manual")
            return True

        with patch("continuum_code.core.app.yes", change):
            self.run_review(REMOTE[:-1])
        self.send.assert_not_called()
        self.assertEqual(self.file.read_text(), "manual")
        self.assertEqual(self.s.pending(), self.before[1])

    def test_discard_in_another_terminal_before_send(self):
        other = self.session()
        other.store.load(self.s.store.id)

        def discard(_):
            other.store.save(other.history, {})
            return True

        with patch("continuum_code.core.app.yes", discard):
            self.run_review(REMOTE[:-1])
        self.assertIn("Another terminal", self.out.getvalue())
        self.send.assert_not_called()

    def test_exclusion_and_link(self):
        rules = self.root / ".continuumignore"
        rules.write_text("*.py")
        with self.assertRaises(ValueError):
            self.run_review()
        rules.unlink()
        outside = self.root.parent / "otra.py"
        self.file.rename(outside)
        self.file.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.run_review()
        self.send.assert_not_called()

    def test_budget_and_file_limits(self):
        self.budget.return_value = Budget(100)
        with self.assertRaisesRegex(ValueError, "context"):
            self.run_review()
        self.s.files[self.file.name] = "é" * 4001
        with self.assertRaisesRegex(ValueError, "bytes"):
            self.run_review()
        self.send.assert_not_called()

    def test_unverified_line_or_missing_example(self):
        for payload in (
            response(line="1"),
            response(line=5),
            response(example=""),
            response(result=None),
            response(result="  "),
            response(reply=""),
        ):
            self.send.return_value = payload
            self.run_review()
            self.assertEqual(self.s.agent_report.status, "Interrupted")
            self.assertFalse(self.s.agent_report.replies)
            self.intact()

    def test_cancel_timeout_disconnect(self):
        from continuum_code.agents.review import DeadlineReached

        for exc, status in (
            (KeyboardInterrupt, "Cancelled"),
            (DeadlineReached, "Timed out"),
            (OSError, "Interrupted"),
        ):
            self.send.side_effect = exc
            self.run_review()
            self.assertEqual(self.s.agent_report.status, status)
            self.intact()

    def test_changed_file_invalidates_result(self):
        def change(*args, **kwargs):
            self.file.write_text("manual")
            return response()

        self.send.side_effect = change
        self.run_review()
        self.assertFalse(self.s.agent_report.replies)
        self.assertNotIn("Cumple", self.out.getvalue())

    def test_choose_one_or_list(self):
        self.run_review(LOCAL, "/review")
        self.send.assert_called_once()
        self.s.files["dos.py"] = "nuevo"
        self.run_review([], "/review")
        self.assertIn("dos.py", self.out.getvalue())
        with self.assertRaises(ValueError):
            self.run_review([], "/review ../dos.py")
        self.s.reset()
        self.run_review([], "/review")
        self.send.assert_called_once()

    def test_new_file_deletion_and_multiple_hunks(self):
        _, lines = review_messages("a.py", "", None, "a\nb")
        self.assertEqual(lines, {"1": "a\n", "2": "b"})
        old = "".join(f"line{i}\n" for i in range(15))
        new = old.replace("line0\n", "").replace("line14", "end")
        msgs, lines = review_messages("a.py", "", old, new)
        self.assertNotIn("line0", msgs[1]["content"])
        self.assertNotIn("7", lines)
        self.assertEqual(lines["14"], "end\n")

    def test_mixed_read_discards_preliminary_edits(self):
        first = {
            "read": "a.py",
            "edits": [{"file": "unexpected.py"}],
            "reply": "prematuro",
        }
        final = {"read": "", "edits": [], "reply": "final"}
        with patch(
            "continuum_code.models.providers.ask", side_effect=[first, final]
        ) as ask:
            result = providers.propose(
                AUTHOR, {"a.py": "a = 1\n" * 9000, "b.py": "b"}, [], "lee a.py"
            )
        self.assertEqual(ask.call_count, 2)
        self.assertTrue(ask.call_args.kwargs["final_read"])
        self.assertNotIn("unexpected", str(ask.call_args))
        self.assertIn("a.py (lines 1-", result["context"])
        self.assertFalse(result["edits"])
