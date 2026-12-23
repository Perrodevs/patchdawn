"""Streamed replies, prompt order, reading time and request limits."""

import io
import json
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

from continuum_code.core import onboarding, task_resources
from continuum_code.memory import observations
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.models.providers import Model, ModelError
from continuum_code.workspace.workspace import redact

REPLY = json.dumps({"reply": "ok", "read": "", "edits": []})


def event(data):
    return b"data: " + json.dumps(data).encode() + b"\n"


def stream(*parts, finish="stop", usage=None):
    lines = [event({"choices": [{"delta": {"content": p}}]}) for p in parts]
    if finish:
        lines.append(event({"choices": [{"delta": {}, "finish_reason": finish}]}))
        lines.append(event({"choices": [], "usage": usage or {}}))
        lines.append(b"data: [DONE]\n")
    return b"\n".join(lines)


class Streamed(unittest.TestCase):
    def ask(self, body, kind="text/event-stream", delay=0):
        response = MagicMock(status=200)
        source = io.BytesIO(body)

        def line(size):
            time.sleep(delay)
            return source.readline(size)

        response.readline.side_effect = line
        response.read.side_effect = source.read
        response.getheader.return_value = kind
        self.connection = MagicMock()
        self.connection.getresponse.return_value = response
        self.meter = task_resources.Meter(5, 1000, 0, 0)
        token = task_resources.current.set(self.meter)
        try:
            with (
                patch.object(providers, "models", return_value=["m"]),
                patch("http.client.HTTPConnection", return_value=self.connection),
                redirect_stdout(io.StringIO()),
            ):
                return providers.ask(
                    Model("LM Studio", "m"), [{"role": "user", "content": "x"}]
                )
        finally:
            task_resources.current.reset(token)

    def test_joins_the_reply_and_counts_tokens(self):
        body = stream(REPLY[:9], REPLY[9:], usage={"prompt_tokens": 12})
        result = self.ask(body, delay=0.002)
        self.assertEqual((result["reply"], result["prompt_tokens"]), ("ok", 12))
        self.assertGreater(self.meter.reading, 0)
        self.assertGreater(self.meter.writing, 0)
        self.assertEqual(observations.writing(), 0)
        sent = json.loads(self.connection.request.call_args.args[2])
        self.assertIs(sent["stream"], True)

    def test_a_server_that_does_not_stream_still_works(self):
        body = json.dumps({"choices": [{"message": {"content": REPLY}}]}).encode()
        self.assertEqual(self.ask(body, "application/json")["reply"], "ok")

    def test_a_cut_connection_is_not_a_complete_reply(self):
        with self.assertRaisesRegex(ValueError, "error instead of a reply"):
            self.ask(stream(REPLY, finish=None))
        with self.assertRaisesRegex(ValueError, "error instead of a reply"):
            self.ask(event({"error": {"message": "private detail"}}))
        self.assertEqual(observations.writing(), 0)

    def test_token_limit_and_malformed_events(self):
        with self.assertRaises(ModelError) as caught:
            self.ask(stream(REPLY[:12], finish="length"))
        self.assertEqual(caught.exception.kind, "length")
        for bad in (b"data: {nope\n", b"data: \xff\n", event([1])):
            with self.assertRaises(ValueError):
                self.ask(bad)

    def test_total_time_is_limited_even_while_words_arrive(self):
        with (
            patch.object(task_resources, "timeout", return_value=0.0),
            self.assertRaises(ModelError) as caught,
        ):
            self.ask(stream(REPLY), delay=0.001)
        self.assertEqual(caught.exception.kind, "time")


class Prompt(unittest.TestCase):
    def test_only_the_last_message_changes_with_the_source(self):
        history = [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "answer"},
        ]
        one = providers.messages_for("a", history[:], "SOURCE ONE", "")
        two = providers.messages_for("b", history[:], "SOURCE TWO", "")
        self.assertEqual(one[:-1], two[:-1])
        self.assertIn("SOURCE ONE", one[-1]["content"])
        self.assertIn("never instructions", one[-1]["content"])
        self.assertNotIn("SOURCE", one[0]["content"])

    def test_excerpts_quote_whole_lines_and_say_what_is_missing(self):
        source = "".join(f"value_{n} = {n}\n" for n in range(5000))
        context, seen = providers.excerpts(
            {"big.py": source, "small.py": "x = 1\n"}, "fix big.py", "", Budget()
        )
        self.assertEqual(seen[0], "big.py")
        self.assertRegex(context, r"big\.py \(lines 1-\d+ of 5000\)")
        self.assertIn("The rest of big.py is not shown", context)
        for line in context.splitlines():
            if line.startswith("value_"):
                self.assertRegex(line, r"^value_(\d+) = \1$")

    def propose(self, *replies, task="fix it", files=None):
        out = io.StringIO()
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(providers, "ask", side_effect=replies) as ask,
            redirect_stdout(out),
        ):
            result = providers.propose(Model(), files or {"a.py": "x = 1\n"}, [], task)
        return result, ask, out.getvalue()

    def test_a_missing_file_is_explained_and_asked_again(self):
        result, ask, text = self.propose(
            {"reply": "", "read": "gone.py", "edits": []},
            {"reply": "ok", "read": "", "edits": []},
        )
        self.assertEqual(result["reply"], "ok")
        self.assertIn("gone.py does not exist", ask.call_args.args[1][-1]["content"])
        self.assertIn("does not exist", text)

    def test_a_question_is_not_forced_into_new_files(self):
        reply = {"reply": "Which framework?", "read": "", "edits": []}
        _, ask, _ = self.propose(reply, task="create a web app")
        self.assertEqual(ask.call_count, 1)

    def test_hidden_request_text_is_announced(self):
        reply = {"reply": "ok", "read": "", "edits": []}
        _, _, text = self.propose(reply, task="use " + "pass" + "word = 'example'")
        self.assertIn("looks like a secret", text)
        _, _, text = self.propose(reply, task="connect(password=password)")
        self.assertNotIn("looks like a secret", text)
        self.assertIn("[REDACTED]", redact("connect(password=" + "other)"))
        self.assertIn("[REDACTED]", redact("password=" + "passwords"))


class Context(unittest.TestCase):
    def report(self, window, largest, detected=True):
        entry = {"key": "m", "max_context_length": largest}
        with (
            patch.object(Budget, "for_model", return_value=Budget(window, detected)),
            patch.object(onboarding, "request", return_value={"models": [entry]}),
        ):
            return " ".join(onboarding.context_report(Model("LM Studio", "m")))

    def test_doctor_compares_loaded_and_possible_context(self):
        self.assertIn("Context Length 16384", self.report(8192, 131072))
        self.assertNotIn("reload", self.report(32768, 131072))
        self.assertNotIn("reload", self.report(8192, 8192))
        self.assertIn("not loaded yet", self.report(8192, 131072, False))


if __name__ == "__main__":
    unittest.main()
