"""Exercise external history, credential reflection and ambiguous node replies."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from unittest.mock import patch

from continuum_code.integrations.nodes import node_registry, node_transport
from continuum_code.models import providers
from continuum_code.workspace.workspace import redact
from tests.unit import test_node_transport as fixture
from tests.unit.test_node_stream import encode, message, response


class NodePrivacy(unittest.TestCase):
    setUp = fixture.NodeTransport.setUp

    def test_models_filter_reflection_and_duplicate_keys(self):
        invalid = [
            fixture.TOKEN,
            "alias/" + fixture.TOKEN,
            "Bearer hidden-value",
            "https://server.invalid/model",
            "a\u202eb",
            "a\nb",
        ]
        self.server.reply = (
            200,
            encode({"data": [{"id": name} for name in [*invalid, "good"]]}),
        )
        self.assertEqual(node_transport.models(self.node), ["good"])
        self.server.reply = 200, b'{"data":[{"id":"bad","id":"good"}]}'
        with self.assertRaises(ValueError):
            node_transport.models(self.node)

    def test_reject_duplicate_registration(self):
        raw = json.dumps(asdict(self.node))
        with self.assertRaises(ValueError):
            node_registry._decode(
                self.node.name, '{"url":"https://other.invalid",' + raw[1:]
            )

    def test_reject_ambiguous_or_truncated_catalog(self):
        for headers in (
            "Content-Length: 11\r\nContent-Length: 11",
            "Transfer-Encoding: gzip",
            "Transfer-Encoding: chunked\r\nContent-Length: 11",
            "Content-Length: +11",
            "Content-Length: 12",
        ):
            with (
                self.subTest(headers=headers),
                response(b'{"data":[]}', headers) as reply,
                self.assertRaises(ValueError),
            ):
                node_transport._framing(reply)
                node_transport._models(reply)

    def test_sensitive_and_ambiguous_replies_fail_before_use(self):
        model = providers.Model(
            "node:" + self.node.name,
            "good",
            replace(self.node, tools=False, stream=False),
        )
        for content in (
            '{"reply":"first","reply":"second","edits":[]}',
            '{"reply":"Bearer hidden-value","edits":[]}',
            json.dumps({"reply": fixture.TOKEN, "edits": []}).replace(
                "only", r"\u006fnly"
            ),
            json.dumps({"reply": "done", "edits": [{"after": fixture.TOKEN}]}),
        ):
            self.server.reply = 200, encode(message({"content": content}))
            with self.subTest(content=content), self.assertRaises(ValueError) as caught:
                providers.ask(model, [], approved_destination=model.node)
            self.assertNotIn(fixture.TOKEN, str(caught.exception))
            self.assertNotIn("hidden-value", str(caught.exception))

    def test_prior_excerpts_and_local_checkpoints_stay_local(self):
        model = providers.Model("node:" + self.node.name, "good", self.node)
        history = [
            {
                "role": "user",
                "kind": "request",
                "content": "pinned " + fixture.TOKEN,
                "pinned": True,
            },
            {"role": "user", "checkpoint": True, "content": "private summary"},
            {
                "role": "user",
                "kind": "excerpt",
                "path": "a.py",
                "content": "Excerpt from a.py\nprivate body",
            },
            {"role": "user", "content": "Fragmento de a.py\nprivate body"},
            {"role": "user", "kind": "context", "content": "private files"},
            {"role": "assistant", "content": "private tests", "test_result": False},
            {"role": "user", "kind": "request", "content": "old message"},
            {"role": "assistant", "kind": "reply", "content": "old answer"},
        ]
        original = repr(history)
        with (
            redirect_stdout(io.StringIO()) as output,
            patch("continuum_code.terminal.console_view.approval", return_value="yes"),
            patch(
                "continuum_code.models.providers.ask",
                return_value={"reply": "ok", "edits": []},
            ) as ask,
        ):
            providers.propose(
                model, {"a.py": "private body"}, history, "approved snippet"
            )
        outbound = str(ask.call_args.args[1])
        self.assertNotIn("private", outbound + output.getvalue())
        self.assertNotIn(fixture.TOKEN, outbound + output.getvalue())
        for text in ("pinned", "old message", "old answer", "approved snippet"):
            self.assertIn(text, outbound)
        self.assertEqual(repr(history), original)

    def test_sensitive_request_rejected_before_connect(self):
        with self.assertRaises(ValueError):
            node_transport.chat(
                self.node,
                "good",
                [{"role": "user", "content": fixture.TOKEN}],
                None,
                64,
            )
        self.assertFalse(self.server.requests)
        with patch.dict(os.environ, CONTINUUM_NODE_SECOND=fixture.TOKEN + "-suffix"):
            self.assertEqual(redact(fixture.TOKEN + "-suffix"), "[REDACTED]")
