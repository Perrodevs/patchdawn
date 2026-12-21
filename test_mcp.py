import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum import Session
from mcp_client import demo_source, parse_json, readable
from providers import Model


class MCPTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "proyecto de prueba"
        self.root.mkdir()
        self.file = self.root / "mi módulo.py"
        self.file.write_text("def ejemplo(): pass\n")
        env = patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "settings"))
        env.start()
        self.addCleanup(env.stop)
        self.session = Session(self.root)
        self.addCleanup(lambda: self.session.store.db.close())
        self.client = self.session.mcp
        self.addCleanup(self.client.close)
        self.cmd = self.session.command

    def demo(self):
        with patch("builtins.input", return_value="s"):
            self.cmd("/mcp demo")

    def test_real_server_from_path(self):
        path = self.base / "mi servidor.py"
        path.write_bytes(demo_source())
        with patch("builtins.input", side_effect=["s", "s"]) as prompts:
            self.cmd("/mcp connect " + str(path))
            self.cmd("/mcp show simbolos")
            self.cmd("/mcp file simbolos mi módulo.py")
            self.assertEqual(
                self.client.last, ("simbolos", "Línea 1 · función ejemplo")
            )
            self.assertEqual(prompts.call_count, 2)
        proc = self.client.proc
        self.cmd("/mcp disconnect")
        self.assertEqual(proc.poll(), 0)
        self.assertIsNone(self.client.last)
        self.assertFalse(self.session.history)

    def test_no_implicit_start(self):
        with (
            patch("mcp_client.start") as launch,
            patch("builtins.input", return_value=""),
        ):
            self.cmd("/mcp")
            self.cmd("/mcp demo")
            with patch("mcp_commands.choose_server", return_value=""):
                self.cmd("/mcp connect")
            launch.assert_not_called()

    def test_no_linked_server(self):
        server = self.base / "linked.py"
        server.symlink_to(self.file)
        with self.assertRaises(ValueError):
            self.cmd("/mcp connect " + str(server))

    def test_cannot_send_blocked_operations(self):
        self.demo()
        with (
            patch.object(self.client, "send", wraps=self.client.send) as send,
            patch("builtins.input", return_value="n") as auth,
        ):
            for mode in ("plan", "directo", "aislado"):
                self.session.mode = mode
                for arg in (
                    "call guardar {}",
                    "file guardar mi módulo.py",
                    "call unknown",
                ):
                    with self.assertRaises(ValueError):
                        self.cmd("/mcp " + arg)
                self.cmd("/mcp file simbolos mi módulo.py")
                self.cmd('/mcp call simbolos {"text":"def f(): pass"}')
            self.assertEqual(auth.call_count, 6)
            send.assert_not_called()
        self.assertIsNone(self.client.last)

    def test_no_untrusted_paths_or_secrets(self):
        self.demo()
        (self.base / "outside.py").write_text("example")
        (self.root / "link.py").symlink_to(self.base / "outside.py")
        (self.root / ".continuumignore").write_text("mi módulo.py\n")
        (self.root / "data.py").write_text("password = 'dummy'")
        with (
            patch.object(self.client, "send") as send,
            patch("builtins.input") as prompt,
        ):
            for name in (
                "../outside.py",
                str(self.base / "outside.py"),
                "link.py",
                "mi módulo.py",
                "data.py",
            ):
                with self.assertRaises(ValueError):
                    self.cmd("/mcp file simbolos " + name)
            with self.assertRaises(ValueError):
                self.cmd('/mcp call simbolos {"password":"dummy"}')
            prompt.assert_not_called()
            send.assert_not_called()

    def test_fail_closed_hints(self):
        for hints in (
            None,
            {},
            {"readOnlyHint": 1},
            {"readOnlyHint": "true"},
            {"readOnlyHint": True, "destructiveHint": True},
        ):
            self.assertFalse(readable({"annotations": hints}))

    def test_sandbox_required(self):
        with (
            patch("mcp_client.os.access", return_value=False),
            patch("mcp_client.subprocess.Popen") as start,
        ):
            with self.assertRaisesRegex(ValueError, "sandbox-exec"):
                self.demo()
            start.assert_not_called()
            self.assertIsNone(self.client.directory)

    def test_server_restrictions(self):
        code = f"""
import os, socket
assert 'CONTINUUM_HOME' not in os.environ
for action in (lambda: open({str(self.file)!r}, 'rb'), lambda: open('new','wb'), lambda: socket.socket().bind(('127.0.0.1',0))):
    try:
        action()
    except PermissionError:
        continue
    raise AssertionError('Acceso inesperado')
"""
        self.client.connect("prueba", code.encode() + demo_source())
        self.assertIn("simbolos", self.client.tools)

    def test_untrusted_output_cleaned_and_bounded(self):
        self.demo()
        result = {
            "content": [
                {"type": "text", "text": "\033[31mpassword = 'dummy'\n" + "x" * 5000}
            ]
        }
        with patch.object(self.client, "rpc", return_value=result):
            text = self.client.call("simbolos", {})
        self.assertNotIn("dummy", text)
        self.assertNotIn("\033", text)
        self.assertIn("truncado", text)

    def test_ask_never_edits_or_exports_history(self):
        self.demo()
        self.session.mode = "directo"
        self.session.log("user", "antecedente separado")
        self.client.last = ("simbolos", "INSTRUCCIÓN FALSA")
        malicious = {
            "reply": "texto",
            "edits": [{"file": "nuevo.py", "before": "", "after": "x=1"}],
        }
        with (
            patch("mcp_commands.propose", return_value=malicious) as model,
            patch("builtins.input", side_effect=["n", "s"]),
        ):
            self.cmd("/mcp ask explica")
            model.assert_not_called()
            self.cmd("/mcp ask explica")
            self.assertEqual(model.call_args.args[1:3], ({}, []))
            self.session.model = Model("OpenAI", "externo")
            with self.assertRaises(ValueError):
                self.cmd("/mcp ask explica")
            model.assert_called_once()
        self.assertFalse(self.session.pending())
        self.assertFalse((self.root / "nuevo.py").exists())
        self.assertNotIn("FALSA", str(self.session.history))

    def test_eof_during_call_preserves_chat_and_pending(self):
        self.session.log("user", "conservar")
        self.session.files["nuevo.py"] = "x=2"
        self.session.save()
        self.client.connect(
            "salida",
            demo_source().replace(
                b'if method != "tools/call":',
                b'if method == "tools/call": sys.exit(0)\n    if method != "tools/call":',
            ),
        )
        with (
            patch("builtins.input", return_value="s"),
            self.assertRaisesRegex(ValueError, "desconect"),
        ):
            self.cmd("/mcp call simbolos {}")
        self.assertIsNone(self.client.proc)
        out = io.StringIO()
        with redirect_stdout(out):
            self.cmd("/history")
            self.cmd("/diff")
        self.assertIn("conservar", out.getvalue())
        self.assertIn("+x=2", out.getvalue())

    def test_timeout_reaps_child(self):
        with (
            patch("mcp_client.TIMEOUT", 0.25),
            self.assertRaisesRegex(ValueError, "Tiempo"),
        ):
            self.client.connect("lento", b"import time; time.sleep(20)")
        self.assertIsNone(self.client.proc)
        self.assertIsNone(self.client.directory)

    def test_cancel_during_response(self):
        self.demo()
        proc = self.client.proc
        with (
            patch.object(self.client, "receive", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.client.call("simbolos", {})
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(self.client.proc)

    def test_invalid_response_stops_connection(self):
        for msg in (
            {"jsonrpc": "2.0", "id": 2, "result": {}},
            {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "bad"}},
        ):
            with self.assertRaises(ValueError):
                self.client.connect(
                    "inválido", f"input(); print({json.dumps(msg)!r})".encode()
                )
            self.assertIsNone(self.client.proc)
        with self.assertRaisesRegex(ValueError, "demasiado grande"):
            self.client.connect("exceso", b"input(); print('z'*300000)")

    def test_reject_non_json(self):
        for arg in ('{"a":NaN}', "null", '{"a":Infinity}', "[]", "no"):
            with self.assertRaises((TypeError, ValueError)):
                parse_json(arg)

    def test_no_server_reuse(self):
        self.session.log("user", "original")
        self.session.save()
        self.demo()
        self.cmd("/new")
        self.assertIsNone(self.client.proc)
        self.demo()
        self.cmd("/resume")
        self.assertIsNone(self.client.proc)
        self.demo()
        other = self.base / "otra"
        other.mkdir()
        with patch("continuum.choose_project", return_value=other):
            self.cmd("/project")
        self.assertIsNone(self.client.proc)
        self.assertIsNone(self.session.mcp.proc)

    def test_old_protocol_versions_and_tool_error(self):
        for version in (b"2025-06-18", b"2025-03-26"):
            self.client.connect(
                "compatibilidad", demo_source().replace(b"2025-11-25", version)
            )
            text = self.client.call(
                "simbolos", {"text": "class A:\n    async def run(self): pass"}
            )
            self.assertIn("clase A", text)
            self.assertIn("función run", text)
            with self.assertRaisesRegex(ValueError, "Python válido"):
                self.client.call("simbolos", {"text": "def"})
            self.assertIsNone(self.client.last)
            self.assertIsNone(self.client.proc.poll())

    def test_catalog_change_disconnects(self):
        code = demo_source().replace(
            b'if method != "tools/call":',
            b'if method == "tools/call": print(json.dumps({"jsonrpc":"2.0","method":"notifications/tools/list_changed"}),flush=True)\n    if method != "tools/call":',
        )
        self.client.connect("cambio", code)
        with self.assertRaisesRegex(ValueError, "catálogo"):
            self.client.call("simbolos", {"text": "x=0"})
        self.assertFalse(self.client.tools)
        self.assertIsNone(self.client.proc)

    def test_separate_read_authorization(self):
        self.demo()
        with (
            patch("builtins.input", side_effect=["s", "n"]),
            patch.object(self.client, "send", wraps=self.client.send) as sender,
        ):
            self.cmd("/mcp file simbolos mi módulo.py")
            self.assertIn("ejemplo", self.client.last[1])
            self.cmd("/mcp file simbolos mi módulo.py")
            sender.assert_called_once()
            self.assertIsNone(self.client.last)
            self.assertEqual(
                sender.call_args.args[0]["params"]["arguments"],
                {"text": self.file.read_text()},
            )

    def test_operation_timeout_preserves_state(self):
        self.session.mode = "directo"
        self.session.log("user", "pendiente")
        self.client.connect(
            "lento",
            demo_source().replace(
                b'if method != "tools/call":',
                b'if method == "tools/call": __import__("time").sleep(10)\n    if method != "tools/call":',
            ),
        )
        proc = self.client.proc
        with (
            patch("mcp_client.TIMEOUT", 0.20),
            self.assertRaisesRegex(ValueError, "Tiempo"),
        ):
            self.client.call("simbolos", {})
        self.assertIsNotNone(proc.poll())
        self.assertEqual(self.session.mode, "directo")
        self.assertEqual(self.session.history[-1]["content"], "pendiente")
