"""The optional container, against a stand-in for Apple's tool.

The stand-in checks what PatchDawn asks for. It cannot prove that a real machine
is isolated. Set PATCHDAWN_TEST_IMAGE to an image with Python to run the hostile
project inside a real container as well.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import container, project_tests, runner
from continuum_code.security import network

ROOT = Path(__file__).resolve().parents[2]
FAKE = """#!%s -IB
import json, os, subprocess, sys
from pathlib import Path
state = Path(%r)
args = sys.argv[1:]
with open(state / "calls", "a") as log:
    log.write(json.dumps(args) + "\\n")
if args[:2] == ["system", "status"]:
    sys.exit((state / "stopped").exists())
if args[:2] == ["image", "inspect"]:
    if args[2] != "python:slim":
        sys.exit("Error: image not found")
    digest = "sha256:" + (state / "digest").read_text() * 64
    linux = {"os": "linux", "architecture": "arm64"}
    others = {"os": "linux", "architecture": "amd64"}
    print(json.dumps([{"id": "x", "variants": [
        {"platform": linux, "digest": digest},
        {"platform": others, "digest": "sha256:" + "b" * 64}]}]))
elif args[0] == "run":
    if (state / "broken").exists():
        sys.exit("Error: no kernel")
    value = lambda name: args[args.index(name) + 1]
    Path(value("--cidfile")).write_text(value("--name"))
    mount = dict(p.split("=") for p in value("--mount").split(","))
    entry = value("--entrypoint")
    command = args[args.index("python:slim") + 1:]
    entry = {"python3": sys.executable}.get(entry, entry)
    sys.exit(subprocess.run([entry, *command], cwd=mount["source"]).returncode)
elif args[0] == "inspect":
    sys.exit(1)
"""
SUM = {
    "sums.py": "def add(a, b):\n    return a + b\n",
    "test_sums.py": (
        "import unittest\nfrom sums import add\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n"
    ),
}
# Each method must stop every one of these, or say so by failing.
HOSTILE = """import os, socket, unittest
from pathlib import Path

class T(unittest.TestCase):
    def test_network(self):
        with self.assertRaises(OSError):
            socket.create_connection(("192.0.2.1", 443), 2)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", %d), 2)

    def test_private_file(self):
        with self.assertRaises(OSError):
            Path(%r).read_text()

    def test_write_outside(self):
        for place in (%r, "/usr/planted"):
            with self.assertRaises(OSError):
                Path(place).write_text("planted")

    def test_environment(self):
        self.assertNotIn("PATCHDAWN_SECRET", os.environ)
"""


class Containers(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.state, self.root = base / "state", base / "project"
        self.state.mkdir()
        self.root.mkdir()
        for name, text in SUM.items():
            (self.root / name).write_text(text)
        (self.state / "digest").write_text("a")
        self.tool = base / "container"
        self.tool.write_text(FAKE % (sys.executable, str(self.state)))
        self.tool.chmod(0o755)
        for module in (network, container):
            self.enterContext(patch.object(module, "CONTAINERS", (str(self.tool),)))
        self.enterContext(
            patch.object(container.platform, "machine", return_value="arm64")
        )
        self.yes = self.enterContext(patch.object(app, "yes", return_value=True))
        self.out = StringIO()
        self.enterContext(redirect_stdout(self.out))
        self.s = app.Session(self.root)
        self.addCleanup(self.s.store.db.close)

    def calls(self, word):
        lines = (self.state / "calls").read_text().splitlines()
        return [c for c in map(json.loads, lines) if c[0] == word]

    def test_off_by_default_and_optional(self):
        (self.state / "calls").touch()
        self.s.command("/test")
        self.assertFalse(self.calls("run"))
        self.assertTrue(self.s.history[-1]["test_result"])
        with patch.object(container, "CONTAINERS", ()):
            self.s.command("/container")
            self.assertIn("not installed", self.out.getvalue())
            with self.assertRaisesRegex(ValueError, "not installed"):
                self.s.command("/container use python:slim")

    def test_built_in_tests_run_with_every_limit(self):
        self.s.command("/container use python:slim")
        self.s.command("/test")
        self.assertIn("no network", self.yes.call_args.args[0])
        self.assertTrue(self.s.history[-1]["test_result"])
        run = self.calls("run")[-1]
        self.assertEqual(run[:3], ["run", "--network", "none"])
        options = run[: run.index("python:slim")]
        for flag in ("--rm", "--read-only"):
            self.assertIn(flag, options)
        for flag, value in (
            ("--cap-drop", "ALL"),
            ("--cpus", "2"),
            ("--memory", "2G"),
            ("--user", f"{os.getuid()}:{os.getgid()}"),
            ("--entrypoint", "python3"),
        ):
            self.assertEqual(options[options.index(flag) + 1], value)
        self.assertEqual(options.count("--mount"), 1)
        source = options[options.index("--mount") + 1]
        self.assertNotIn(str(self.root), source)
        self.assertNotIn(str(Path.home()), " ".join(run))
        for flag in ("--ssh", "--volume", "-v", "--publish", "--publish-socket"):
            self.assertNotIn(flag, options)
        name = options[options.index("--name") + 1]
        self.assertEqual(self.calls("delete")[-1], ["delete", "--force", name])

    def test_failing_tests_fail_and_changed_lines_are_measured(self):
        self.s.command("/container use python:slim")
        self.s.files["sums.py"] = "def add(a, b):\n    return a - b\n"
        self.s.command("/test")
        self.assertFalse(self.s.history[-1]["test_result"])
        reached = runner.Reached({"sums.py": [2]})
        passed, _ = container.run(self.s, self.s.files, reached=reached)
        self.assertFalse(passed)
        self.assertEqual(reached.missed, {"sums.py": []})

    def test_own_command_and_fewer_tests(self):
        command = f"/container use python:slim -- {sys.executable} -m unittest -v"
        self.s.command(command)
        self.assertEqual(project_tests.suites(self.s, {}), ["approved command"])
        self.assertTrue(container.run(self.s, self.s.files)[0])
        fewer = {**self.s.files, "sums.py": "import sys\nprint('Ran 0 tests in 1s')\n"}
        fewer["sums.py"] += "print('OK')\nsys.stdout.flush()\nimport os\nos._exit(0)\n"
        passed, log = container.run(self.s, fewer)
        self.assertFalse(passed)
        self.assertIn("no test passed", log)

    def test_nothing_runs_when_something_is_wrong_and_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "never downloads"):
            self.s.command("/container use ghost:latest")
        self.s.command("/container use python:slim")
        with patch.object(runner, "run_suite") as builtin, patch.object(app, "test"):
            for name, text, message in (
                ("stopped", "", "service is stopped"),
                ("digest", "c", "changed since you approved"),
                ("broken", "", "did not start"),
            ):
                with self.subTest(name):
                    (self.state / name).write_text(text)
                    with self.assertRaisesRegex(ValueError, message):
                        container.run(self.s, self.s.files)
                    (self.state / name).unlink()
                    (self.state / "digest").write_text("a")
            with (
                patch.object(container, "CONTAINERS", ()),
                self.assertRaisesRegex(ValueError, "not installed"),
            ):
                container.run(self.s, self.s.files)
            builtin.assert_not_called()

    def test_approval_is_needed_and_off_goes_back(self):
        self.yes.return_value = False
        self.s.command("/container use python:slim")
        self.assertIsNone(container.choice(self.s.store))
        self.yes.return_value = True
        self.s.command("/container use python:slim")
        self.assertIsNotNone(container.choice(self.s.store))
        self.s.command("/container off")
        self.assertIsNone(container.choice(self.s.store))

    def test_odd_images_and_commands_are_refused(self):
        for text in (
            "use --ssh",
            "use -v/:/x",
            "use python:slim --ssh",
            "use python:slim -- ",
            "use py,thon",
            "use a 'b",
            "use",
            "delete",
        ):
            with self.subTest(text), self.assertRaises(ValueError):
                self.s.command("/container " + text)
        self.assertIsNone(container.choice(self.s.store))

    def test_a_run_past_the_limit_is_stopped_and_deleted(self):
        self.s.command("/container use python:slim")
        slow = {**SUM, "sums.py": "import time\ntime.sleep(4)\n"}
        start = time.monotonic()
        passed, log = container.run(self.s, slow, limit=1)
        self.assertLess(time.monotonic() - start, 3.5)
        self.assertFalse(passed)
        self.assertIn("time limit", log)
        self.assertTrue(self.calls("delete"))

    def test_the_machine_is_deleted_when_patchdawn_is_killed(self):
        code = (
            "import os, signal\nfrom continuum_code.execution import container as c\n"
            f"with c._watched({str(self.tool)!r}, 'patchdawn-x'):\n"
            "    os.kill(os.getpid(), signal.SIGKILL)\n"
        )
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False)
        for _ in range(50):
            if (self.state / "calls").exists() and self.calls("delete"):
                break
            time.sleep(0.1)
        self.assertEqual(self.calls("delete")[0], ["delete", "--force", "patchdawn-x"])
        (self.state / "calls").unlink()
        with container._watched(str(self.tool), "patchdawn-x"):
            pass
        time.sleep(0.3)
        self.assertFalse((self.state / "calls").exists())

    def test_offline_mode_accepts_only_machines_without_a_network(self):
        path = str(self.tool)
        good = ["run", "--network", "none", "--rm", "x"]
        for args, expected in (
            (good, True),
            (["image", "inspect", "x"], True),
            (["system", "status"], True),
            (["run", "x"], False),
            (["run", "--network", "default", "x"], False),
            ([*good[:3], "--network", "default", "x"], False),
            ([*good[:3], "--ssh", "x"], False),
            (["image", "pull", "x"], False),
            (["system", "start"], False),
        ):
            self.assertEqual(network._program(path, [path, *args]), expected, args)
        shell = ["/bin/sh", "-c", network.WATCH, path, "patchdawn-x"]
        self.assertTrue(network._program("/bin/sh", shell))
        for index, value in ((2, "curl example.com"), (3, "/usr/bin/curl")):
            changed = [*shell[:index], value, *shell[index + 1 :]]
            self.assertFalse(network._program("/bin/sh", changed))


class Hostile(unittest.TestCase):
    """One project with the same attempts against each method."""

    def setUp(self):
        import socket

        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, PATCHDAWN_SECRET="private"))
        self.enterContext(redirect_stdout(StringIO()))
        server = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        self.private, self.planted = base / "private", base / "planted"
        self.private.write_text("secret")
        port = server.getsockname()[1]
        code = HOSTILE % (port, str(self.private), str(self.planted))
        self.files = {"test_hostile.py": code}

    def result(self, passed, log):
        self.assertTrue(passed, log)
        self.assertIn("Ran 4 tests", log)
        self.assertFalse(self.planted.exists())

    def test_macos_sandbox(self):
        self.result(*runner.test(self.files))

    @unittest.skipUnless(
        os.environ.get("PATCHDAWN_TEST_IMAGE") and container.tool(),
        "needs Apple's container tool and PATCHDAWN_TEST_IMAGE",
    )
    def test_real_container(self):
        image = os.environ["PATCHDAWN_TEST_IMAGE"]
        row = {"image": image, "digest": container.digest(image)}
        self.result(*container._suite(row, self.files, "unittest", None, 120))
        left = subprocess.run(
            [container.tool(), "list", "--all"], capture_output=True, check=True
        ).stdout
        self.assertNotIn(b"patchdawn-", left)


if __name__ == "__main__":
    unittest.main()
