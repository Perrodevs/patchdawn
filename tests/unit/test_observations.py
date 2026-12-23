"""Infrastructure readings without network access or persistent storage."""

import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from unittest.mock import patch

from continuum_code.integrations.nodes.node_registry import Node
from continuum_code.memory import observations
from continuum_code.models.providers import Model


class Observations(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(observations, "_stats", {}))
        self.enterContext(patch.object(observations, "_active", 0))
        self.clock = self.enterContext(patch.object(observations, "monotonic"))
        self.clock.return_value = 0
        self.model = Model()

    def tearDown(self):
        self.assertEqual(observations.active(), 0)

    def snapshot(self, node=None):
        return "\n".join(observations.lines(self.model.provider, node))

    def test_discovery_age_and_replaced_alias(self):
        a = Node("first", "http://localhost:8250")
        b = Node("second", a.url)
        c = Node("first", "http://localhost:8251")
        observations.catalog("node:first", ["aa", "bb"], 0.125, a)
        self.clock.return_value = 45
        self.assertIn("2 models · 125 ms · 45s ago", self.snapshot(a))
        self.assertIn("aa, bb", self.snapshot(a))
        for other in [b, c, None]:
            self.assertIn("unknown", self.snapshot(other))
        observations.catalog("node:first", None, 0.5, a)
        self.assertIn("failed · 500 ms", self.snapshot(a))
        self.assertNotIn("aa", self.snapshot(a))
        observations.catalog("node:first", [], 0.5, a)
        self.assertIn("0 models", self.snapshot(a))
        with observations.request(Model("node:first", "m", a)) as record:
            observations.forget(a)
            record({})
        self.assertIn("unknown", self.snapshot(a))
        self.assertNotIn("1 succeeded", self.snapshot(a))

    def test_no_private_payloads_or_unbounded_names(self):
        secret = "dummy-value-for-test"
        node = Node("abc", "http://localhost:1234")
        with patch.dict(os.environ, CONTINUUM_NODE_TEST=secret):
            names = [secret, node.url, "bad\nline", "x" * 95] + ["id"] * 4 + ["ninth"]
            observations.catalog("node:abc", names, 0.1, node)
        model = Model("node:abc", "private-name", node)
        with observations.request(model) as record:
            record({"reply": "private-body"})
        with observations.request(model) as record:
            record({"error": "private-error"})
        with self.assertRaises(ValueError), observations.request(model):
            raise ValueError("private-exception")
        self.assertIn("x" * 79 + "…", self.snapshot(node))
        for value in ("private-", secret, "bad", "ninth", node.url, "x" * 80):
            self.assertNotIn(value, repr(observations._stats) + self.snapshot(node))

    def test_only_trust_reported_output_counts(self):
        for payload, expected in (
            ({"usage": {"completion_tokens": 12}}, "6.0"),
            ({"usage": {"output_tokens": 10}}, "5.0"),
            ({"eval_count": 6}, "3.0"),
            ({"eval_count": 0}, "0.0"),
            ({"usage": {"prompt_tokens": 99}}, "unknown"),
            ({"usage": [7]}, "unknown"),
            ({"eval_count": True}, "unknown"),
            ({"eval_count": -1}, "unknown"),
            ({"eval_count": 10**10}, "unknown"),
        ):
            with (
                self.subTest(payload=payload),
                observations.request(self.model) as record,
            ):
                self.clock.return_value += 2
                record(payload)
                self.assertIn(f"2.000 s · {expected} tokens/s", self.snapshot())
        with observations.request(self.model) as record:
            record({"eval_count": 7})
            self.assertIn("unknown tokens/s", self.snapshot())

    def test_worker_completion_order_and_cancellation(self):
        with ExitStack() as stack:
            stack.enter_context(observations.request(self.model))
            record = stack.enter_context(observations.request(self.model))
            self.assertEqual(observations.active(), 2)
            self.clock.return_value = 4
            record({"eval_count": 30}, generated=8)
            self.assertEqual(observations.active(), 1)
            self.assertIn("2.0 tokens/s", self.snapshot())
        with self.assertRaises(KeyboardInterrupt), observations.request(self.model):
            raise KeyboardInterrupt
        with observations.request(self.model) as record:
            self.clock.return_value = 5
            record({"eval_count": 30}, generated=None)
            self.assertIn("unknown tokens/s", self.snapshot())
        with observations.request(self.model) as record:
            record({"error": "blocked"})
        with self.assertRaises(TimeoutError), observations.request(self.model):
            raise TimeoutError
        self.assertIn(
            "0 active · 2 succeeded · 2 failed · 2 cancelled", self.snapshot()
        )

    def test_concurrent_requests_preserved_under_catalog_churn(self):
        barrier = threading.Barrier(5)

        def run():
            with observations.request(self.model) as record:
                barrier.wait(timeout=5)
                barrier.wait(timeout=5)
                record({})

        with patch.object(observations, "_LIMIT", 2), ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(run) for _ in range(4)]
            barrier.wait(timeout=5)
            for n in range(100):
                observations.catalog(str(n), [], 1)
            self.assertEqual(len(observations._stats), 2)
            self.assertEqual(observations.active(), 4)
            self.assertIn("4 active", self.snapshot())
            barrier.wait(timeout=5)
            for job in jobs:
                job.result()
        self.assertIn("0 active · 4 succeeded", self.snapshot())
