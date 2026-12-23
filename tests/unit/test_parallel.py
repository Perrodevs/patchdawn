import io
import json
import multiprocessing
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import parallel_edits as pe
from continuum_code.agents.review import implementation
from continuum_code.agents.subagents import DeadlineReached, deadline
from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model, ask

A = "mi tienda.py"
B = "precio.py"
CMD = f"/parallel {A} | ajustar suma | {B} | ajustar tarifa"
SAME = f"/parallel {A} | ajustar suma | {A} | ajustar total"


def result(name, old, new):
    return {
        "edits": [{"file": name, "before": old, "after": new}],
        "read": "",
        "reply": "ok",
    }


def rendezvous(pipe, model, name, barrier):
    with pipe:
        barrier.wait(timeout=5)
        if name == B:
            pipe.send_bytes(b'{"label":"B"}')
        else:
            time.sleep(0.05)
            pipe.send_bytes(b'{"label":"A"}')


def idle(pipe, model, name, prompt):
    time.sleep(10)


def failed(pipe, model, name, prompt):
    if name == B:
        time.sleep(10)
    else:
        pipe.send_bytes(b'{"error":"HTTP 500"}')


class Workers(unittest.TestCase):
    def test_actually_concurrent_and_ordered(self):
        barrier = multiprocessing.get_context("spawn").Barrier(2)
        with patch.object(pe, "worker", rendezvous):
            output = pe.run_pair(Model(), [(A, barrier), (B, barrier)])
        self.assertEqual(output, [{"label": "A"}, {"label": "B"}])

    def test_stalled_workers_are_reaped(self):
        before = set(multiprocessing.active_children())
        with (
            patch.object(pe, "worker", idle),
            self.assertRaises(DeadlineReached),
            deadline(0.4),
        ):
            pe.run_pair(Model(), [(A, []), (B, [])])
        self.assertEqual(set(multiprocessing.active_children()), before)

    def test_server_error_stops_sibling(self):
        before = set(multiprocessing.active_children())
        with (
            patch.object(pe, "worker", failed),
            self.assertRaisesRegex(ValueError, "500"),
            deadline(5),
        ):
            pe.run_pair(Model(), [(A, []), (B, [])])
        self.assertEqual(set(multiprocessing.active_children()), before)

    def test_schema_and_output_bound(self):
        data = {"choices": [{"message": {"content": json.dumps(result(A, "x", "y"))}}]}
        with (
            patch(
                "continuum_code.models.providers.request", return_value=data
            ) as transport,
            patch.object(Budget, "for_model", return_value=Budget()),
        ):
            ask(Model(), [], edit_path=A, output_limit=1200)
            body = transport.call_args.args[2]
            edits = body["response_format"]["json_schema"]["schema"]["properties"][
                "edits"
            ]
            self.assertEqual((edits["minItems"], edits["maxItems"]), (1, 1))
            self.assertEqual(edits["items"]["properties"]["file"]["enum"], [A])
            self.assertEqual(body["max_tokens"], 1200)
            with self.assertRaises(ValueError):
                ask(Model("OpenAI", "x"), [], edit_path=A)
            transport.assert_called_once()


class Parallel(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(temp / "state")))
        self.root = temp / "proyecto"
        self.root.mkdir()
        self.a = self.root / A
        self.b = self.root / B
        self.a.write_bytes(b"suma=1\r\ntotal=2\r\n")
        self.b.write_text("tarifa=3\n")
        self.session = Session(self.root)
        self.addCleanup(self.session.store.db.close)
        self.cmd = self.session.command
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.confirm = self.enterContext(patch("builtins.input", return_value="s"))
        self.catalog = self.enterContext(
            patch.object(pe, "models", return_value=[self.session.model.name])
        )
        self.budget = self.enterContext(
            patch.object(Budget, "for_model", return_value=Budget())
        )
        self.left = result(A, "suma=1", "suma=10")
        self.right = result(B, "tarifa=3", "tarifa=8")
        self.pair = self.enterContext(
            patch.object(pe, "run_pair", return_value=[self.left, self.right])
        )

    def test_two_files_even_direct_requires_approval(self):
        self.session.mode = "direct"
        self.session.log("user", "conversación privada")
        self.cmd(CMD)
        self.assertEqual(self.a.read_text(), "suma=1\ntotal=2\n")
        self.assertEqual(self.b.read_text(), "tarifa=3\n")
        first, second = self.pair.call_args.args[1]
        self.assertNotIn("tarifa", str(first))
        self.assertNotIn("suma", str(second))
        self.assertNotIn("privada", str([first, second]))
        self.assertEqual(implementation(self.session.history), self.session.model)
        self.assertEqual(set(self.session.pending()), {A, B})
        self.confirm.return_value = "n"
        self.cmd("/apply")
        self.assertEqual(self.session.store.active(), [])
        self.confirm.return_value = "s"
        self.cmd("/apply")
        self.assertEqual(self.a.read_bytes(), b"suma=10\r\ntotal=2\r\n")
        self.assertEqual(self.b.read_text(), "tarifa=8\n")
        self.cmd("/undo " + B)
        self.cmd("/undo " + A)
        self.assertEqual(self.a.read_bytes(), b"suma=1\r\ntotal=2\r\n")
        self.assertEqual(self.b.read_text(), "tarifa=3\n")

    def test_guide_cancel(self):
        self.confirm.side_effect = [A, "suma", ""]
        self.cmd("/parallel")
        self.catalog.assert_not_called()
        self.pair.assert_not_called()

    def test_guide_and_resume(self):
        self.confirm.side_effect = [A, "suma", B, "tarifa", "s"]
        self.cmd("/parallel")
        other = Session(self.root)
        self.addCleanup(other.store.db.close)
        other.command("/resume")
        self.assertEqual(other.pending(), self.session.pending())
        self.assertEqual(implementation(other.history), self.session.model)

    def test_reversed_order_and_crlf(self):
        self.pair.return_value = [
            result(A, "total=2", "total=333"),
            result(A, "suma=1\n", "suma=100\n"),
        ]
        self.cmd(SAME)
        self.assertEqual(self.session.files[A], "suma=100\r\ntotal=333\r\n")

    def test_merge_by_original_offset_not_new_text(self):
        self.pair.return_value = [
            result(A, "suma=1", "total=2"),
            result(A, "total=2", "total=7"),
        ]
        self.cmd(SAME)
        self.assertEqual(self.session.files[A], "total=2\r\ntotal=7\r\n")

    def test_identical_replacements_once(self):
        self.pair.return_value = [self.left, self.left]
        self.cmd(SAME)
        self.assertEqual(self.session.files[A], "suma=10\r\ntotal=2\r\n")
        self.assertIn("Identical", self.out.getvalue())

    def test_conflict_including_same_line_different_columns(self):
        for first, second in [
            (self.left, result(A, "1", "5")),
            (result(A, "suma", "x"), result(A, "1", "5")),
            (result(A, "suma=1\n", "z"), result(A, "2", "5")),
        ]:
            self.pair.return_value = [first, second]
            with self.assertRaisesRegex(ValueError, "[Cc]onflict"):
                self.cmd(SAME)
            self.assertFalse(self.session.pending())
            self.assertFalse(self.session.store.sessions())
        self.assertIn("Agent B", self.out.getvalue())

    def test_decline_before_scan_or_network(self):
        self.confirm.return_value = ""
        with patch.object(pe, "snapshot") as scan:
            self.cmd(CMD)
            scan.assert_not_called()
        self.budget.assert_not_called()
        self.catalog.assert_not_called()
        self.pair.assert_not_called()

    def test_plan_cloud_pending_forbidden(self):
        self.session.mode = "plan"
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.session.mode = "isolated"
        for model in (Model("OpenAI", "x"), Model("Ollama", "abc:cloud")):
            self.session.model = model
            with self.assertRaises(ValueError):
                self.cmd(CMD)
        self.session.model = Model()
        self.session.files[A] = "anterior"
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.assertEqual(self.session.files[A], "anterior")
        self.confirm.assert_not_called()
        self.pair.assert_not_called()

    def test_invalid_tasks_do_not_contact_server(self):
        for cmd in (
            "/parallel a",
            CMD.replace(A, "../otro.py"),
            CMD.replace(A, "AGENTS.md"),
            CMD.replace(B, "test_b.py"),
            CMD.replace(B, A.upper()),
            CMD.replace("ajustar tarifa", "password=demo"),
            CMD.replace("ajustar suma", "x" * 501),
        ):
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                self.cmd(cmd)
        self.confirm.assert_not_called()
        self.catalog.assert_not_called()
        self.pair.assert_not_called()

    def test_symlink_secret_oversize_excluded(self):
        self.b.unlink()
        self.b.symlink_to(self.a)
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.b.unlink()
        for value in ("password=demo", "x" * 8001, "   "):
            self.b.write_text(value)
            with self.assertRaises(ValueError):
                self.cmd(CMD)
        self.b.write_text("tarifa=3")
        (self.root / ".continuumignore").write_text(B)
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.catalog.assert_not_called()
        self.pair.assert_not_called()

    def test_no_model_or_budget(self):
        self.catalog.return_value = []
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.budget.return_value = Budget(window=50)
        with self.assertRaisesRegex(ValueError, "context"):
            self.cmd(CMD)
        self.pair.assert_not_called()

    def test_invalid_second_result_drops_both(self):
        for bad in (
            result(A, "1", "2"),
            result(B, "", "new"),
            result(B, "3", "password=abc"),
            result(B, "3", "3"),
            {"edits": []},
            {**self.right, "read": "otro.py"},
            {"edits": [{}, {}]},
            result(B, "3", "\x1b[32m"),
        ):
            self.pair.return_value = [self.left, bad]
            with self.assertRaises(ValueError):
                self.cmd(CMD)
            self.assertFalse(self.session.pending())
            self.assertFalse(self.session.history)

    def test_external_change_during_generation(self):
        def change(*args):
            self.b.write_text("manual")
            return self.left, self.right

        self.pair.side_effect = change
        with self.assertRaisesRegex(ValueError, "[Cc]onflict"):
            self.cmd(CMD)
        self.assertFalse(self.session.pending())
        self.assertEqual(self.b.read_text(), "manual")

    def test_exclusions_changed_before_send(self):
        def exclude(*args):
            (self.root / ".continuumignore").write_text(B)
            return [self.session.model.name]

        self.catalog.side_effect = exclude
        with self.assertRaises(ValueError):
            self.cmd(CMD)
        self.pair.assert_not_called()

    def test_interrupted_or_offline_no_staging(self):
        for error in (KeyboardInterrupt, pe.DeadlineReached, OSError):
            self.pair.side_effect = error
            with self.assertRaises(
                ValueError if error is pe.DeadlineReached else error
            ):
                self.cmd(CMD)
            self.assertFalse(self.session.store.sessions())
            self.assertFalse(self.session.pending())

    def test_stale_session_cannot_stage(self):
        self.session.log("user", "hola")
        self.session.save()
        other = Session(self.root)
        self.addCleanup(other.store.db.close)
        other.resume("")

        def other_save(*args):
            other.save()
            return self.left, self.right

        self.pair.side_effect = other_save
        with self.assertRaisesRegex(ValueError, "Another terminal"):
            self.cmd(CMD)
        self.assertFalse(self.session.pending())

    def test_save_failure_preserves_state(self):
        with (
            patch.object(self.session.store, "save", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            self.cmd(CMD)
        self.assertFalse(self.session.history or self.session.pending())

    def test_changed_second_file_prevents_first_write(self):
        self.cmd(CMD)
        self.b.write_text("manual")
        with self.assertRaises(ValueError):
            self.cmd("/apply")
        self.assertEqual(self.a.read_text(), "suma=1\ntotal=2\n")
        self.assertEqual(self.b.read_text(), "manual")
        self.assertEqual(len(self.session.pending()), 2)


class PrivateCopies(unittest.TestCase):
    def exercise(self, callback):
        from continuum_code.core.app import changes

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pe, "run_pair", side_effect=callback),
        ):
            root = Path(tmp).resolve()
            file = root / A
            file.write_text("value=1\n")
            try:
                return pe.isolated_edits(
                    Model(),
                    [(A, "one"), (A, "two")],
                    {A: file.read_text(), B: "private"},
                    changes,
                    root,
                )
            finally:
                self.assertEqual(file.read_text(), "value=1\n")
                self.assertFalse(self.parent.exists())

    def inspect_pair(self, model, pair):
        left, right = (task.root for name, task in pair)
        self.parent = left.parent
        self.assertNotEqual(left, right)
        for root in (left, right):
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)
            self.assertEqual(list(root.iterdir()), [root / A])
            self.assertEqual((root / A).read_bytes(), b"value=1\n")
        return [result(A, "1", x) for x in ("2", "3")]

    def test_separate_trees_on_same_file(self):
        self.assertEqual(
            [e.proposed for e in self.exercise(self.inspect_pair)],
            ["value=2\n", "value=3\n"],
        )

    def test_corrupt_and_interrupted_trees_always_discarded(self):
        def mutate(model, pair):
            results = self.inspect_pair(model, pair)
            (pair[0][1].root / A).write_text("changed")
            return results

        def cancel(model, pair):
            self.inspect_pair(model, pair)
            raise KeyboardInterrupt

        for fn, error in ((mutate, ValueError), (cancel, KeyboardInterrupt)):
            with self.assertRaises(error):
                self.exercise(fn)
