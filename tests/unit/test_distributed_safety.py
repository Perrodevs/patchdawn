"""Approval and recovery boundaries across workspaces and fleet jobs."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import fleet_queue
from continuum_code.core.app import Session
from continuum_code.memory import storage
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model
from continuum_code.workspace import multi_workspace as mw


class DistributedSafety(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "state"))
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.home = self.open_project("home")
        self.other = self.open_project("peer")
        self.cmd(f"add peer {self.other.root}")
        self.enterContext(
            patch("continuum_code.models.providers.request", side_effect=AssertionError)
        )
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))

    def open_project(self, name):
        root = self.base / name
        root.mkdir()
        (root / "a.py").write_text("a=1")
        session = Session(root)
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, command, yes=lambda _: True):
        mw.workspace_command(self.home, command, yes)

    def plan(self):
        for session in (self.home, self.other):
            session.files["a.py"] = "a=2"
            session.log("assistant", "Proposal", implementation=["local", "model"])
            session.save(step="proposal")
        self.cmd("access home edit")
        self.cmd("access peer edit")
        self.cmd(f"plan home:{self.home.store.id} peer:{self.other.store.id}")

    def test_reattached_replacement_cannot_inherit_plan_approval(self):
        self.plan()
        root = self.other.root

        def replace_peer(prompt):
            if "in peer" in prompt:
                self.cmd("remove peer")
                root.rename(self.base / "old")
                root.mkdir()
                (root / "a.py").write_text("a=1")
                self.cmd(f"add peer {root}")
                self.cmd("access peer edit")
            return True

        with self.assertRaisesRegex(ValueError, "folder changed"):
            self.cmd("apply 1", replace_peer)
        for path in (root, self.home.root, self.base / "old"):
            self.assertEqual((path / "a.py").read_text(), "a=1")

    def test_interrupted_final_write_recovers_task_without_replay(self):
        self.plan()
        write = storage.write

        def interrupt(root, *args, **options):
            write(root, *args, **options)
            if root == self.other.root:
                raise KeyboardInterrupt

        with (
            patch("continuum_code.memory.storage.write", side_effect=interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.cmd("apply 1")
        db = self.home.store.db
        self.assertEqual(
            [r[0] for r in db.execute("SELECT state FROM tasks")], ["completed"] * 2
        )
        # Simulate abrupt exit after the last journal entry, before task sync.
        with db:
            db.execute(
                "UPDATE tasks SET state='pending' WHERE chat=?", (self.other.store.id,)
            )
        with patch("continuum_code.memory.storage.write", side_effect=AssertionError):
            self.cmd("recover 1")
        self.assertEqual(
            [r[0] for r in db.execute("SELECT state FROM tasks")], ["completed"] * 2
        )

    def test_partial_rollback_keeps_unwritten_proposal_pending(self):
        self.home.files["b.py"] = "b=2"
        self.plan()
        write = storage.write

        def stop(root, name, *args, **options):
            if name == "b.py":
                raise OSError("Interruption")
            write(root, name, *args, **options)

        with (
            patch("continuum_code.memory.storage.write", side_effect=stop),
            self.assertRaises(OSError),
        ):
            self.cmd("apply 1")
        self.cmd("rollback 1")
        self.assertEqual(self.home.pending(), {"b.py": [None, "b=2"]})
        state = self.home.store.db.execute(
            "SELECT state FROM tasks WHERE chat=?", (self.home.store.id,)
        ).fetchone()[0]
        self.assertEqual(state, "pending")

    def test_detachment_forgets_scoped_chat_without_deleting_it(self):
        with patch.object(mw, "propose", return_value={"reply": "Answer"}) as ask:
            self.cmd("switch peer")
            self.cmd("chat original")
            first = self.other.store.latest_id()
            self.cmd("remove peer")
            self.cmd(f"add peer {self.other.root}")
            self.cmd("switch peer")
            self.cmd("chat next")
            self.assertNotIn("original", str(ask.call_args))
            self.assertNotEqual(first, self.other.store.latest_id())
            self.assertIn("original", str(self.other.store.load(first)))

    def test_revoked_sharing_stops_dispatch(self):
        self.cmd("sharing home on")
        self.cmd("sharing peer on")

        def revoke(_):
            self.cmd("sharing peer off")
            return True

        with (
            patch.object(mw, "ask") as ask,
            self.assertRaisesRegex(ValueError, "sharing"),
        ):
            self.cmd("share home:a.py peer:a.py | compare", revoke)
        ask.assert_not_called()

    def test_cloud_account_rejected_at_queue_boundary(self):
        with self.assertRaises(ValueError):
            fleet_queue.add(
                self.home.store,
                "planner",
                Model("OpenAI", "model"),
                "a.py",
                "review",
                "a" * 64,
            )
        self.assertFalse(fleet_queue.jobs(self.home.store))

    def queue_pair(self):
        self.enterContext(
            patch(
                "continuum_code.core.task_resources.plan_workers",
                return_value=(2, "auto"),
            )
        )
        (self.home.root / "b.py").write_text("b=1")
        for path in ("a.py", "b.py"):
            self.home.command(f"/fleet add reviewer | {path} | Check")

    def test_second_denial_skips_entire_batch_including_discovery(self):
        self.queue_pair()
        with (
            patch("continuum_code.core.app.yes", side_effect=[True, False]),
            patch(
                "continuum_code.models.providers.models",
                return_value=[self.home.model.name],
            ) as catalog,
            patch("continuum_code.agents.fleet_workers.run") as run,
        ):
            self.home.command("/fleet run")
        catalog.assert_not_called()
        run.assert_not_called()
        self.assertEqual(
            [j.state for j in fleet_queue.jobs(self.home.store)], ["queued"] * 2
        )

    def test_stale_second_input_leaves_first_job_queued(self):
        self.queue_pair()

        calls = iter((1, 2))

        def approve(_):
            if next(calls) == 2:
                (self.home.root / "b.py").write_text("b=3")
            return True

        with (
            patch("continuum_code.core.app.yes", side_effect=approve),
            patch(
                "continuum_code.models.providers.models",
                return_value=[self.home.model.name],
            ),
            patch("continuum_code.agents.fleet_workers.run") as run,
            self.assertRaisesRegex(ValueError, "Conflict"),
        ):
            self.home.command("/fleet run")
        run.assert_not_called()
        self.assertEqual(
            [j.state for j in fleet_queue.jobs(self.home.store)], ["queued"] * 2
        )
