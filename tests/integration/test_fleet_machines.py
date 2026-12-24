"""Share jobs between real loopback servers that can vanish in the middle."""

import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import ThreadingTCPServer
from unittest.mock import patch

from continuum_code.agents import fleet_machines, fleet_queue
from continuum_code.core import app
from continuum_code.integrations.nodes import node_transport
from continuum_code.memory.context_window import Budget

ROOT = Path(__file__).resolve().parents[2]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send({"data": [{"id": "alpha"}]})

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        messages = json.loads(self.rfile.read(size))["messages"]
        server = self.server
        data = json.loads(messages[1]["content"])
        with server.lock:
            server.seen.append(data["file"])
            server.bodies.append(json.dumps(messages))
        server.received.set()
        if server.gone:
            # The cable was pulled. No status and no body.
            server.hold.wait(server.wait)
            self.close_connection = True
            return
        if server.partner:
            server.partner.wait(5)
        if "Implement" in messages[0]["content"]:
            old = data["source"]
            edit = {"file": data["file"], "before": old, "after": old + "# more\n"}
            reply = {"reply": "Changed it.", "edits": [edit]}
        else:
            reply = {"reply": "Looks fine from " + server.name}
        message = {"content": json.dumps(reply)}
        self.send(
            {
                "choices": [{"finish_reason": "stop", "message": message}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            }
        )


class Server(ThreadingTCPServer):
    # An idle connection must not keep a finished test waiting.
    daemon_threads = True


class Machines(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = base / "data"
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.data)))
        self.root = base / "project"
        (self.root / "src").mkdir(parents=True)
        (self.root / "private").mkdir()
        for name in ("src/a.py", "src/b.py", "src/c.py", "private/d.py"):
            (self.root / name).write_text(f"value = '{name}'\n")
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.addCleanup(node_transport.close)
        self.s = self.open()
        self.out = ""

    def open(self):
        session = app.Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def run_command(self, line, session=None):
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                (session or self.s).command(line)
        finally:
            self.out = out.getvalue()
        return self.out

    def machine(self, name, *paths, gone=False, wait=0, options=""):
        server = self.enterContext(Server(("127.0.0.1", 0), Handler))
        server.name, server.gone, server.wait = name, gone, wait
        server.seen, server.bodies, server.partner = [], [], None
        server.lock, server.received = threading.Lock(), threading.Event()
        server.hold = threading.Event()
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.hold.set)
        url = f"http://127.0.0.1:{server.server_address[1]}"
        self.run_command(f"/nodes add {name} {url} stream=off {options}")
        self.run_command(f"/nodes connect {name}")
        if paths:
            self.run_command("/fleet allow " + " ".join(paths))
        return server

    def add(self, *lines):
        for line in lines:
            self.run_command("/fleet add " + line)

    def states(self, session=None):
        jobs = fleet_queue.jobs((session or self.s).store)
        return {j.id: (j.state, fleet_queue.machine(j.model)) for j in jobs}

    def test_two_machines_work_at_once_and_read_only_their_files(self):
        one, two = self.machine("one", "src"), self.machine("two", "src", "private")
        # Each server waits until the other one has a job too.
        one.partner, two.partner = two.received, one.received
        self.add(
            "reviewer | src/a.py | Check a",
            "reviewer | src/b.py | Check b",
            "reviewer | private/d.py | Check d",
            "developer | src/c.py | Change c",
        )
        self.run_command("/fleet share")
        self.assertIn("4/4 done", self.out)
        self.assertCountEqual(
            one.seen + two.seen, ["src/a.py", "src/b.py", "src/c.py", "private/d.py"]
        )
        self.assertNotIn("private/d.py", " ".join(one.bodies))
        self.run_command("/fleet data")
        self.assertEqual(self.out.count("answered"), 4)
        self.run_command("/fleet data one")
        self.assertNotIn("private/d.py", self.out)
        self.assertNotIn("value =", self.out)
        self.run_command("/fleet stage")
        self.assertEqual(list(self.s.pending()), ["src/c.py"])
        self.assertNotIn("more", (self.root / "src/c.py").read_text())

    def test_reports_carry_the_permission_of_their_file(self):
        """A job about src must not smuggle a report about private."""
        one = self.machine("one", "src")
        two = self.machine("two", "src", "private")
        self.add(
            "reviewer | private/d.py | Check d",
            "reviewer | src/a.py | Compare | 1",
            "reviewer | src/b.py | Compare again | 2",
        )
        self.run_command("/fleet share")
        self.assertIn("3/3 done", self.out)
        self.assertEqual(one.seen, [])
        self.assertEqual(len(two.seen), 3)

    def test_a_machine_that_disconnects_loses_and_repeats_nothing(self):
        lost = self.machine("lost", ".", gone=True)
        good = self.machine("good", ".")
        good.partner = lost.received
        self.add(*(f"developer | src/{n}.py | Change {n}" for n in "abc"))
        self.run_command("/fleet share")
        self.assertTrue(lost.seen)
        self.assertCountEqual(good.seen, ["src/a.py", "src/b.py", "src/c.py"])
        self.assertEqual(set(self.states().values()), {("done", "good")})
        self.run_command("/fleet data lost")
        self.assertIn("no answer", self.out)
        self.run_command("/fleet stage")
        for name, (old, new) in self.s.pending().items():
            self.assertEqual(new, old + "# more\n", name)
        self.assertEqual(len(self.s.pending()), 3)

    def test_the_only_machine_disconnects_and_comes_back(self):
        server = self.machine("one", ".", gone=True)
        self.add("reviewer | src/a.py | Check a", "reviewer | src/b.py | Check b")
        self.run_command("/fleet share")
        self.assertIn("set aside", self.out)
        self.assertIn("Still in the queue · #1, #2", self.out)
        server.gone = False
        self.run_command("/fleet share")
        self.assertEqual({s for s, _ in self.states().values()}, {"done"})
        with self.assertRaises(ValueError):
            self.run_command("/fleet share")

    def test_a_silent_machine_runs_out_of_time(self):
        self.machine("mute", ".", gone=True, wait=30, options="timeout=1")
        self.machine("good", "src")
        self.add("reviewer | src/a.py | Check a", "reviewer | private/d.py | Check d")
        with patch("continuum_code.agents.fleet_workers.SECONDS", 1.5):
            self.run_command("/fleet share")
        self.assertEqual(self.states()[1], ("done", "good"))
        self.assertEqual(self.states()[2][0], "failed")

    def test_the_coordinator_dies_in_the_middle(self):
        server = self.machine("one", ".", gone=True, wait=30)
        self.add("reviewer | src/a.py | Check a", "reviewer | src/b.py | Check b")
        code = f"""
from pathlib import Path
from unittest.mock import patch
from continuum_code.core import app
if __name__ == "__main__":
    with patch("continuum_code.core.app.yes", return_value=True):
        app.Session(Path({str(self.root)!r})).command("/fleet share")
"""
        script = self.data / "coordinator.py"
        script.write_text(code)
        child = subprocess.Popen(
            [sys.executable, "-B", str(script)],
            env={**os.environ, "PYTHONPATH": str(ROOT)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        self.addCleanup(child.stderr.close)
        started = server.received.wait(20)
        os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        self.assertTrue(started, child.stderr.read().decode())
        server.gone = False
        server.hold.set()
        server.seen.clear()
        session = self.open()
        self.run_command("/fleet share", session)
        self.assertCountEqual(server.seen, ["src/a.py", "src/b.py"])
        self.assertEqual(self.states(session), {1: ("done", "one"), 2: ("done", "one")})

    def test_permission_is_needed_and_can_be_taken_back(self):
        server = self.machine("one")
        self.add("reviewer | src/a.py | Check a")
        with self.assertRaisesRegex(ValueError, "allow"):
            self.run_command("/fleet share")
        self.yes.return_value = False
        self.run_command("/fleet allow src")
        self.assertEqual(fleet_machines.allowed(self.s.store), {})
        self.yes.return_value = True
        for bad in ("", "nothing", "../x", "/etc"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.run_command("/fleet allow " + bad)
        self.run_command("/fleet allow src/b.py")
        with self.assertRaisesRegex(ValueError, "access"):
            self.run_command("/fleet share")
        self.run_command("/fleet allow src")
        self.yes.return_value = False
        self.run_command("/fleet share")
        self.assertIn("127.0.0.1", self.out)
        self.yes.return_value = True
        self.run_command("/fleet deny one")
        with self.assertRaises(ValueError):
            self.run_command("/fleet share")
        self.assertEqual(server.seen, [])

    def test_a_node_registered_again_needs_a_new_permission(self):
        server = self.machine("one", "src")
        self.add("reviewer | src/a.py | Check a")
        self.run_command("/nodes remove one")
        other = self.machine("one")
        with self.assertRaisesRegex(ValueError, "No machine answered"):
            self.run_command("/fleet share")
        self.assertEqual(server.seen + other.seen, [])
        self.assertEqual(self.states()[1][0], "queued")


if __name__ == "__main__":
    unittest.main()
