"""Spawn real workers against ephemeral loopback nodes."""

import json
import multiprocessing
import os
import threading
import unittest
from contextlib import closing
from pathlib import Path
from socketserver import ThreadingTCPServer
from unittest.mock import patch

from continuum_code.agents import fleet_workers
from continuum_code.core import task_resources, usage
from continuum_code.integrations.nodes.node_registry import parse
from continuum_code.models.providers import Model
from tests.unit.test_node_transport import Handler


def _where(*args):
    def inspect(*args, **kwargs):
        return {"reply": os.getcwd(), "files": os.listdir(), "pid": os.getpid()}

    with patch("continuum_code.models.providers.ask", inspect):
        fleet_workers._worker(*args)


class FleetWorkers(unittest.TestCase):
    def setUp(self):
        self.children = set(multiprocessing.active_children())
        self.meter = task_resources.Meter(2, 190, 10, 0)
        token = task_resources.current.set(self.meter)
        self.addCleanup(task_resources.current.reset, token)

    def tearDown(self):
        self.assertEqual(set(multiprocessing.active_children()), self.children)

    def node(self, job, reply=None, *, path=None, status=200):
        server = self.enterContext(ThreadingTCPServer(("127.0.0.1", 0), Handler))
        server.received = threading.Event()
        server.disconnected = threading.Event()
        server.requests = []
        server.media_type = "application/json"
        server.stall = reply is None
        choice = {"finish_reason": "stop", "message": {"content": json.dumps(reply)}}
        data = {
            "choices": [choice],
            "usage": {"prompt_tokens": job, "completion_tokens": 7},
        }
        server.reply = status, None if server.stall else json.dumps(data).encode()
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        node = parse(f"n{job} http://127.0.0.1:{server.server_address[1]} stream=off")
        model = Model("node:" + node.name, "alpha", node)
        return server, (job, model, [{"role": "user", "content": str(job)}], path)

    def test_review_and_edit_isolated_and_accounted(self):
        review, left = self.node(12, {"reply": "checked", "_usage": [[99]]})
        edit = {"file": "a.py", "before": "x", "after": "y"}
        writer, right = self.node(48, {"reply": "fixed", "edits": [edit]}, path="a.py")
        with usage.capture() as counts:
            results = dict(fleet_workers.run([left, right]))
        self.assertEqual(results[12], {"reply": "checked"})
        self.assertEqual(results[48]["edits"], [edit])
        for server, request in [(review, left), (writer, right)]:
            [(_, method, path, _, payload)] = server.requests
            self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
            body = json.loads(payload)
            self.assertEqual(body["messages"], request[2])
            self.assertEqual(body["max_tokens"], self.meter.output)
            self.assertNotIn("tools", body)
            props = body["response_format"]["json_schema"]["schema"]["properties"]
            if request[3]:
                self.assertEqual(
                    props["edits"]["items"]["properties"]["file"]["enum"], ["a.py"]
                )
            else:
                self.assertEqual(list(props), ["reply"])
        self.assertEqual(self.meter.used, 2)
        self.assertEqual(len(self.meter.latencies), 2)
        self.assertCountEqual(counts, [[12, 7, None, 0], [48, 7, None, 0]])

    def test_child_directories_are_empty_unique_and_removed(self):
        requests = [(i, Model(), [], None) for i in (1, 2)]
        with patch.object(fleet_workers, "_worker", _where):
            results = dict(fleet_workers.run(requests))
        self.assertNotEqual(results[1]["pid"], results[2]["pid"])
        self.assertNotEqual(results[1]["reply"], results[2]["reply"])
        for result in results.values():
            self.assertNotEqual(result["pid"], os.getpid())
            self.assertFalse(result["files"])
            self.assertFalse(Path(result["reply"]).exists())

    def test_second_arrives_first_and_close_disconnects_first(self):
        server, slow = self.node(1)
        _, fast = self.node(2, {"reply": "ready"})
        with closing(fleet_workers.run([slow, fast])) as results:
            self.assertEqual(next(results), (2, {"reply": "ready"}))
            self.assertTrue(server.received.wait(2))
        self.assertTrue(server.disconnected.wait(2))

    def test_ctrl_c_interrupts_both_connections(self):
        a, left = self.node(1)
        b, right = self.node(2)

        def interrupt(*args, **kwargs):
            self.assertTrue(a.received.wait(2) and b.received.wait(2))
            raise KeyboardInterrupt

        with (
            patch.object(fleet_workers, "wait", interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            list(fleet_workers.run([left, right]))
        self.assertTrue(a.disconnected.wait(2) and b.disconnected.wait(2))

    def test_timeout_reaps_workers(self):
        _, left = self.node(1)
        _, right = self.node(2)
        with (
            patch.object(fleet_workers, "SECONDS", 0.3),
            self.assertRaisesRegex(ValueError, "timed out"),
        ):
            list(fleet_workers.run([left, right]))

    def test_oversized_output_counted_but_not_forwarded(self):
        _, request = self.node(1, {"reply": "x" * fleet_workers.MAX_REPLY})
        with usage.capture() as counts:
            [(job, result)] = fleet_workers.run([request])
        self.assertEqual(job, 1)
        self.assertEqual(result, {"error": "Worker response too large."})
        self.assertEqual(counts, [[1, 7, None, 0]])

    def test_single_worker_mode_and_private_errors(self):
        self.meter.workers = 1
        _, left = self.node(1, {"reply": "private failure body"}, status=500)
        server, right = self.node(2, {"reply": "ok"})
        with closing(fleet_workers.run([left, right])) as results:
            job, result = next(results)
            self.assertEqual(job, 1)
            self.assertIn("error", result)
            self.assertNotIn("private", str(result))
            self.assertFalse(server.requests)
            self.assertEqual(next(results), (2, {"reply": "ok"}))

    def test_rejects_bad_batches_and_budget_before_spawn(self):
        jobs = [(i, Model(), [], None) for i in range(3)]
        self.meter.calls = 1
        with patch.object(multiprocessing, "get_context") as spawn:
            for batch in (
                [],
                jobs,
                [jobs[0]] * 2,
                jobs[:2],
                [(1, Model("OpenAI"), [], None)],
            ):
                with self.assertRaises(ValueError):
                    list(fleet_workers.run(batch))
            spawn.assert_not_called()
        self.assertEqual(self.meter.used, 0)
