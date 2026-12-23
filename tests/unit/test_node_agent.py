"""Exercise the optional metrics endpoint only on numeric loopback."""

import json
import os
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

from continuum_code.integrations.nodes import node_agent
from tests.unit import test_node_transport as fixture


def snapshot(**fields):
    return json.dumps({"version": 1, "timestamp": time.time(), **fields}).encode()


class NodeAgent(unittest.TestCase):
    setUp = fixture.NodeTransport.setUp

    def test_authenticated_get_at_registered_prefix(self):
        node = replace(self.node, url=self.node.url + "/studio/")
        self.server.reply = (
            200,
            snapshot(
                ram_used_mib=512,
                ram_total_mib=1024,
                storage_used_mib=200,
                storage_total_mib=800,
                cpu_percent=17.2,
                gpu_percent=100,
                cpu_temp_c=55,
                gpu_temp_c=60.1,
                active_requests=0,
            ),
        )
        self.assertEqual(
            node_agent.sample(node),
            [
                "RAM · 512 / 1024 MiB used",
                "Storage · 200 / 800 MiB used",
                "CPU · 17.2%",
                "GPU · 100.0%",
                "CPU temperature · 55.0 °C",
                "GPU temperature · 60.1 °C",
                "Active requests · 0",
            ],
        )
        [(_, method, path, headers, body)] = self.server.requests
        self.assertEqual(
            (method, path, body), ("GET", "/v1/studio/continuum/metrics", b"")
        )
        self.assertEqual(headers["Authorization"], "Bearer " + fixture.TOKEN)

    def test_no_profile_estimates_or_cached_values(self):
        node = replace(self.node, ram=16000)
        self.server.reply = 200, snapshot(cpu_percent=0)
        self.assertEqual(node_agent.sample(node), ["CPU · 0.0%"])
        self.server.reply = 200, snapshot(active_requests=3)
        self.assertEqual(node_agent.sample(node), ["Active requests · 3"])
        self.assertEqual(len(self.server.requests), 2)

    def test_bad_samples_fail_as_a_whole(self):
        bad = [
            snapshot(),
            b"[]",
            b"\xff",
            snapshot(cpu_percent=1)[:-1] + b',"cpu_percent":2}',
            snapshot(unknown=fixture.TOKEN),
        ]
        for fields in (
            {"version": True},
            {"version": 2},
            {"timestamp": "now"},
            {"timestamp": time.time() - 61},
            {"timestamp": time.time() + 120},
            {"cpu_percent": -1},
            {"cpu_percent": True},
            {"gpu_percent": 101},
            {"gpu_percent": float("nan")},
            {"cpu_temp_c": 201},
            {"gpu_temp_c": float("inf")},
            {"ram_used_mib": 12},
            {"ram_used_mib": 4, "ram_total_mib": 3},
            {"storage_used_mib": 0, "storage_total_mib": 0},
            {"storage_used_mib": 2.2, "storage_total_mib": 4},
            {"active_requests": -1},
            {"active_requests": "0"},
            {"active_requests": None},
            {"extra": fixture.TOKEN},
        ):
            bad.append(snapshot(**{"cpu_percent": 10, **fields}))
        for data in bad:
            self.server.reply = 200, data
            with (
                self.subTest(data=data),
                self.assertRaisesRegex(ValueError, "Invalid or stale") as err,
            ):
                node_agent.sample(self.node)
            self.assertNotIn(fixture.TOKEN, str(err.exception))

    def test_no_redirect_or_oversized_or_non_json_response(self):
        class RedirectHandler(fixture.Handler):
            def end_headers(self):
                if self.server.reply[0] == 302:
                    self.send_header("Location", "/unexpected")
                super().end_headers()

        self.server.RequestHandlerClass = RedirectHandler
        for status, mime, data in (
            (302, "application/json", fixture.TOKEN.encode()),
            (404, "application/json", fixture.TOKEN.encode()),
            (200, "text/plain", snapshot(cpu_percent=2)),
            (200, "application/json", snapshot(cpu_percent=2).ljust(8193)),
        ):
            self.server.reply = status, data
            self.server.media_type = mime
            count = len(self.server.requests)
            with self.assertRaises(ValueError) as err:
                node_agent.sample(self.node)
            self.assertNotIn(fixture.TOKEN, str(err.exception))
            self.assertEqual(len(self.server.requests), count + 1)

    def test_invalid_auth_or_base_fails_before_network(self):
        with patch.dict(os.environ, {self.node.key: ""}), self.assertRaises(ValueError):
            node_agent.sample(self.node)
        with self.assertRaises(ValueError):
            node_agent.sample(replace(self.node, url=self.node.url + "/../other"))
        self.assertFalse(self.server.requests)

    def test_deadline(self):
        self.server.stall = True
        self.server.reply = 200, None
        with self.assertRaisesRegex(ValueError, "timed out"):
            node_agent.sample(replace(self.node, timeout=1))
        self.assertTrue(self.server.disconnected.wait(1))
