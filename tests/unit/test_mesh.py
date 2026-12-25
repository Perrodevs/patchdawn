"""Project Mesh with synthetic catalogs, pipes and virtual time. No child or socket."""

import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from continuum_code.agents import fleet_machines as mesh
from continuum_code.agents import fleet_queue as queue
from continuum_code.agents import fleet_workers as workers
from continuum_code.core import app, checkup
from continuum_code.integrations.nodes import node_registry, node_transport
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model


class Mesh(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, HOME=str(base), CONTINUUM_HOME=str(base / "state"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.root = base / "project"
        (self.root / "src").mkdir(parents=True)
        self.file = self.root / "src/code.py"
        self.file.write_text("count = 1\n")
        (self.root / "other.py").write_text("hidden = 9\n")
        self.s = self.session()
        self.store = self.s.store
        self.yes = self.enterContext(patch.object(app, "yes", return_value=True))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.enterContext(
            patch.object(
                node_transport._Request,
                "wait",
                side_effect=AssertionError("Unexpected HTTP"),
            )
        )
        self.catalog = self.enterContext(
            patch.object(node_transport, "models", return_value=["tiny"])
        )
        self.stop = self.enterContext(
            patch.object(node_transport, "cancel_job", return_value=True)
        )
        self.enterContext(patch.object(workers, "_launch", side_effect=self.launch))
        self.wait = self.enterContext(
            patch.object(
                workers, "wait", side_effect=lambda pending, timeout: list(pending)
            )
        )
        self.read_pipe = workers._receive
        self.receive = self.enterContext(
            patch.object(
                workers, "_receive", return_value={"reply": "Check negative inputs."}
            )
        )
        self.history = []
        self.running = set()
        self.now = 0
        clock = Mock(wraps=time)
        clock.monotonic.side_effect = lambda: self.now
        self.enterContext(patch.object(workers, "time", clock))
        self.enterContext(patch.object(mesh, "time", clock))

    def session(self):
        session = app.Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, text):
        start = self.out.tell()
        self.s.command("/fleet " + text)
        return self.out.getvalue()[start:]

    def machine(self, name="alpha", scope="src", timeout=5, base=None):
        node = node_registry.Node(
            name, base or "https://" + name + ".test/v1", timeout=timeout
        )
        node_registry.register(self.store.db, node)
        self.s.model = Model(
            "node:" + name, "tiny", node_registry.get(self.store.db, name)
        )
        if scope:
            self.cmd("allow " + scope)
        return self.s.model.node

    def add(self, count=1):
        for _ in range(count):
            self.cmd("add reviewer | src/code.py | Review boundary")

    def launch(self, stack, request, output, meter):
        number, model, messages, _, attempt = request
        self.assertNotIn(number, self.running)
        self.running.add(number)
        stack.callback(self.running.remove, number)
        self.history.append((number, model.node.name, attempt, messages))
        return attempt, (number, Mock())

    def states(self):
        return [(j.state, j.reply) for j in queue.jobs(self.store)]

    def test_fifty_jobs_two_nodes_and_real_command_limits(self):
        self.machine("alpha")
        self.machine("beta")
        self.s.preferences.layers["project"]["model_calls"] = 20
        self.add(50)
        with self.assertRaisesRegex(ValueError, "full"):
            self.add()
        for count in (20, 40, 50):
            self.cmd("share")
            self.assertEqual(len(self.history), count)
            self.assertEqual(sum(state == "done" for state, _ in self.states()), count)
            self.assertFalse(self.running)
        self.assertEqual(sorted(n for n, *_ in self.history), list(range(1, 51)))
        self.assertEqual(len({a for _, _, a, _ in self.history}), 50)
        self.assertEqual({name for _, name, *_ in self.history}, {"alpha", "beta"})
        self.assertTrue(all(text for _, text in self.states()))
        self.assertEqual(self.cmd("data").count("answered"), 50)

    def test_disconnection_fails_over_at_most_once(self):
        for name in ("a", "b", "c"):
            self.machine(name)
        self.add()
        self.receive.side_effect = [{"error": "disconnect"}, {"error": "disconnect"}]
        self.cmd("share")
        self.assertEqual([name for _, name, *_ in self.history], ["a", "b"])
        self.assertEqual(self.states(), [("failed", "")])
        self.assertEqual(self.cmd("data").count("no answer"), 2)
        self.receive.side_effect = None
        self.cmd("share")
        self.assertEqual(self.states()[0][0], "done")
        self.assertEqual(len(self.history), 3)

    def test_timeout_beats_ready_pipe_and_does_not_starve_other_jobs(self):
        slow = self.machine("a", timeout=1)
        self.machine("b")
        self.add(2)

        def advance(pending, timeout):
            self.now += 1
            return pending

        self.wait.side_effect = advance
        self.cmd("share")
        self.assertEqual(
            [(i, name) for i, name, *_ in self.history], [(1, "a"), (2, "b"), (1, "b")]
        )
        self.stop.assert_called_once_with(slow, self.history[0][2])
        self.assertEqual(self.receive.call_count, 2)
        self.assertEqual([s for s, _ in self.states()], ["done", "done"])
        self.assertIn("stop acknowledged", self.cmd("log 1"))

    def test_dead_pipe_reassigns_once_after_the_first_worker_is_closed(self):
        self.machine("a")
        self.machine("b")
        self.add()

        def disconnect(_, meter, record):
            if len(self.history) == 1:
                pipe = Mock()
                pipe.recv_bytes.side_effect = EOFError
                return self.read_pipe(pipe, meter, record)
            return {"reply": "A valid fallback"}

        self.receive.side_effect = disconnect
        self.cmd("share")
        self.assertEqual(self.states(), [("done", "A valid fallback")])
        self.assertEqual([name for _, name, *_ in self.history], ["a", "b"])
        self.assertEqual(self.cmd("log 1").count("done"), 1)

    def test_each_machine_keeps_the_time_that_it_was_given(self):
        self.machine("a", timeout=90)
        self.machine("b", timeout=600)
        self.add()

        def advance(pending, timeout):
            self.assertLessEqual(timeout, 0.25)
            self.now += 30
            return []

        self.wait.side_effect = advance
        self.cmd("share")
        self.assertEqual(self.now, 90 + 600)
        self.assertEqual([name for _, name, *_ in self.history], ["a", "b"])
        self.assertEqual(self.states(), [("failed", "")])
        self.assertEqual(self.stop.call_count, 2)
        self.receive.assert_not_called()

    def test_late_attempt_cannot_finish_its_replacement(self):
        self.machine("a")
        self.machine("b")
        self.add()

        def out_of_order(pull, cancelled, before_launch):
            (first,) = pull()
            yield first[0], {"error": "lost"}, first[4]
            (second,) = pull()
            yield first[0], {"reply": "stale"}, first[4]
            yield second[0], {"reply": "fresh"}, second[4]
            yield second[0], {"reply": "duplicate"}, second[4]

        with patch.object(workers, "stream", side_effect=out_of_order):
            self.cmd("share")
        self.assertEqual(self.states(), [("done", "fresh")])
        self.assertEqual(self.cmd("log").count("late answer ignored"), 2)

    def test_cancel_from_other_terminal_beats_answer_and_cancels_dependents(self):
        node = self.machine()
        other = self.session()
        self.add()
        self.cmd("add reviewer | src/code.py | Check again | 1")

        def cancel(pending, timeout):
            self.assertLessEqual(timeout, 0.25)
            other.command("/fleet cancel 1")
            return pending

        self.wait.side_effect = cancel
        self.assertIn("0/2 done", self.cmd("share"))
        self.assertEqual(self.states(), [("cancelled", "")] * 2)
        self.receive.assert_not_called()
        self.stop.assert_called_once_with(node, self.history[0][2])
        self.assertIn("stop requested", self.cmd("log 1"))
        self.assertFalse(queue.stopped(self.store))

    def test_interruption_stops_every_attempt_without_inventing_ack(self):
        self.machine("a")
        self.machine("b")
        self.add(2)
        self.wait.side_effect = KeyboardInterrupt
        self.stop.side_effect = [False, ValueError("unavailable")]
        with self.assertRaises(KeyboardInterrupt):
            self.cmd("share")
        self.assertEqual(self.stop.call_count, 2)
        self.assertEqual(self.states(), [("failed", "")] * 2)
        self.assertEqual(self.cmd("log").count("stop unconfirmed"), 2)
        self.assertFalse(self.running)

    def test_malformed_replies_and_unsolicited_actions_never_count_as_answers(self):
        self.machine()
        self.add()
        for result in (
            None,
            [],
            {},
            {"reply": True},
            {"reply": " "},
            {"reply": "ok", "read": "other.py"},
            {"reply": "ok", "action": "write"},
            {"reply": "ok", "edits": [{}]},
        ):
            with self.subTest(result=result):
                self.receive.return_value = result
                self.cmd("share")
                self.assertEqual(self.states(), [("failed", "")])
        self.assertNotIn("answered", self.cmd("data"))
        self.assertIn("rejected", self.cmd("log"))
        self.assertEqual(self.file.read_text(), "count = 1\n")
        self.assertFalse(self.s.pending())

    def test_manual_change_during_work_prevents_success(self):
        self.machine()
        self.cmd("add developer | src/code.py | Add two")

        def edit(*_):
            self.file.write_text("manual = 3\n")
            return {
                "reply": "Added two.",
                "edits": [
                    {"file": "src/code.py", "before": "count = 1", "after": "count = 3"}
                ],
            }

        self.receive.side_effect = edit
        self.cmd("share")
        self.assertEqual(self.states(), [("failed", "")])
        self.assertEqual(self.file.read_text(), "manual = 3\n")
        self.assertFalse(self.s.pending())

    def test_identity_change_even_at_same_url_invalidates_permission_before_contact(
        self,
    ):
        node = self.machine()
        self.add()
        node_registry.remove(self.store.db, node.name)
        node_registry.register(self.store.db, node)
        self.cmd("heartbeat")
        with self.assertRaisesRegex(ValueError, "No machine answered"):
            self.cmd("share")
        self.assertIn("expired", self.cmd("machines"))
        self.catalog.assert_not_called()
        self.assertFalse(self.history)
        self.assertEqual(self.states(), [("queued", "")])

    def test_one_answer_renews_every_expired_permission(self):
        """The same machine and files come back, and nothing else does."""
        nodes = [self.machine("alpha"), self.machine("beta", "other.py")]
        self.add()
        for node in nodes:
            node_registry.remove(self.store.db, node.name)
            node_registry.register(self.store.db, node)
        self.yes.return_value = False
        self.assertIn("Files · src", self.cmd("allow"))
        self.assertEqual(len(mesh.outdated(self.s)), 2)
        self.yes.return_value = True
        self.yes.reset_mock()
        self.assertIn("Renewed · alpha, beta", self.cmd("allow"))
        self.yes.assert_called_once()
        self.assertEqual(mesh.outdated(self.s), [])
        paths = {k: v[1] for k, v in mesh.allowed(self.store).items()}
        self.assertEqual(paths, {"alpha": ("src",), "beta": ("other.py",)})
        with self.assertRaisesRegex(ValueError, "Name the files or folders"):
            self.cmd("allow")
        self.catalog.assert_not_called()
        self.cmd("share")
        self.assertEqual(self.states()[0][0], "done")

    def test_a_changed_machine_is_explained_and_never_renewed(self):
        node = self.machine()
        node_registry.remove(self.store.db, node.name)
        node_registry.register(self.store.db, replace(node, url="https://evil.test/v1"))
        text = self.cmd("allow")
        self.assertIn("Node registration changed.", text)
        self.assertIn("/nodes connect alpha", text)
        self.assertNotIn("Renewed", text)
        self.assertEqual(len(mesh.outdated(self.s)), 1)
        self.assertIn("Receives no jobs", self.cmd("machines"))

    def test_an_old_permission_over_plain_http_says_what_to_do(self):
        """A permission saved by an older version, before HTTP was refused."""
        node = self.machine("lan", scope="", base="http://192.168.1.50:1234/v1")
        model = json.dumps(asdict(self.s.model))
        queue.ensure_machines(self.store.db)
        with self.store.db as db:
            db.execute(
                "INSERT INTO fleet_machines VALUES(?,?,?,?)",
                (self.store.key, node.name, model, '["src"]'),
            )
        for text in (self.cmd("allow"), self.cmd("machines")):
            self.assertIn("https://", text)
            self.assertIn("SSH tunnel", text)
        self.assertEqual(len(mesh.outdated(self.s)), 1)
        finding = checkup.connected(self.s)
        self.assertEqual(finding.mark, checkup.LOOK)
        self.assertIn("lan", finding.text)
        self.assertIn("/fleet allow", finding.fix)

    def test_changed_node_after_heartbeat_gets_no_payload(self):
        node = self.machine()
        self.add()

        def replace(_):
            node_registry.remove(self.store.db, node.name)
            self.machine(node.name, scope=None, base="https://other.test/v1")
            return ["tiny"]

        self.catalog.side_effect = replace
        with self.assertRaisesRegex(ValueError, "No machine answered"):
            self.cmd("share")
        self.assertFalse(self.history)
        self.stop.assert_not_called()

    def test_changed_after_pick_before_worker_start_sends_nothing(self):
        node = self.machine()
        self.add()
        original = mesh._Share.before_launch

        def change(run, request):
            node_registry.remove(self.store.db, node.name)
            node_registry.register(self.store.db, node)
            return original(run, request)

        with patch.object(mesh._Share, "before_launch", change):
            self.cmd("share")
        self.assertFalse(self.history)
        self.assertIn("not sent", self.cmd("data"))
        self.assertEqual(self.states(), [("failed", "")])
        self.stop.assert_not_called()

    def test_blocked_jobs_do_not_leave_the_others_waiting(self):
        """Three are blocked in a row, which says nothing about the machine."""
        self.machine()
        self.add(5)
        original = mesh._Share.before_launch

        def block(run, request):
            if request[0] <= 3:
                raise ValueError("Cancelled before launch.")
            return original(run, request)

        with patch.object(mesh._Share, "before_launch", block):
            said = self.cmd("share")
        self.assertEqual([number for number, *_ in self.history], [4, 5])
        self.assertEqual([s for s, _ in self.states()], ["failed"] * 3 + ["done"] * 2)
        self.assertNotIn("set aside", said)

    def test_direct_interruption_relays_opaque_id(self):
        node = self.machine()
        self.add()
        self.wait.side_effect = KeyboardInterrupt
        with (
            patch(
                "continuum_code.core.telemetry.hardware",
                return_value=(None, None, None),
            ),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.cmd("run")
        self.stop.assert_called_once_with(node, self.history[0][2])
        self.assertEqual(self.states(), [("failed", "")])

    def test_recovery_honors_stop_after_coordinator_exit(self):
        self.machine()
        self.add()
        with queue.lock(self.store):
            job = queue.start(self.store, 1)
            queue.sent(self.store, job, [], [job.path], shared=True)
            queue.request_stop(self.store, 1)
        with queue.lock(self.store):
            self.assertEqual(self.states(), [("cancelled", "")])
            self.assertFalse(queue.stopped(self.store))
        self.assertIn("interrupted", self.cmd("data"))

    def test_rewritten_permission_cannot_expand_access(self):
        self.machine()
        self.add()
        with self.store.db as db:
            db.execute(
                "UPDATE fleet_machines SET paths='[\".\"]' WHERE machine='alpha'"
            )
        with self.assertRaisesRegex(ValueError, "No machine answered"):
            self.cmd("share")
        self.assertFalse(self.history)
        self.catalog.assert_not_called()

    def test_removed_node_gets_no_stop_or_result_acceptance(self):
        node = self.machine()
        self.add()

        def remove(*_):
            node_registry.remove(self.store.db, node.name)
            return {"reply": "Accept this answer."}

        self.receive.side_effect = remove
        self.cmd("share")
        self.assertEqual(self.states(), [("failed", "")])
        self.stop.assert_not_called()

    def test_transport_unknown_node_and_bad_paths_fail_closed(self):
        self.machine("a", None, base="http://10.0.0.1/v1")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            self.cmd("allow src")
        self.machine("b", None, base="http://127.0.0.1:1234/v1")
        for name in ("/", "/src", "src//", "../src"):
            with self.assertRaises(ValueError):
                self.cmd("allow " + name)
        self.cmd("allow src")
        self.cmd("deny b")
        with self.assertRaises(ValueError):
            self.cmd("heartbeat b")
        self.catalog.assert_not_called()

    def test_heartbeat_visibility_and_observed_speed(self):
        self.machine("a")
        self.machine("b")
        self.add()
        self.yes.return_value = False
        self.cmd("heartbeat")
        self.catalog.assert_not_called()
        self.yes.return_value = True

        def observe(node):
            self.now += 2 if node.name == "a" else 0.25
            return ["tiny"]

        self.catalog.side_effect = observe
        self.cmd("heartbeat b")
        self.assertIn("250 ms", self.cmd("machines"))
        self.assertEqual(self.catalog.call_count, 1)
        self.cmd("share")
        self.assertEqual(self.history[0][1], "b")
        self.assertNotIn(self.history[0][2], self.cmd("log"))
        self.assertNotIn("Review boundary", self.cmd("log"))
        self.assertNotIn("count =", self.cmd("data"))

    def test_preference_for_one_worker_and_failed_heartbeat(self):
        self.machine("a")
        self.machine("b")
        self.s.preferences.layers["project"]["workers"] = "single"
        self.add(4)
        self.catalog.side_effect = [ValueError("missing"), ["tiny"]]
        self.cmd("share")
        self.assertIn("unavailable", self.cmd("machines"))
        self.assertEqual([node for _, node, *_ in self.history], ["b"] * 4)
        self.catalog.side_effect = None
        self.add(2)
        self.cmd("share")
        self.assertTrue(
            all(len(args.args[0]) == 1 for args in self.wait.call_args_list)
        )

    def test_permissions_follow_dependencies_across_three_jobs(self):
        self.machine("a", "src")
        self.machine("b", ".")
        self.cmd("add reviewer | other.py | Check private file")
        self.cmd("add reviewer | src/code.py | Compare | 1")
        self.cmd("add reviewer | src/code.py | Review | 2")
        self.cmd("share")
        self.assertEqual([name for _, name, *_ in self.history], ["b"] * 3)
        self.assertEqual(self.cmd("data b").count("other.py"), 3)


class CancellationProtocol(unittest.TestCase):
    def test_only_exact_receipt_counts(self):
        node = node_registry.parse(
            "alpha https://alpha.test/v1 key=CONTINUUM_NODE_MESH"
        )
        token = "a" * 32

        def fake(request):
            self.assertEqual(request.post_path, "/continuum/cancel")
            self.assertEqual(json.loads(request.body), {"id": token})
            self.assertIsNone(request.attempt)
            self.assertLessEqual(request.remaining(), 2)
            response = Mock(length=0, headers=Message())
            response.headers["Content-Type"] = "application/json"
            response.read.return_value = payload
            return request.parse(response)

        with patch.object(node_transport._Request, "wait", fake):
            for obj, expected in (
                ({"cancelled": True, "id": token}, True),
                ({"cancelled": 1, "id": token}, False),
                ({"cancelled": True, "id": "wrong"}, False),
                ({}, False),
            ):
                payload = json.dumps(obj).encode()
                self.assertIs(node_transport.cancel_job(node, token), expected)
            for payload in (b'{"id":"a","id":"b"}', b" " * 1025):
                with self.assertRaises(ValueError):
                    node_transport.cancel_job(node, token)
            with self.assertRaises(ValueError):
                node_transport.cancel_job(node, "malformed")
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                node_transport.cancel_job(
                    node_registry.parse("plain http://192.168.1.2"), token
                )

    def test_attempt_header_is_bound_to_chat_not_follow_up_requests(self):
        node = node_registry.parse("alpha https://alpha.test/v1")
        token = "b" * 32
        value = node_transport.fleet_id.set(token)
        try:
            request = node_transport._Request(node, b"{}", lambda r: True)
        finally:
            node_transport.fleet_id.reset(value)
        connection = MagicMock()
        response = connection.getresponse.return_value
        response.status = 200
        response.will_close = True
        response.headers = Message()
        response.headers["Content-Length"] = "2"
        with patch.object(request, "connect", return_value=connection):
            request.run()
        self.assertIs(request.result, True)
        method, path, _, headers = connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["X-PatchDawn-Request-Id"], token)
        self.assertIsNone(node_transport._Request(node, b"{}", lambda r: True).attempt)
