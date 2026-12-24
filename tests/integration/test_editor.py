"""PatchDawn driven by an editor through real pipes, with a simulated model.

Set PATCHDAWN_ACP_SCHEMA to a copy of the protocol's schema.json to validate
every message against the official definitions as well.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRIVER = """
import json, sys, time
from continuum_code.core import app
def propose(model, files, history, task, *rest, **options):
    if "slow" in task:
        time.sleep(30)
    print("noise from a library", file=sys.__stdout__)
    old = files["app.py"]
    return {"reply": "Use **two** · done.\\n\\n```py\\nx = 2\\n```",
            "edits": [{"file": "app.py", "before": "x = 1", "after": "x = 2"}]}
app.propose = propose
sys.argv = ["patchdawn", "acp"]
sys.exit(app.main())
"""


class Client:
    """The smallest editor. `answer` decides each question."""

    def __init__(self, folder, data, answer="allow"):
        self.answer, self.seen, self.next = answer, [], 0
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "-c", DRIVER],
            cwd=ROOT,
            env={**os.environ, "CONTINUUM_HOME": str(data)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.guard = threading.Timer(25, self.proc.kill)
        self.guard.start()
        self.folder = folder

    def send(self, **message):
        self.proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n"
        )
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError(self.proc.stderr.read().decode()[-3000:])
        message = json.loads(line)
        self.seen.append(message)
        return message

    def call(self, method, _during=None, **params):
        self.next += 1
        number = self.next
        self.send(id=number, method=method, params=params)
        if _during:
            _during()
        while True:
            message = self.read()
            if message.get("method") == "session/request_permission":
                outcome = (
                    {"outcome": "cancelled"}
                    if self.answer == "cancelled"
                    else {"outcome": "selected", "optionId": self.answer}
                )
                self.send(id=message["id"], result={"outcome": outcome})
            elif message.get("id") == number and "method" not in message:
                return message

    def open(self):
        self.call("initialize", protocolVersion=1, clientCapabilities={})
        reply = self.call("session/new", cwd=str(self.folder), mcpServers=[])
        self.session = reply["result"]["sessionId"]
        return self

    def prompt(self, text, *blocks, during=None):
        self.seen.clear()
        reply = self.call(
            "session/prompt",
            during,
            sessionId=self.session,
            prompt=[{"type": "text", "text": text}, *blocks],
        )
        return reply.get("result", {}).get("stopReason") or reply["error"]["message"]

    def text(self):
        return "".join(
            m["params"]["update"]["content"]["text"]
            for m in self.seen
            if m.get("params", {}).get("update", {}).get("sessionUpdate")
            == "agent_message_chunk"
        )

    def questions(self):
        return [m for m in self.seen if m.get("method") == "session/request_permission"]

    def close(self):
        self.proc.stdin.close()
        code = self.proc.wait(10)
        self.guard.cancel()
        self.proc.stdout.close()
        self.proc.stderr.close()
        return code


class EditorTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base, self.root = base, base / "my project"
        self.root.mkdir()
        self.file = self.root / "app.py"
        self.file.write_text("x = 1\n")
        (self.root / "test_app.py").write_text(
            "import unittest\nimport app\n\nclass T(unittest.TestCase):\n"
            "    def test_x(self):\n        self.assertIn(app.x, (1, 2))\n"
        )

    def client(self, answer="allow"):
        client = Client(self.root, self.base / "data", answer).open()
        self.addCleanup(lambda: client.proc.poll() is None and client.close())
        return client

    def test_a_change_is_shown_approved_and_written(self):
        client = self.client()
        everything = client.seen[:]
        self.assertEqual(client.prompt("Set x to two"), "end_turn")
        everything += client.seen
        self.assertEqual(self.file.read_text(), "x = 2\n")
        questions = [q["params"]["toolCall"] for q in client.questions()]
        self.assertEqual([q["kind"] for q in questions], ["execute", "edit"])
        diff = questions[-1]["content"][1]
        self.assertEqual(
            (diff["type"], diff["path"], diff["oldText"], diff["newText"]),
            ("diff", str(self.file), "x = 1\n", "x = 2\n"),
        )
        self.assertIn("Use **two** · done.\n\n```py\nx = 2\n```", client.text())
        self.assertNotIn("\x1b", client.text())
        self.assertEqual(client.prompt("/undo app.py"), "end_turn")
        self.assertEqual(self.file.read_text(), "x = 1\n")
        everything += client.seen
        self.assertEqual(client.close(), 0)
        self.check_schema(everything)

    def check_schema(self, messages):
        path = os.environ.get("PATCHDAWN_ACP_SCHEMA")
        if not path:
            return
        schema = json.loads(Path(path).read_text())["$defs"]
        for message in messages:
            if message.get("method") == "session/update":
                name, value = "SessionNotification", message["params"]
            elif message.get("method") == "session/request_permission":
                name, value = "RequestPermissionRequest", message["params"]
            else:
                value = message["result"]
                name = next(
                    kind
                    for field, kind in (
                        ("protocolVersion", "InitializeResponse"),
                        ("sessionId", "NewSessionResponse"),
                        ("stopReason", "PromptResponse"),
                    )
                    if field in value
                )
            self.assertTrue(valid(schema[name], value, schema), (name, value))
        self.assertFalse(valid(schema["PromptResponse"], {"stopReason": "x"}, schema))

    def test_rejecting_has_the_same_effect_as_in_the_terminal(self):
        for answer in ("reject", "cancelled", "allow-everything"):
            with self.subTest(answer):
                client = self.client(answer)
                client.prompt("Set x to two")
                self.assertTrue(client.questions())
                self.assertEqual(self.file.read_text(), "x = 1\n")
                client.answer = "reject"
                client.prompt("/apply")
                self.assertEqual(self.file.read_text(), "x = 1\n")
                self.assertEqual(client.close(), 0)

    def test_stopping_a_request(self):
        client = self.client()

        def stop():
            threading.Timer(
                1,
                lambda: client.send(
                    method="session/cancel", params={"sessionId": client.session}
                ),
            ).start()

        self.assertEqual(client.prompt("slow change", during=stop), "cancelled")
        self.assertEqual(self.file.read_text(), "x = 1\n")
        # A late cancel belongs to nothing and the next request still works.
        client.send(method="session/cancel", params={"sessionId": client.session})
        self.assertEqual(client.prompt("Set x to two"), "end_turn")
        self.assertEqual(self.file.read_text(), "x = 2\n")

    def test_closing_the_editor_during_a_request(self):
        client = self.client()
        client.send(
            id=50,
            method="session/prompt",
            params={
                "sessionId": client.session,
                "prompt": [{"type": "text", "text": "slow change"}],
            },
        )
        self.assertEqual(client.close(), 0)
        self.assertEqual(self.file.read_text(), "x = 1\n")

    def test_no_way_to_direct_mode_or_a_typed_answer(self):
        client = self.client()
        for text in ("/permissions full", "/workspace", "/settings", "/exit"):
            client.prompt(text)
            self.assertIn("not available here", client.text())
        reply = client.call("session/set_mode", sessionId=client.session, modeId="full")
        self.assertEqual(reply["error"]["code"], -32602)
        reply = client.call("session/set_mode", sessionId=client.session, modeId="plan")
        self.assertEqual(reply["result"], {})
        client.prompt("Set x to two")
        self.assertFalse(client.questions())
        self.assertEqual(self.file.read_text(), "x = 1\n")
        client.prompt("/skill add mine")
        self.assertIn("needs typed answers", client.text())

    def test_attachments_stay_inside_the_project(self):
        client = self.client("reject")
        private = self.base / "private.txt"
        private.write_text("SECRET")
        (self.root / "link.py").symlink_to(private)

        def link(uri):
            return {"type": "resource_link", "name": "x", "uri": uri}

        for uri in (
            private.as_uri(),
            (self.root / "link.py").as_uri(),
            "https://example.com/x",
            "file://other/x",
            None,
        ):
            with self.subTest(uri):
                self.assertRegex(client.prompt("see", link(uri)), "project")
        self.assertEqual(client.prompt("see", link(self.file.as_uri())), "end_turn")

    def test_bad_messages_get_an_error_and_the_agent_goes_on(self):
        client = Client(self.root, self.base / "data")
        reply = client.call("session/new", cwd=str(self.root), mcpServers=[])
        self.assertIn("initialize", reply["error"]["message"])
        client.proc.stdin.write(b"{nope\n[]\n\n")
        client.proc.stdin.flush()
        self.assertEqual(client.read()["error"]["code"], -32700)
        self.assertEqual(client.read()["error"]["code"], -32600)
        client.open()
        for method, params in (
            ("session/new", {"cwd": "relative"}),
            ("session/new", {"cwd": str(Path.home())}),
            ("session/new", {"cwd": 3}),
            ("session/prompt", {"sessionId": "other", "prompt": []}),
            ("session/prompt", {"sessionId": client.session, "prompt": []}),
            ("session/prompt", {"sessionId": client.session, "prompt": [3]}),
            ("fs/anything", {}),
        ):
            self.assertIn("error", client.call(method, **params), method)
        self.assertEqual(client.close(), 0)


def valid(rule, value, schema):
    """Enough of JSON Schema for the protocol's own definitions."""
    kinds = {
        "object": dict,
        "array": list,
        "string": str,
        "boolean": bool,
        "integer": int,
        "null": type(None),
        "number": (int, float),
    }
    if rule is True:
        return True
    if "$ref" in rule and not valid(schema[rule["$ref"].split("/")[-1]], value, schema):
        return False
    names = rule.get("type", list(kinds))
    names = names if isinstance(names, list) else [names]
    if not any(
        isinstance(value, kinds[n]) and (n == "boolean" or not isinstance(value, bool))
        for n in names
        if n != "number" or "number" in names
    ):
        return False
    if "const" in rule and value != rule["const"]:
        return False
    if "enum" in rule and value not in rule["enum"]:
        return False
    if isinstance(value, dict):
        if not set(rule.get("required", ())) <= value.keys():
            return False
        for name, inner in rule.get("properties", {}).items():
            if name in value and not valid(inner, value[name], schema):
                return False
    items = rule.get("items", True)
    if isinstance(value, list) and not all(valid(items, v, schema) for v in value):
        return False
    results = [valid(r, value, schema) for r in rule.get("allOf", ())]
    choices = [r for k in ("anyOf", "oneOf") for r in rule.get(k, ())]
    return all(results) and (
        not choices or any(valid(r, value, schema) for r in choices)
    )


if __name__ == "__main__":
    unittest.main()
