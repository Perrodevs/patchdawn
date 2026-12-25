"""Multi-project checks against private proposals and actual file journals."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.agents import goals
from continuum_code.agents.team import fingerprint
from continuum_code.core.app import Session
from continuum_code.memory import storage
from continuum_code.workspace.multi_workspace import ACTIONS, workspace_command


class WorkspacePreflight(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "state"))
        )
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.home = self.project("client")
        self.api = self.project("api")
        self.db = self.home.store.db
        self.cmd(f"add api {self.api.root}")
        self.cmd("access home edit")
        self.cmd("access api edit")
        self.cmd("depends home api")
        self.plan = f"plan home:{self.home.store.id} api:{self.api.store.id}"

    def project(self, name):
        root = self.base / name
        root.mkdir()
        (root / "source.py").write_text("x=1")
        s = Session(root)
        self.addCleanup(s.store.db.close)
        s.files["source.py"] = "x=2"
        s.log(
            "assistant", f"private reply for {name}", implementation=["local", "test"]
        )
        s.save(step="proposal")
        return s

    def cmd(self, arg, yes=lambda _: True):
        workspace_command(self.home, arg, yes)

    def evidence(self, s, passed=True, digest=None):
        # Seed acceptance metadata. No model or external test execution is required.
        s.log(
            "assistant",
            "test fixture",
            pending_test=passed,
            tested_snapshot=digest or fingerprint(s.files),
        )
        s.save(step="verified" if passed else "failed")

    def verified_plan(self):
        self.evidence(self.home)
        self.evidence(self.api)
        self.cmd(self.plan)

    def report(self):
        with redirect_stdout(io.StringIO()) as out:
            self.home.command("/workspace check 1")
        return out.getvalue()

    def contents(self):
        return tuple((s.root / "source.py").read_text() for s in (self.api, self.home))

    def test_check_is_read_only_including_session_cursor_and_journal(self):
        self.verified_plan()
        self.cmd("access api read")
        before = self.home.store.id, self.home.store.rev, self.home.pending()
        before_db = list(self.db.iterdump())
        with (
            patch("continuum_code.core.app.yes", side_effect=AssertionError),
            patch.object(storage.Store, "recover", side_effect=AssertionError),
            patch("continuum_code.core.app.test", side_effect=AssertionError),
        ):
            report = self.report()
        self.assertIn("check", ACTIONS)
        self.assertIn("apply-verified", ACTIONS)
        self.assertIn("api → home", report)
        self.assertIn("api · read", report)
        self.assertIn("home · edit", report)
        self.assertEqual(report.count("tests passed"), 2)
        self.assertEqual(report.count("0/1 applied · source.py"), 2)
        for hidden in ("private reply", "x=1", "x=2", "apply-verified"):
            self.assertNotIn(hidden, report)
        self.assertEqual(
            (self.home.store.id, self.home.store.rev, self.home.pending()), before
        )
        self.assertEqual(list(self.db.iterdump()), before_db)
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_check_never_acknowledges_an_interrupted_write(self):
        self.verified_plan()
        with self.db:
            self.db.execute(
                "INSERT INTO changes(project,chat,name,old,new,state) VALUES(?,?,?,?,?,'writing')",
                (self.api.store.key, self.api.store.id, "source.py", "x=1", "x=2"),
            )
        self.assertIn("Unfinished file journal", self.report())
        self.assertEqual(
            self.db.execute("SELECT state FROM changes").fetchone()[0], "writing"
        )

    def test_missing_failed_and_mismatched_evidence_block_before_questions(self):
        yes = Mock(side_effect=AssertionError)
        self.evidence(self.api)
        for i, result in enumerate((None, False, True, 1), 1):
            if result is not None:
                self.evidence(self.home, result, "old" if result is True else None)
            self.cmd(self.plan)
            with self.assertRaisesRegex(ValueError, "passing tests"):
                self.cmd(f"apply-verified {i}", yes)
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_denial_then_verified_application_and_rollback(self):
        self.verified_plan()
        self.assertIn("/workspace apply-verified 1", self.report())
        approvals = Mock(side_effect=[True, False])
        self.cmd("apply-verified 1", approvals)
        self.assertIn("api", approvals.call_args_list[0].args[0])
        self.assertEqual(self.contents(), ("x=1", "x=1"))
        self.cmd("apply-verified 1")
        self.assertEqual(self.contents(), ("x=2", "x=2"))
        self.assertIn("/workspace rollback 1", self.report())
        self.cmd("unlink home api")
        self.cmd("rollback 1")
        self.assertEqual(self.contents(), ("x=1", "x=1"))
        self.assertIn("rolled back", self.report())

    def test_same_order_dependency_change_blocks_even_during_approval(self):
        self.verified_plan()

        def alter(_):
            self.cmd("unlink home api")
            return True

        with self.assertRaisesRegex(ValueError, "Dependencies changed"):
            self.cmd("apply-verified 1", alter)
        self.assertIn("Dependencies changed", self.report())
        for action in ("apply", "recover"):
            with self.assertRaisesRegex(ValueError, "Dependencies changed"):
                self.cmd(action + " 1", Mock(side_effect=AssertionError))
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_tied_dependencies_keep_original_order(self):
        # jobs depends on an unselected project. Its step and the UI step
        # are both eligible after their own prerequisites become ready.
        shared = self.base / "shared"
        shared.mkdir()
        jobs = self.project("jobs")
        self.cmd(f"add shared {shared}")
        self.cmd(f"add jobs {jobs.root}")
        self.cmd("depends jobs shared")
        self.cmd("access jobs edit")
        for s in (self.home, self.api, jobs):
            self.evidence(s)
        self.cmd(
            f"plan jobs:{jobs.store.id} api:{self.api.store.id} home:{self.home.store.id}"
        )
        self.assertIn("api → jobs → home", self.report())
        self.cmd("apply-verified 1")
        self.assertEqual((jobs.root / "source.py").read_text(), "x=2")
        self.assertEqual(list(shared.iterdir()), [])

    def test_transitive_dependencies_and_unrelated_projects(self):
        for name in ("shared", "other"):
            root = self.base / name
            root.mkdir()
            self.cmd(f"add {name} {root}")
        self.cmd("depends api shared")
        self.verified_plan()
        self.cmd("depends other shared")
        self.assertIn("/workspace apply-verified", self.report())
        self.cmd("unlink other shared")
        self.cmd("depends shared other")
        self.assertIn("Dependencies changed", self.report())

    def test_revoking_permission_or_changing_a_test_blocks_every_write(self):
        self.verified_plan()
        for change in ("access", "test"):

            def alter(_, change=change):
                if change == "access":
                    self.cmd("access api read")
                else:
                    (self.home.root / "test_extra.py").write_text("x=4")
                return True

            with self.assertRaises(ValueError):
                self.cmd("apply-verified 1", alter)
            self.cmd("access api edit")
            self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_changed_check_during_approval(self):
        self.verified_plan()

        def alter(_):
            self.evidence(self.api, False)
            return True

        with self.assertRaisesRegex(ValueError, "stale"):
            self.cmd("apply-verified 1", alter)
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_resume_after_interruption_and_conflicting_rollback(self):
        self.verified_plan()
        write = storage.write

        def interrupt(*args, **options):
            write(*args, **options)
            raise KeyboardInterrupt

        with (
            patch.object(storage, "write", side_effect=interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.cmd("apply-verified 1")
        self.assertEqual(self.contents(), ("x=2", "x=1"))
        report = self.report()
        self.assertIn("1/1 applied", report)
        self.assertIn("0/1 applied", report)
        self.assertIn("/workspace rollback 1", report)
        self.assertIn("/workspace apply-verified 1", report)
        with patch.object(storage, "write", wraps=write) as writer:
            self.cmd("apply-verified 1")
            writer.assert_called_once()
        (self.api.root / "source.py").write_text("manual")
        self.assertIn("Rollback blocked", self.report())
        self.assertNotIn("/workspace rollback 1", self.report())
        with self.assertRaises(ValueError):
            self.cmd("rollback 1")
        self.assertEqual(self.contents(), ("manual", "x=2"))

    def test_goal_task_cannot_bypass_its_controller(self):
        self.verified_plan()
        number = goals.create(self.api.store, "fix", [goals.Step("edit")])
        with self.db:
            self.db.execute(
                "UPDATE goal_steps SET task=? WHERE goal=?",
                (self.api.history[0]["task_id"], number),
            )
        for arg in (self.plan, "apply 1", "apply-verified 1", "recover 1"):
            with self.assertRaisesRegex(ValueError, "/goal"):
                self.cmd(arg, Mock(side_effect=AssertionError))
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_cancelled_task_cannot_be_applied(self):
        self.verified_plan()
        self.api.command("/cancel " + str(self.api.history[0]["task_id"]))
        with self.assertRaisesRegex(ValueError, "task unavailable"):
            self.cmd("apply-verified 1", Mock(side_effect=AssertionError))
        self.assertEqual(self.contents(), ("x=1", "x=1"))

    def test_legacy_plan_remains_recoverable(self):
        self.verified_plan()
        parts = json.loads(
            self.db.execute("SELECT parts FROM workspace_plans").fetchone()[0]
        )
        for p in parts:
            p.pop("requires")
        with self.db:
            self.db.execute("UPDATE workspace_plans SET parts=?", (json.dumps(parts),))
        self.assertIn("Legacy plan", self.report())
        with self.assertRaisesRegex(ValueError, "Legacy plan"):
            self.cmd("apply-verified 1", Mock(side_effect=AssertionError))
        self.cmd("apply 1")
        self.cmd("rollback 1")
        self.assertEqual(self.contents(), ("x=1", "x=1"))
