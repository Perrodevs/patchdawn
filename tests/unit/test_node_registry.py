"""Node policy and persistence. No DNS, sockets or real user state."""

import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import FrozenInstanceError, asdict, replace
from pathlib import Path
from unittest.mock import patch

from continuum_code.integrations.nodes import node_registry as registry
from continuum_code.memory.storage import Store


class NodeProfiles(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.node = registry.parse("desk http://192.168.1.14:8080")

    def test_defaults_and_custom_path(self):
        self.assertEqual(
            self.node, registry.Node("desk", "http://192.168.1.14:8080/v1")
        )
        item = registry.parse(
            "ps4 HTTPS://Inference.Example:8443/proxy/v2/ timeout=180 key=CONTINUUM_NODE_GAME tools=on stream=off context=4096 reasoning=on cost=0.55 ram=2048"
        )
        self.assertEqual(
            item,
            registry.Node(
                "ps4",
                "https://inference.example:8443/proxy/v2",
                180,
                "CONTINUUM_NODE_GAME",
                False,
                True,
                4096,
                True,
                0.55,
                2048,
            ),
        )
        with self.assertRaises(FrozenInstanceError):
            item.timeout = 99

    def test_local_lan_and_overlay(self):
        for value in (
            "localhost",
            "my-dev-kit",
            "ps4.local",
            "home.mesh.ts.net",
            "100.105.102.90",
            "[::1]",
            "[fd7a:115c:a1e0::1]",
        ):
            with self.subTest(value=value):
                url = "http://" + value + ":8000/v1"
                self.assertEqual(registry.parse("test " + url).url, url)
        for value in (
            "10.0.0.1",
            "172.31.255.254",
            "192.168.1.1",
            "::ffff:127.0.0.1",
            "100.64.0.1",
            "fd00::1",
        ):
            self.assertTrue(registry.private_address(value))
        for value in (
            "0.0.0.0",
            "169.254.169.254",
            "172.32.0.1",
            "203.0.113.10",
            "100.128.0.1",
            "::",
            "::ffff:1.1.1.1",
            "fe80::1",
            "not-an-ip",
        ):
            self.assertFalse(registry.private_address(value))

    def test_authentication(self):
        for url in ("http://127.0.0.1:1234", "http://[::1]", "https://my.example"):
            registry.parse(f"test {url} key=CONTINUUM_NODE_API")
        for url in (
            "http://localhost",
            "http://192.168.1.5",
            "http://my.local",
            "http://100.64.0.1",
        ):
            with self.assertRaises(ValueError):
                registry.parse(f"test {url} key=CONTINUUM_NODE_API")

    def test_bad_url(self):
        for url in (
            "https://",
            "http://",
            "ftp://private.local",
            "http://1.1.1.1",
            "http://example.com",
            "http://127.1",
            "http://0x7f000001",
            "https://name.local:abc",
            "https://a:",
            "https://a:65536",
            "https://a:0",
            "https://a.local/../x",
            "https://a.local/api//x",
            "https://a.local/%2e%2e",
            "https://user:secret@demo.local",
            "https://@a",
            "https://a?key=x",
            "https://a#",
            "https://a/x\r\ny",
            "https://[::1]evil",
            "https://[::1",
            "http://a\\server",
            "https://.example",
            "https://x/sk-superPrivateValue",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                registry.parse("demo " + url)

    def test_bad_options(self):
        for suffix in (
            "stream=1",
            "tools=true",
            "timeout=10 timeout=20",
            "timeout=0",
            "context=1",
            "ram=-1",
            "cost=NaN",
            "cost=-1",
            "key=OPENAI_API_KEY",
            "key=sk-privateValue",
            "custom=x",
            "key=",
        ):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                registry.parse("host https://demo.local " + suffix)
        with self.assertRaises(ValueError):
            registry.register(self.db, replace(self.node, name="bad:name"))
        self.assertEqual(registry.nodes(self.db), {})

    def test_private_store_reopen_other_project(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        other = folder / "project"
        other.mkdir()
        token = "an-environment-only-value"
        self.enterContext(
            patch.dict(
                os.environ,
                CONTINUUM_HOME=str(folder / "private"),
                CONTINUUM_NODE_X=token,
            )
        )
        item = registry.parse("desk https://node.example key=CONTINUUM_NODE_X")
        with closing(Store(folder).db) as db:
            registry.register(db, item)
            self.assertNotIn(token, str(list(db.iterdump())))
        with closing(Store(other).db) as db:
            self.assertEqual(registry.get(db, "DESK"), item)
            with self.assertRaises(ValueError):
                registry.register(db, replace(item, name="Desk"))
            self.assertEqual(registry.nodes(db), {"desk": item})
            registry.remove(db, "desk")
            with self.assertRaises(ValueError):
                registry.get(db, "desk")
            self.assertEqual(registry.nodes(db), {})

    def test_invalid_stored_data(self):
        registry.register(self.db, self.node)
        for bad in (
            {"name": "different"},
            {"timeout": True},
            {"tools": 1},
            {"cost": float("inf")},
            {"url": "http://example.com"},
            {"key": "CONTINUUM_NODE_ALIAS"},
        ):
            payload = json.dumps({**asdict(self.node), **bad})
            self.db.execute("UPDATE inference_nodes SET config=?", (payload,))
            with self.assertRaises(ValueError):
                registry.get(self.db, "desk")
        self.db.execute("UPDATE inference_nodes SET config='{'")
        with self.assertRaises(ValueError):
            registry.nodes(self.db)
        registry.remove(self.db, "desk")
        self.assertFalse(registry.nodes(self.db))
