"""Exercise /fleet through the CLI with isolated projects and fake model replies."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import fleet_queue
from continuum_code.core import app as continuum
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers


def edit(path="precio.py", before="precio=1", after="precio=2"):
    return {
        "reply": "Adjusted the price.",
        "read": "",
        "edits": [{"file": path, "before": before, "after": after}],
    }


class Fleet(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "state")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.root = base / "project"
        self.root.mkdir()
        self.source = self.root / "precio.py"
        self.source.write_bytes(b"precio=1\r\n")
        (self.root / "otra.py").write_text("otra_variable=17\n")
        self.session = self.open_session()
        self.cmd = self.session.command
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.catalog = self.enterContext(
            patch(
                "continuum_code.models.providers.models",
                return_value=[self.session.model.name],
            )
        )
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.enterContext(
            patch("continuum_code.models.providers.request", side_effect=AssertionError)
        )
        self.enterContext(
            patch(
                "continuum_code.core.task_resources.plan_workers",
                return_value=(2, "auto"),
            )
        )
        self.responses = {}
        self.waves = []
        self.run_workers = self.enterContext(
            patch("continuum_code.agents.fleet_workers.run", side_effect=self.workers)
        )

    def open_session(self):
        session = continuum.Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def workers(self, requests):
        self.waves.append(requests)
        for number, *_ in reversed(requests):
            yield number, self.responses.get(number, {"reply": "Reviewed."})

    def states(self):
        return {j.id: j.state for j in fleet_queue.jobs(self.session.store)}

    def propose(self):
        self.responses[1] = edit()
        self.cmd("/fleet add developer | precio.py | Increase the price")
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "done"})

    def test_decline_before_discovery_and_execution(self):
        self.cmd("/fleet add reviewer | precio.py | Check price")
        self.yes.return_value = False
        self.cmd("/fleet run")
        self.yes.assert_called()
        self.catalog.assert_not_called()
        self.run_workers.assert_not_called()
        self.assertEqual(self.states(), {1: "queued"})

    def test_each_job_gets_its_assigned_model_and_file_only(self):
        self.session.log("user", "private chat marker")
        first = self.session.model
        second = providers.Model("Ollama", "tiny:latest")
        self.catalog.return_value = [first.name, second.name]
        self.cmd("/fleet add reviewer | precio.py | Check price")
        self.session.model = second
        self.cmd("/fleet add developer | otra.py | Increase other value")
        self.responses[2] = edit("otra.py", "otra_variable=17", "otra_variable=18")
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "done", 2: "done"})
        (wave,) = self.waves
        by_id = {
            number: (model, str(messages), path)
            for number, model, messages, path in wave
        }
        model, prompt, path = by_id[1]
        self.assertEqual(model, first)
        self.assertIsNone(path)
        self.assertIn("precio=1", prompt)
        self.assertNotIn("otra_variable", prompt)
        model, prompt, path = by_id[2]
        self.assertEqual((model, path), (second, "otra.py"))
        self.assertIn("otra_variable=17", prompt)
        self.assertNotIn("precio=1", prompt)
        self.assertNotIn("private chat marker", str(wave))
        self.assertFalse(self.session.pending())

    def test_retry_after_restart_preserves_success_and_unblocks_dependencies(self):
        self.cmd("/fleet add architect | precio.py | Review structure")
        self.cmd("/fleet add security | otra.py | Review risks")
        self.cmd("/fleet add planner | precio.py | Plan fixes | 1,2")
        self.responses[2] = {"error": "offline"}
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "done", 2: "failed", 3: "queued"})
        self.responses.clear()
        resumed = self.open_session()
        resumed.command("/fleet retry")
        self.assertEqual(self.states(), {1: "done", 2: "done", 3: "done"})
        self.assertEqual(
            [{request[0] for request in wave} for wave in self.waves],
            [{1, 2}, {2}, {3}],
        )

    def test_echo_cannot_unblock_followup(self):
        self.cmd("/fleet add reviewer | precio.py | Check the price")
        self.cmd("/fleet add developer | precio.py | Update price | 1")
        self.responses[1] = {"reply": "CHECK  the price"}
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "failed", 2: "queued"})
        self.assertFalse(self.session.pending())
        self.responses[1] = {"reply": "Price is one."}
        self.responses[2] = edit()
        self.cmd("/fleet retry")
        self.assertEqual(self.states(), {1: "done", 2: "done"})

    def test_repeated_question_is_not_an_answer(self):
        self.cmd("/fleet add reviewer | precio.py | What is the price? Give a number.")
        self.responses[1] = {"reply": "What is the price?"}
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "failed"})

    def test_cancelled_job_is_never_dispatched(self):
        self.cmd("/fleet add tester | precio.py | Suggest tests")
        self.cmd("/fleet cancel 1")
        self.cmd("/fleet add reviewer | otra.py | Review only")
        self.cmd("/fleet run")
        self.cmd("/fleet list")
        self.assertEqual(self.states(), {1: "cancelled", 2: "done"})
        self.assertEqual([r[0] for wave in self.waves for r in wave], [2])
        self.assertIn("cancelled", self.out.getvalue().lower())

    def test_direct_mode_still_requires_stage_and_apply_then_undo(self):
        self.session.mode = "direct"
        self.propose()
        self.assertFalse(self.session.pending())
        self.assertEqual(self.source.read_bytes(), b"precio=1\r\n")
        self.yes.return_value = False
        self.cmd("/fleet stage")
        self.assertFalse(self.session.pending())
        self.assertEqual(self.states(), {1: "done"})
        self.yes.return_value = True
        self.cmd("/fleet stage")
        self.assertEqual(self.states(), {1: "staged"})
        self.assertEqual(
            self.session.pending(), {"precio.py": ["precio=1\r\n", "precio=2\r\n"]}
        )
        self.yes.return_value = False
        self.cmd("/apply")
        self.assertEqual(self.source.read_bytes(), b"precio=1\r\n")
        self.yes.return_value = True
        self.cmd("/apply")
        self.assertEqual(self.source.read_bytes(), b"precio=2\r\n")
        self.cmd("/undo precio.py")
        self.assertEqual(self.source.read_bytes(), b"precio=1\r\n")

    def test_stage_rechecks_original_after_manual_change(self):
        self.propose()
        self.source.write_text("manual=3\n")
        with self.assertRaises(ValueError):
            self.cmd("/fleet stage")
        self.assertEqual(self.source.read_text(), "manual=3\n")
        self.assertEqual(self.states(), {1: "done"})
        self.assertFalse(self.session.pending())

    def test_stage_respects_plan_mode_and_existing_proposals(self):
        self.propose()
        self.cmd("/plan")
        with self.assertRaises(ValueError):
            self.cmd("/fleet stage")
        self.assertFalse(self.session.pending())
        self.session.mode = "isolated"
        self.session.files["otra.py"] = "manual=4\n"
        pending = self.session.pending()
        with self.assertRaises(ValueError):
            self.cmd("/fleet stage")
        self.assertEqual(self.session.pending(), pending)
        self.assertEqual(self.states(), {1: "done"})

    def test_worker_cannot_redirect_an_edit_to_another_file(self):
        self.responses[1] = edit("otra.py", "otra_variable=17", "otra_variable=18")
        self.cmd("/fleet add developer | precio.py | Increase the price")
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "failed"})
        self.assertFalse(fleet_queue.jobs(self.session.store)[0].proposed)
        self.assertFalse(self.session.pending())

    def test_read_only_dependency_reviews_proposal_without_writing(self):
        self.responses[1] = edit()
        self.cmd("/fleet add developer | precio.py | Increase the price")
        self.cmd("/fleet add reviewer | precio.py | Review draft | 1")
        self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "done", 2: "done"})
        ((_, _, messages, path),) = self.waves[1]
        payload = json.loads(messages[1]["content"])
        self.assertIsNone(path)
        self.assertEqual(payload["source"], "precio=2\r\n")
        self.assertEqual(payload["reports"][0]["report"], self.responses[1]["reply"])
        self.assertEqual(self.source.read_bytes(), b"precio=1\r\n")
        self.assertFalse(self.session.pending())

    def test_interruption_keeps_completed_result_and_retries_only_unfinished(self):
        self.cmd("/fleet add reviewer | precio.py | Review price")
        self.cmd("/fleet add tester | otra.py | Suggest tests")

        def interrupt(requests):
            yield requests[0][0], {"reply": "First report"}
            raise KeyboardInterrupt

        self.run_workers.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.cmd("/fleet run")
        self.assertEqual(self.states(), {1: "done", 2: "failed"})
        self.run_workers.side_effect = self.workers
        self.open_session().command("/fleet retry")
        self.assertEqual([r[0] for wave in self.waves for r in wave], [2])
        self.assertEqual(self.states(), {1: "done", 2: "done"})
        self.assertEqual(fleet_queue.jobs(self.session.store)[0].reply, "First report")

    def test_stage_save_failure_leaves_proposal_available_for_retry(self):
        self.propose()
        with (
            patch.object(self.session.store, "save", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            self.cmd("/fleet stage")
        self.assertFalse(self.session.pending())
        self.assertEqual(self.states(), {1: "done"})
        self.cmd("/fleet stage")
        self.assertEqual(self.states(), {1: "staged"})

    def test_local_only_policy_rechecked_for_previously_queued_node(self):
        with patch(
            "continuum_code.integrations.nodes.node_transport.models",
            return_value=["remote"],
        ) as catalog:
            self.cmd("/nodes add gpu https://example.test/v1")
            self.cmd("/nodes connect gpu")
            self.cmd("/fleet add reviewer | precio.py | Review price")
            self.cmd("/router local-only")
            with self.assertRaisesRegex(ValueError, "local-only"):
                self.cmd("/fleet run")
            catalog.assert_called_once()
        self.run_workers.assert_not_called()
        self.assertEqual(self.states(), {1: "queued"})
