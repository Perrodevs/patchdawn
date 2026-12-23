"""Exercise node HTTP requests on a temporary numeric loopback listener."""

import json
import os
import select
import socket
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import replace
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from unittest.mock import patch

from continuum_code.integrations.nodes import node_registry, node_transport
from tests.unit.test_node_stream import events, frame, tool

TOKEN = "only-for-loopback-tests"
CATALOG = b'{"data":[{"id":"alpha"},{"id":"alpha"},{"id":"embed"},{"id":"b","remote_host":"elsewhere"}]}'


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append(
            (self.client_address, self.command, self.path, self.headers, body)
        )
        self.server.received.set()
        status, data = self.server.reply
        if data is None:
            self.close_connection = True
            if self.server.stall:
                # Wait for the client to close instead of guessing when to cancel.
                self.connection.settimeout(4)
                if self.rfile.read(1) == b"":
                    self.server.disconnected.set()
            return
        self.send_response(status)
        if status != 200:
            self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", self.server.media_type)
        self.end_headers()
        if status == 200:
            self.wfile.write(data)
        else:
            # The client may discard the socket as soon as it sees the error.
            with suppress(ConnectionError):
                self.wfile.write(data)

    do_POST = do_GET


class NodeTransport(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CONTINUUM_NODE_LOOPBACK=TOKEN))
        server = self.server = self.enterContext(
            ThreadingTCPServer(("127.0.0.1", 0), Handler)
        )
        server.requests = []
        server.reply = (200, CATALOG)
        server.media_type = "application/json"
        server.stall = False
        server.received = threading.Event()
        server.disconnected = threading.Event()
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.node = node_registry.parse(
            f"loopback http://127.0.0.1:{server.server_address[1]} "
            "key=CONTINUUM_NODE_LOOPBACK tools=on timeout=3"
        )
        self.addCleanup(node_transport.close, self.node)

    def test_catalog_reuses_connection_and_refreshes_auth(self):
        for token in (TOKEN, "rotated-test-value"):
            os.environ[self.node.key] = token
            self.assertEqual(node_transport.models(self.node), ["alpha"])
            _, method, path, headers, body = self.server.requests[-1]
            self.assertEqual((method, path, body), ("GET", "/v1/models", b""))
            self.assertEqual(headers.get("Authorization"), "Bearer " + token)
        first, second = self.server.requests
        self.assertEqual(first[0], second[0])

    def test_streamed_tool_result(self):
        self.server.media_type = "text/event-stream"
        self.server.reply = (
            200,
            events(
                frame(tool("submit_result", '{"reply":"sí"}')),
                frame({}, "tool_calls"),
                {"choices": [], "usage": {"completion_tokens": 4}},
            ),
        )
        schema = {"type": "object"}
        messages = [{"role": "user", "content": "¿Listo?"}]
        result = node_transport.chat(self.node, "alpha", messages, schema, 125)
        self.assertEqual(result["choices"][0]["message"]["content"], '{"reply":"sí"}')
        self.assertEqual(result["usage"]["completion_tokens"], 4)
        [(_, method, path, headers, data)] = self.server.requests
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer " + TOKEN)
        self.assertEqual(headers["Accept"], "text/event-stream")
        self.assertNotIn(TOKEN.encode(), data)
        body = json.loads(data)
        self.assertEqual(body["messages"], messages)
        self.assertTrue(body["stream"])
        self.assertEqual(body["tool_choice"], "required")
        self.assertEqual(body["tools"][0]["function"]["name"], "submit_result")
        self.assertEqual(body["tools"][0]["function"]["parameters"], schema)

    def test_post_replaces_a_connection_closed_while_idle(self):
        node = replace(self.node, stream=False, tools=False)
        with patch.object(Handler, "timeout", 0.05):
            node_transport.models(node)
            [(conn, _)] = node_transport._idle.values()
            self.assertTrue(select.select([conn.sock], [], [], 3)[0])
        reply = {"message": {"content": "ready"}, "finish_reason": "stop"}
        self.server.reply = (200, json.dumps({"choices": [reply]}).encode())
        result = node_transport.chat(node, "alpha", [], None, 100)
        self.assertEqual(result["choices"][0]["message"]["content"], "ready")
        first, second = self.server.requests
        self.assertNotEqual(first[0], second[0])
        self.assertEqual([first[1], second[1]], ["GET", "POST"])

    def test_disconnected_post_is_never_replayed(self):
        node_transport.models(self.node)
        self.server.reply = (200, None)
        with self.assertRaises(ValueError) as caught:
            node_transport.chat(self.node, "alpha", [], None, 100)
        self.assertNotIn(TOKEN, str(caught.exception))
        first, second = self.server.requests
        self.assertEqual(first[0], second[0])
        self.assertEqual([first[1], second[1]], ["GET", "POST"])

    def test_unreachable_port(self):
        # Keep the port reserved without listening.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            node = replace(
                self.node, url=f"http://127.0.0.1:{sock.getsockname()[1]}", timeout=1
            )
            with self.assertRaises(ValueError) as caught:
                node_transport.models(node)
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertNotIn(node.url, str(caught.exception))

    def test_errors_do_not_echo_credentials(self):
        for status in (401, 200):
            self.server.reply = (status, TOKEN.encode())
            with self.subTest(status=status), self.assertRaises(ValueError) as caught:
                node_transport.models(self.node)
            self.assertNotIn(TOKEN, str(caught.exception))
        os.environ[self.node.key] = TOKEN + "\n"
        with self.assertRaisesRegex(ValueError, "credential") as caught:
            node_transport.models(self.node)
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertEqual(len(self.server.requests), 2)

    def test_timeout_interrupts_socket(self):
        self.server.stall = True
        self.server.reply = (200, None)
        with self.assertRaisesRegex(ValueError, "timed out"):
            node_transport.models(replace(self.node, timeout=1))
        self.assertTrue(self.server.disconnected.wait(1))

    def test_close_cancels_pending_request(self):
        self.server.stall = True
        self.server.reply = (200, None)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(node_transport.models, self.node)
            self.assertTrue(self.server.received.wait(1))
            node_transport.close(self.node)
            with self.assertRaisesRegex(ValueError, "cancelled"):
                future.result(timeout=1)
        self.assertTrue(self.server.disconnected.wait(1))
