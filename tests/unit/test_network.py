"""Offline mode, tried for real in separate processes. Nothing leaves this Mac."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.core import desktop
from continuum_code.execution import (
    compiled_tests,
    dependencies,
    project_tests,
    web_check,
)
from continuum_code.integrations.nodes import node_transport
from continuum_code.integrations.nodes.node_registry import Node
from continuum_code.models import providers
from continuum_code.security import network

ROOT = Path(__file__).parents[2]
SETUP = """
import http.client, os, socket, subprocess, sys, threading
from continuum_code.security import network
from continuum_code.security.network import OfflineError
def refused(action):
    try: action()
    except OfflineError: return True
    except Exception as exc: print("OTHER", type(exc).__name__, exc)
    return False
"""


class Offline(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home.chmod(0o700)
        values = {"CONTINUUM_HOME": str(self.home), "CONTINUUM_OFFLINE": ""}
        self.enterContext(patch.dict(os.environ, values))

    def python(self, body):
        result = subprocess.run(
            [sys.executable, "-B", "-c", SETUP + body],
            cwd=ROOT,
            env=dict(os.environ),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        return result.stdout.split("\n")[:-1]

    def test_off_by_default_and_changes_nothing(self):
        out = self.python(
            "print(network.active(), network._installed)\n"
            "s = socket.create_server(('127.0.0.1', 0))\n"
            "socket.create_connection(s.getsockname(), 2).close(); print('ok')"
        )
        self.assertEqual(out, ["False False", "ok"])

    def test_every_way_out_is_refused(self):
        (self.home / "offline").touch()
        out = self.python("""
network.active()
tcp = lambda family, address: socket.socket(family).connect(address)
ways = {
 "ipv4": lambda: tcp(socket.AF_INET, ("192.0.2.1", 443)),
 "ipv6": lambda: tcp(socket.AF_INET6, ("2001:db8::1", 443)),
 "connect_ex": lambda: socket.socket().connect_ex(("192.0.2.1", 443)),
 "udp": lambda: socket.socket(type=socket.SOCK_DGRAM).sendto(b"", ("192.0.2.1", 53)),
 "sendmsg": lambda: socket.socket(type=socket.SOCK_DGRAM).sendmsg([b""], [], 0, ("192.0.2.1", 53)),
 "unix": lambda: tcp(socket.AF_UNIX, "/var/run/mDNSResponder"),
 "tunnel": lambda: tcp(socket.AF_INET, ("127.0.0.1", 2222)),
 "lookup": lambda: socket.getaddrinfo("example.invalid", 80),
 "hostname": lambda: socket.gethostbyname("example.invalid"),
 "https": lambda: http.client.HTTPSConnection("example.invalid").request("GET", "/"),
 "listen": lambda: socket.create_server(("0.0.0.0", 0)),
 "program": lambda: subprocess.run(["/usr/bin/true"]),
 "spawn": lambda: subprocess.run(["/usr/bin/true"], close_fds=False),
 "system": lambda: os.system("true"),
 "exec": lambda: os.execv("/usr/bin/true", ["true"]),
 "browser": lambda: subprocess.run(["/usr/bin/open", "https://example.invalid"]),
 "sandbox": lambda: subprocess.run([network.SANDBOX, "-p", "(version 1)(allow default)", "/usr/bin/true"]),
 "allowed": lambda: subprocess.run([network.SANDBOX, "-p", "(version 1)(deny default)(allow network-outbound)", "/usr/bin/true"]),
 "file": lambda: subprocess.run([network.SANDBOX, "-f", "/tmp/none", "/usr/bin/true"]),
}
print([name for name, way in ways.items() if not refused(way)])
seen = []
t = threading.Thread(target=lambda: seen.append(refused(ways["ipv4"]))); t.start(); t.join()
print(seen)
""")
        self.assertEqual(out, ["[]", "[True]"])

    def test_the_local_server_still_answers(self):
        (self.home / "offline").touch()
        out = self.python("""
server = socket.create_server(("127.0.0.1", 0)); port = server.getsockname()[1]
def reply():
    c, _ = server.accept(); c.recv(9999); c.sendall(b"HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\n\\r\\nok"); c.close()
threading.Thread(target=reply, daemon=True).start()
network.PORTS = (port,); network.active()
c = http.client.HTTPConnection("127.0.0.1", port, timeout=5); c.request("GET", "/")
print(c.getresponse().read())
""")
        self.assertEqual(out, ["b'ok'"])

    def test_a_running_window_follows_the_setting(self):
        out = self.python("""
network._write(); network.active()
way = lambda: subprocess.run(["/usr/bin/true"], check=True)
print(refused(way)); (network.home() / "offline").unlink()
way(); print(network.active()); network._write(); print(refused(way))
""")
        self.assertEqual(out, ["True", "False", "True"])

    def test_a_window_opened_before_the_change_is_protected(self):
        # Start the real program with the mode off. Another process turns it on.
        out = self.python("""
from unittest.mock import patch
from continuum_code.core import app
way = lambda: subprocess.run(["/usr/bin/true"], check=True)
def session():
    way(); print(network._enabled())
    change = "from continuum_code.security import network; network._write()"
    subprocess.run([sys.executable, "-B", "-c", change], check=True)
    print(refused(way), refused(lambda: socket.create_connection(("192.0.2.1", 443))))
class Tty:
    isatty = staticmethod(lambda: True)
    write, flush = sys.stdout.write, sys.stdout.flush
with (
    patch.object(sys, "argv", ["patchdawn"]),
    patch.object(sys, "stdin", Tty),
    patch.object(sys, "stdout", Tty),
    patch.object(app, "start_session", side_effect=session),
):
    app.launch()
""")
        self.assertEqual(out, ["False", "True True"])

    def test_doctor_reports_real_attempts(self):
        (self.home / "offline").touch()
        out = "\n".join(self.python("print(*network.report(), sep='\\n')"))
        self.assertEqual(out.count("· refused"), 5 if desktop.MAC else 4, out)
        self.assertNotIn("×", out)
        self.assertIn(f"✓ {desktop.NAME} lists 0 open connection(s), none outside", out)

    def test_doctor_shows_a_hole(self):
        out = "\n".join(
            self.python(
                "network._write(); network._installed = True\n"
                "network._reach = network._send = lambda: None\n"
                "server = socket.create_server(('127.0.0.1', 0))\n"
                "print(*network.report(), sep='\\n')"
            )
        )
        self.assertIn("× Connection to an outside address · NOT refused", out)
        self.assertIn(f"× {desktop.NAME} lists 1 other connection(s)", out)

    def test_reading_the_setting_creates_nothing(self):
        missing = self.home / "none"
        with patch.dict(os.environ, CONTINUUM_HOME=str(missing)):
            self.assertFalse(network.active())
        self.assertFalse(missing.exists())

    def test_unreadable_setting_counts_as_on(self):
        self.home.chmod(0o755)
        self.assertTrue(network._enabled())
        self.home.chmod(0o700)
        self.assertFalse(network._enabled())
        with patch.dict(os.environ, CONTINUUM_OFFLINE="1"):
            self.assertTrue(network._enabled())

    def test_remote_models_nodes_and_browser_stop_early(self):
        with patch.object(network, "active", return_value=True):
            model = SimpleNamespace(provider="OpenAI", node=None)
            with self.assertRaisesRegex(network.OfflineError, "OpenAI was not"):
                providers.approve_cloud(model, [])
            with self.assertRaisesRegex(network.OfflineError, "OpenAI was not"):
                providers.request("OpenAI", "/v1", {"a": 1})
            node = Node("box", "http://127.0.0.1:8080/v1")
            request = node_transport._Request(node, None, None)
            with self.assertRaisesRegex(network.OfflineError, "Node box"):
                request.wait()
            self.assertFalse(web_check.web_ready())

    def test_sandboxes_of_the_app_are_accepted(self):
        plan = dependencies.Plan("node", ("/bin/x",), Path("/bin/x"), "")
        for text in (
            project_tests.profile(plan, self.home),
            compiled_tests._profile(self.home, "/opt/x/bin/rustc", self.home, "rust"),
        ):
            self.assertTrue(network._isolated(["sandbox-exec", "-p", text]))

    def test_tests_mcp_and_git_still_work(self):
        (self.home / "offline").touch()
        out = self.python("""
from pathlib import Path
import contextlib, io
from continuum_code.core.app import git_status
from continuum_code.execution import runner
from continuum_code.integrations.mcp import mcp_client
network.active()
with contextlib.redirect_stdout(io.StringIO()) as shown:
    ok, log = runner.test({"test_a.py": "import unittest\\nclass T(unittest.TestCase):\\n def test_a(self): pass\\n"})
    git_status(Path.cwd())
client = mcp_client.Client(); client.connect("demo", mcp_client.demo_source())
print(ok, bool(client.tools)); client.close()
""")
        self.assertEqual(out, ["True True"])

    def test_command(self):
        session = SimpleNamespace(
            model=SimpleNamespace(provider="OpenAI"), prompt_tokens=5
        )
        with (
            patch.object(network, "guard"),
            patch("builtins.print") as printed,
        ):
            network.command(session, "on", None)
            self.assertEqual((self.home / "offline").stat().st_mode & 0o777, 0o600)
            self.assertEqual(session.model.provider, "LM Studio")
            network.command(session, "off", lambda _: False)
            self.assertTrue(network._enabled())
            network.command(session, "off", lambda _: True)
            self.assertFalse(network._enabled())
            with (
                patch.dict(os.environ, CONTINUUM_OFFLINE="1"),
                self.assertRaisesRegex(ValueError, "Unset it"),
            ):
                network.command(session, "off", lambda _: True)
            with self.assertRaisesRegex(ValueError, "Use /offline"):
                network.command(session, "maybe", None)
        self.assertTrue(printed.called)


if __name__ == "__main__":
    unittest.main()
