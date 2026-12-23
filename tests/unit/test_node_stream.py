"""Exercise the HTTP response decoder without networking or inference."""

import io
import json
import unittest
from http.client import HTTPResponse
from unittest.mock import Mock, patch

from continuum_code.integrations.nodes.node_stream import parse


def response(data, headers=None):
    sock = Mock()
    if headers is None:
        headers = f"Content-Length: {len(data)}"
    sock.makefile.return_value = io.BufferedReader(
        io.BytesIO(f"HTTP/1.1 200 OK\r\n{headers}\r\n\r\n".encode() + data)
    )
    reply = HTTPResponse(sock)
    reply.begin()
    return reply


def encode(data):
    return json.dumps(data, ensure_ascii=False).encode()


def frame(delta, finish=None):
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


def events(*frames):
    return (
        b": keep-alive\r\n\r\n"
        + b"".join(b"data: " + encode(item) + b"\r\n\r\n" for item in frames)
        + b"data: [DONE]\n\n"
    )


def tool(name, args):
    return {
        "tool_calls": [
            {
                "index": 0,
                "id": "id",
                "type": "function",
                "function": {"name": name, "arguments": args},
            }
        ]
    }


def message(content, finish="stop"):
    return {"choices": [{"message": content, "finish_reason": finish}]}


class NodeFrames(unittest.TestCase):
    def test_stream_chunks_and_usage(self):
        blob = events(
            frame({"role": "assistant", "content": None}),
            frame({"content": "hé"}),
            frame({"content": "llo"}),
            frame({}, "stop"),
            {"choices": [], "usage": {"completion_tokens": 2}},
        )
        chunks = b"".join(b"1\r\n" + bytes([c]) + b"\r\n" for c in blob)
        result = parse(
            response(chunks + b"0\r\n\r\n", "Transfer-Encoding: chunked"), True, False
        )
        self.assertEqual(result["choices"][0]["message"]["content"], "héllo")
        self.assertEqual(result["usage"]["completion_tokens"], 2)
        with self.assertRaises(ValueError):
            parse(response(chunks, "Transfer-Encoding: chunked"), True, False)

    def test_plain_completion(self):
        reply = parse(response(encode(message({"content": "plain"}))), False, False)
        self.assertEqual(reply["choices"][0]["message"]["content"], "plain")
        self.assertNotIn("usage", reply)

    def test_complete_and_streaming_tool(self):
        args = '{"reply":"Good","edits":[]}'
        first = tool("submit_result", args[:6])
        second = {"tool_calls": [{"index": 0, "function": {"arguments": args[6:]}}]}
        both = events(frame(first), frame(second), frame({}, "tool_calls"))
        data = encode(message(tool("submit_result", args), "tool_calls"))
        for raw, stream in ((both, True), (data, False)):
            with self.assertRaises(ValueError):
                parse(response(raw), stream, False)
            result = parse(response(raw), stream, True)
            self.assertEqual(result["choices"][0]["message"]["content"], args)

    def test_deny_unexpected_tool_inputs(self):
        bad = tool("submit_result", "{}")
        for item in [
            tool("write", "{}"),
            tool("submit_result", "[]"),
            tool("submit_result", '{"a":1,"a":0}'),
            tool("submit_result", "{"),
            tool("submit_result", '{"a":NaN}'),
            {"tool_calls": bad["tool_calls"] * 2},
            {**bad, "content": "text"},
        ]:
            with self.assertRaises(ValueError):
                parse(response(encode(message(item, "tool_calls"))), False, True)

    def test_stream_incomplete_or_ambiguous(self):
        ok = frame({"content": "never-show-this"}, "stop")
        raw = events(ok)
        for data in [
            b"",
            events(),
            events(frame({"content": "partial"})),
            events(frame({"content": "partial"}, "length")),
            raw[:-2],
            raw.replace(b"[DONE]", b"x"),
            raw + raw,
            events(ok, ok),
            events({"choices": ok["choices"] * 2}),
            events({"error": "never-show-this"}),
            events({**ok, "usage": {"completion_tokens": False}}),
            events({"choices": [{"index": 1, "delta": {}, "finish_reason": "stop"}]}),
            b"data: \xff\n\n",
        ]:
            with self.assertRaises(ValueError) as caught:
                parse(response(data), True, False)
            self.assertNotIn("never-show-this", str(caught.exception))

    def test_length_and_stream_bounds(self):
        for stream, data in (
            (False, encode(message({"content": "ok"}))),
            (True, events(frame({"content": "ok"}, "stop"))),
        ):
            for header in [
                "Content-Length: +20",
                "Content-Length: 4000",
                "Content-Length: 9\r\nContent-Length: 42",
            ]:
                with self.assertRaises(ValueError):
                    parse(response(data, header), stream, False)
            with (
                patch("continuum_code.integrations.nodes.node_stream.MAX_BODY", 12),
                self.assertRaises(ValueError),
            ):
                parse(response(data, "Connection: close"), stream, False)

    def test_cancellation_propagates(self):
        r = Mock(headers=None)
        r.read1.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            parse(r, True, False)
