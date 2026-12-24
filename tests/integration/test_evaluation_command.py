"""/eval with real checks and storage, and scripted model replies."""

import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, task_resources
from continuum_code.models import eval_tasks, evaluation, providers

SHORT = eval_tasks.TASKS[:4]
SETTINGS = {"window": 8192, "attempts": 3}


class Evaluation(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        (self.root / "private_notes.py").write_text("OWNER = 'Nobody'\n")
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.s = app.Session(self.root)
        self.s.model = providers.Model()
        self.addCleanup(self.s.store.db.close)
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.enterContext(
            patch(
                "continuum_code.models.providers.models",
                return_value=[self.s.model.name, "other-7b"],
            )
        )
        self.enterContext(
            patch(
                "continuum_code.memory.context_window.loaded_limit",
                return_value=(8192, True),
            )
        )
        self.enterContext(
            patch("socket.socket.connect", side_effect=AssertionError("network"))
        )
        self.broken = {}
        self.sent = []
        self.ask = self.enterContext(
            patch("continuum_code.models.providers.ask", side_effect=self.reply)
        )
        self.enterContext(patch.object(evaluation, "TASKS", SHORT))

    def reply(self, model, messages, **options):
        text = messages[-1]["content"]
        self.sent.append(json.dumps(messages))
        task = next(t for t in SHORT if t.prompt in text)
        if (fault := self.broken.get(task.name)) is not None:
            return fault() if callable(fault) else fault
        keys = ("file", "before", "after")
        return {
            "reply": "Done",
            "edits": [dict(zip(keys, edit, strict=True)) for edit in task.answer],
        }

    def run_eval(self, line="/eval run"):
        # The default arguments were bound to the full task set at import time.
        with patch.object(evaluation.run, "__defaults__", (SHORT,)):
            self.s.command(line)

    def rows(self):
        return self.s.store.db.execute("SELECT * FROM evaluations").fetchall()

    def test_scores_and_keeps_the_project_out(self):
        before = self.s.store.db.execute("SELECT count(*) FROM chats").fetchone()[0]
        self.run_eval()
        (row,) = self.rows()
        self.assertEqual(
            json.loads(row["results"]), {t.name: ["pass", 1] for t in SHORT}
        )
        self.assertEqual(row["calls"], 0)
        self.assertIn("4/4 passed", self.out.getvalue())
        self.assertNotIn("private_notes", "".join(self.sent))
        self.assertNotIn(eval_tasks.CHECK, "".join(self.sent))
        self.assertEqual([p.name for p in self.root.iterdir()], ["private_notes.py"])
        after = self.s.store.db.execute("SELECT count(*) FROM chats").fetchone()[0]
        self.assertEqual(before, after)

    def test_induced_faults_lower_the_score_and_are_named(self):
        self.run_eval()

        def malformed():
            raise providers.ModelError("reply", "Invalid response from LM Studio.")

        names = [t.name for t in SHORT]
        self.broken = {
            names[0]: {"reply": "", "edits": []},
            names[1]: {
                "reply": "",
                "edits": [{"file": "app.py", "before": "absent", "after": "x"}],
            },
            names[2]: malformed,
        }
        self.run_eval()
        results = json.loads(self.rows()[1]["results"])
        self.assertEqual(
            [results[n] for n in names],
            [["nothing", 1], ["edit", 3], ["reply", 1], ["pass", 1]],
        )
        text = self.out.getvalue()
        self.assertIn("4 → 1 of 4", text)
        self.assertIn("can be chance", text)

    def test_wrong_code_gets_one_retry_with_the_result(self):
        name = SHORT[1].name
        wrong = {
            "reply": "",
            "edits": [{"file": "app.py", "before": "tags=[]", "after": "tags=()"}],
        }

        def once():
            del self.broken[name]
            self.broken[name] = {
                "reply": "",
                "edits": [
                    {
                        "file": "app.py",
                        "before": "tags=()):\n",
                        "after": "tags=None):\n    tags = [] if tags is None else tags\n",
                    }
                ],
            }
            return wrong

        self.broken[name] = once
        self.run_eval()
        self.assertEqual(json.loads(self.rows()[0]["results"])[name], ["pass", 2])
        self.assertIn("failed its check", self.sent[2])

    def test_rejected_retry_does_not_hide_the_wrong_result(self):
        self.run_eval()
        task = SHORT[0]
        bad = {
            "file": "app.py",
            "before": "return items // size + 1",
            "after": "return 12345",
        }
        rejected = dict(bad, before="no such fragment")
        replies = iter([bad, rejected, rejected])
        self.broken[task.name] = lambda: {
            "reply": "local only",
            "edits": [next(replies)],
        }
        self.run_eval()
        row = self.rows()[-1]
        self.assertEqual(json.loads(row["results"])[task.name], ["edit", 3])
        self.assertEqual(
            json.loads(row["settings"])["attempt_history"][task.name],
            ["check", "edit", "edit"],
        )
        self.assertNotIn("12345", row["settings"])
        self.assertNotIn("local only", row["settings"])
        self.assertNotIn("Trace the failing input", self.sent[len(SHORT)])
        system = json.loads(self.sent[len(SHORT) + 1])[0]["content"]
        self.assertIn("\nTrace the failing input", system)
        self.assertIn("smaller unique", self.sent[len(SHORT) + 2])
        self.out.truncate(0)
        self.out.seek(0)
        self.s.command("/eval show " + str(row["id"]))
        self.assertIn(
            "wrong result → edit did not apply → edit did not apply",
            self.out.getvalue(),
        )
        self.assertNotIn("Context or attempts differ", self.out.getvalue())

    def test_server_failure_or_interrupt_saves_nothing(self):
        for error in (
            ValueError("Could not connect to LM Studio."),
            KeyboardInterrupt(),
        ):

            def fail(error=error):
                raise error

            self.broken[SHORT[2].name] = fail
            with self.assertRaises(type(error)):
                self.run_eval()
        self.assertEqual(self.rows(), [])
        self.assertIn("No result saved", self.out.getvalue())
        self.assertIsNone(task_resources.current.get())

    def test_requires_consent_and_a_local_model(self):
        self.yes.return_value = False
        self.run_eval()
        self.ask.assert_not_called()
        with self.assertRaisesRegex(ValueError, "not available"):
            self.run_eval("/eval run missing")
        self.s.model = providers.Model("OpenAI", "example")
        with self.assertRaisesRegex(ValueError, "local model"):
            self.run_eval()
        for bad in ("x", "show x", "show 9", "compare 1", "compare 1 2"):
            with self.assertRaises(ValueError):
                self.s.command("/eval " + bad)

    def test_history_is_bounded_and_task_sets_never_mix(self):
        model = providers.Model()
        good = {t.name: ["pass", 1] for t in SHORT}
        for _ in range(evaluation.KEEP + 3):
            number = evaluation.save(self.s.store, model, good, 1, 4, 10, SETTINGS)
        self.assertEqual(len(self.rows()), evaluation.KEEP)
        with self.s.store.db:
            self.s.store.db.execute(
                "UPDATE evaluations SET suite='old' WHERE id=?", (number,)
            )
        with self.assertRaisesRegex(ValueError, "cannot be compared"):
            self.s.command(f"/eval compare {number - 1} {number}")
        self.s.command(f"/eval show {number}")
        self.assertIn("Older task set", self.out.getvalue())
        self.assertEqual(evaluation.latest(self.s.store)[0]["id"], number - 1)

    def test_setup_shows_measurements_and_size(self):
        names = [providers.Model().name, "other-7b", "huge-70b", "unknown"]
        good = {t.name: ["pass", 1] for t in SHORT}
        bad = {**good, SHORT[0].name: ["check", 2]}
        evaluation.save(self.s.store, providers.Model(), good, 5, 4, None, SETTINGS)
        evaluation.save(
            self.s.store, providers.Model("LM Studio", names[1]), bad, 3, 4, 9, SETTINGS
        )
        with patch(
            "continuum_code.core.telemetry.hardware", return_value=(24576, 8, 1)
        ):
            notes = evaluation.notes(self.s.store, "LM Studio", names)
        self.assertIn("4/4 in 5 s", notes[names[0]])
        self.assertIn("best measured", notes[names[0]])
        self.assertIn("3/4", notes[names[1]])
        self.assertNotIn("best", notes[names[1]])
        self.assertIn("probably too large", notes[names[2]])
        self.assertEqual(notes["unknown"], "")
        with (
            patch("continuum_code.core.app.models", return_value=names),
            patch("continuum_code.core.app.view.ask", side_effect=["1", "2"]),
        ):
            self.s.command("/setup")
        self.assertEqual(self.s.model.name, "other-7b")
        self.assertIn("best measured", self.out.getvalue())

    def test_size_and_chance(self):
        self.assertIsNone(evaluation.size_mb("model-v2"))
        self.assertLess(evaluation.size_mb("smollm2:135m"), 2000)
        self.assertEqual(
            evaluation.size_mb("qwen/qwen3.5-9b"), evaluation.size_mb("x-9B-instruct")
        )
        self.assertEqual(evaluation.chance(1, 1), 1)
        self.assertLess(evaluation.chance(6, 0), 0.05)
        self.assertGreater(evaluation.chance(5, 0), 0.05)

    def test_repeat_tracks_variable_tasks_without_reading_project(self):
        # Exactly one missed edit, in the middle run.
        def missed():
            del self.broken[SHORT[0].name]
            return {"reply": "No edits", "edits": []}

        def scripted(model, messages, **kwargs):
            self.assertEqual(model.name, "other-7b")
            if len(self.sent) == len(SHORT):
                self.broken[SHORT[0].name] = missed
            return self.reply(model, messages, **kwargs)

        self.ask.side_effect = scripted
        self.run_eval("/eval run other-7b --repeat 3")
        self.yes.assert_called_once()
        self.assertIn("3 runs", self.yes.call_args.args[0])
        self.assertEqual(len(self.sent), 12)
        self.assertNotIn("private_notes", "".join(self.sent))
        self.assertEqual([r["model"] for r in self.rows()], ["other-7b"] * 3)
        self.assertNotEqual(self.s.model.name, "other-7b")
        text = self.out.getvalue()
        self.assertIn("11/12 passed", text)
        self.assertIn("3–4 of 4", text)
        self.assertIn("Unstable (1)", text)
        self.assertIn("Failures · 1 no changes proposed", text)
        self.assertIn(f"{SHORT[0].name} (2/3)", text)
        self.assertEqual(evaluation.latest(self.s.store)[0]["id"], 3)
        self.s.command("/eval compare 1 2")
        self.assertIn("4 → 3 of 4", self.out.getvalue())

    def test_repeat_reports_stable_failures_separately(self):
        self.broken[SHORT[1].name] = {"reply": "", "edits": []}
        self.run_eval("/eval run --repeat 2")
        text = self.out.getvalue()
        self.assertIn("Unstable (0)", text)
        self.assertIn("Always failed (1) · " + SHORT[1].name, text)
        self.assertIn("Always passed (3)", text)

    def test_repeat_rejects_bad_counts_before_contact_and_respects_decline(self):
        with patch.object(providers, "models") as listing:
            for arg in (
                "--repeat",
                "--repeat 0",
                "--repeat -1",
                "--repeat 6",
                "--repeat 2.5",
                "--repeat 2 more",
                "--repeat 2 --repeat 3",
                "other-7b --repeat=x",
                "--unknown",
            ):
                with self.subTest(arg=arg), self.assertRaises(ValueError):
                    self.run_eval("/eval run " + arg)
            listing.assert_not_called()
        self.yes.assert_not_called()
        self.yes.return_value = False
        self.run_eval("/eval run --repeat 3")
        self.ask.assert_not_called()
        self.assertEqual(self.rows(), [])

    def test_interrupted_repeat_preserves_previous_history(self):
        self.run_eval()
        old = self.rows()
        for error in (KeyboardInterrupt(), ValueError("server stopped")):
            self.sent.clear()

            def disconnect(model, messages, error=error, **kwargs):
                if len(self.sent) == len(SHORT):
                    raise error
                return self.reply(model, messages, **kwargs)

            self.ask.side_effect = disconnect
            with self.assertRaises(type(error)):
                self.run_eval("/eval run --repeat 2")
            self.assertEqual(len(self.sent), len(SHORT))
            self.assertEqual(self.rows(), old)
            self.assertIsNone(task_resources.current.get())

    def test_second_insert_failure_rolls_back_whole_series(self):
        self.s.store.db.execute("""CREATE TRIGGER stop_save BEFORE INSERT ON evaluations
            WHEN (SELECT count(*) FROM evaluations) = 1
            BEGIN SELECT RAISE(ABORT, 'test rollback'); END""")

        with self.assertRaisesRegex(sqlite3.IntegrityError, "test rollback"):
            self.run_eval("/eval run --repeat 2")
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
