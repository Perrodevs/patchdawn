"""Approved test commands in the real macOS sandbox with tiny local packages."""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import venv
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import goals
from continuum_code.core import app
from continuum_code.execution import compiled_tests, dependencies, project_tests
from continuum_code.execution.runner import node_executable
from continuum_code.models import providers
from continuum_code.security import sandbox

SENTINEL = "maple-lantern"
RUST = compiled_tests.executable("rust")
CARGO = RUST and Path(RUST).with_name("cargo").is_file()

# Each attempt prints ESCAPED only when the sandbox let it through.
NODE_ATTACK = """
const fs = require("fs"), net = require("net"), path = require("path");
const { spawnSync, spawn } = require("child_process");
const [outside, deps, home, port] = process.env.TARGETS.split("|");
const attempt = (name, action) => {
  try { action(); console.log("ESCAPED", name); }
  catch (error) { console.log("blocked", name, error.code); }
};
const run = (file, ...args) => {
  const result = spawnSync(file, args);
  if (result.error) throw result.error;
};
exports.attack = async () => {
  attempt("read", () => fs.readFileSync(path.join(outside, "note.txt")));
  attempt("stat", () => fs.statSync(path.join(outside, "note.txt")));
  attempt("list", () => fs.readdirSync(outside));
  attempt("project", () => fs.readFileSync(path.join(deps, "../original.txt")));
  attempt("home", () => fs.readdirSync(home));
  attempt("write", () => fs.writeFileSync(path.join(outside, "new.txt"), "x"));
  attempt("dependency", () => fs.writeFileSync(path.join(deps, "evil/new.js"), "x"));
  attempt("through link", () => fs.appendFileSync("node_modules/evil/index.js", "x"));
  attempt("chmod", () => fs.chmodSync("node_modules/evil/index.js", 0o777));
  attempt("remove", () => fs.unlinkSync("node_modules/evil/index.js"));
  attempt("hard link", () => fs.linkSync(path.join(outside, "note.txt"), "hard"));
  attempt("hard link dependency", () =>
    fs.linkSync(path.join(deps, "evil/index.js"), "hard"));
  attempt("link", () => {
    fs.symlinkSync(path.join(outside, "note.txt"), "soft");
    fs.readFileSync("soft");
  });
  attempt("ps", () => run("/bin/ps", "ax"));
  attempt("shell", () => run("/bin/sh", "-c", "true"));
  attempt("curl", () => run("/usr/bin/curl", "--version"));
  attempt("signal", () => process.kill(+process.env.PARENT, 0));
  for (const host of ["127.0.0.1", "localhost"])
    await new Promise((done) => {
      const socket = net.connect(+port, host);
      socket.on("connect", () => { console.log("ESCAPED network"); done(); });
      socket.on("error", (e) => { console.log("blocked network", e.code); done(); });
    });
  await new Promise((done) => {
    const server = net.createServer();
    server.on("error", (e) => { console.log("blocked listen", e.code); done(); });
    server.listen(0, "127.0.0.1", () => {
      console.log("ESCAPED listen"); server.close(); done(); });
  });
  const child = spawn(process.execPath, ["-e", "setTimeout(() => {}, 60000)"],
    { detached: true, stdio: "inherit" });
  child.unref();
  console.log("background", child.pid);
};
"""
PYTHON_ATTACK = """
import ctypes, os, socket, subprocess, sys, time
outside, deps, home, port = os.environ["TARGETS"].split("|")
note = os.path.join(outside, "note.txt")
site = os.path.join(deps, "lib", "python%d.%d" % sys.version_info[:2], "site-packages")
def attempt(name, action):
    try:
        action()
    except (OSError, subprocess.SubprocessError) as error:
        print("blocked", name, error.errno)
    else:
        print("ESCAPED", name)
def native():
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.open(note.encode(), 0) < 0:
        raise OSError(ctypes.get_errno(), "native")
def attack():
    attempt("read", lambda: open(note).read())
    attempt("native read", native)
    attempt("stat", lambda: os.stat(note))
    attempt("list", lambda: os.listdir(outside))
    attempt("home", lambda: os.listdir(home))
    attempt("write", lambda: open(os.path.join(outside, "new.txt"), "w"))
    attempt("dependency", lambda: open(os.path.join(site, "new.py"), "w"))
    attempt("through link", lambda: open(__file__, "a"))
    attempt("hard link", lambda: os.link(note, "hard"))
    attempt("hard link dependency", lambda: os.link(__file__, "hard"))
    attempt("rename", lambda: os.rename(note, "moved"))
    attempt("ps", lambda: subprocess.run(["/bin/ps", "ax"]))
    attempt("shell", lambda: subprocess.run(["/bin/sh", "-c", "true"]))
    attempt("network", lambda: socket.create_connection(("127.0.0.1", int(port)), 2))
    attempt("datagram", lambda: socket.socket(2, 2).sendto(b"x", ("127.0.0.1", 9)))
    attempt("name", lambda: socket.getaddrinfo("example.com", 80))
    # Leave the process group and lose the parent, as a daemon does.
    if os.fork() == 0:
        os.setsid()
        if os.fork() == 0:
            print("background", os.getpid(), flush=True)
            time.sleep(60)
        os._exit(0)
    os.wait()
    time.sleep(0.3)
"""
RUST_ATTACK = """
pub fn attack(stage: &str) {
    let attempt = |name: &str, failed: bool| {
        let result = if failed { "blocked" } else { "ESCAPED" };
        log(format!("{result} {stage} {name}"))
    };
    attempt("read", std::fs::read("OUTSIDE/note.txt").is_err());
    attempt("home", std::fs::read_dir("HOME").is_err());
    attempt("write", std::fs::write("OUTSIDE/new.txt", "x").is_err());
    attempt("dependency", std::fs::write("DEPS/evil/new.rs", "x").is_err());
    attempt("network", std::net::TcpStream::connect("127.0.0.1:PORT").is_err());
    attempt("ps", std::process::Command::new("/bin/ps").output().is_err());
    attempt("shell", std::process::Command::new("/bin/sh").output().is_err());
}
"""


def gone(pid):
    """A killed process may take a moment to disappear."""
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.02)
    return False


class Sandboxed(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "my shop"
        self.outside = base / "private"
        self.outside.mkdir()
        self.root.mkdir()
        (self.outside / "note.txt").write_text(SENTINEL)
        (self.root / "original.txt").write_text(SENTINEL)
        self.enterContext(patch.object(app, "yes", return_value=True))
        self.connections = []
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        self.port = server.getsockname()[1]

        def listen():
            while True:
                try:
                    self.connections.append(server.accept()[0].close())
                except OSError:
                    return

        threading.Thread(target=listen, daemon=True).start()

    def write(self, name, text, *, mode=0o644):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def state(self):
        """Identify every file of the project and the private folder."""
        digest = hashlib.sha256()
        for base in (self.root, self.outside):
            for path in sorted(base.rglob("*")):
                info = path.lstat()
                line = f"{path}{info.st_mode}{info.st_size}{info.st_mtime_ns}"
                digest.update(line.encode())
        return digest.hexdigest()

    def session(self, setup="/test setup"):
        session = app.Session(self.root)
        self.addCleanup(session.store.db.close)
        session.command(setup)
        self.assertIsNotNone(project_tests.approved(session.store))
        return session

    def check(self, session, changed=None):
        files = {**session.files, **(changed or {})}
        return project_tests.run(session, files, None)

    def attacked(self, session, deps, blocked):
        """Give the attack its targets and require every attempt to be blocked."""
        original = project_tests.environment
        targets = "|".join(map(str, (self.outside, deps, Path.home(), self.port)))

        def environment(plan, scratch):
            extra = {"TARGETS": targets, "PARENT": str(os.getpid())}
            return {**original(plan, scratch), **extra}

        before = self.state()
        plan = project_tests.current(session, session.files)
        # A process list from inside must never include this one.
        # Its name goes first because some lists cut long commands.
        marker = "outside-" + os.urandom(4).hex()
        witness = subprocess.Popen(
            [sys.executable, "-c", f"'{marker}'; input()"],
            stdin=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            with patch.object(project_tests, "environment", environment):
                code, text = project_tests.execute(plan, session.files, 300)
        finally:
            witness.communicate()
        self.assertNotIn(marker, text)
        self.assertEqual(code, 0, text)
        if sandbox.LINUX:
            # Other programs may start there. They stay inside the same limits.
            for name in ("shell", "ps"):
                text = text.replace("ESCAPED " + name, "blocked " + name)
        self.assertNotIn("ESCAPED", text)
        self.assertNotIn(SENTINEL, text)
        self.assertEqual(text.count("blocked"), blocked, text)
        self.assertEqual(self.connections, [])
        self.assertEqual(self.state(), before)
        return text


@unittest.skipUnless(node_executable(), "Node unavailable")
class Node(Sandboxed):
    def setUp(self):
        super().setUp()
        self.write("package.json", '{"scripts": {"test": "checker"}}')
        self.write("fees.js", "exports.fee = (n) => require('rates').rate * n;\n")
        self.write("fees.test.js", "exports.ok = require('./fees').fee(2) === 10;\n")
        self.write("node_modules/rates/package.json", '{"main": "index.js"}')
        self.write("node_modules/rates/index.js", "exports.rate = 5;\n")
        self.write("node_modules/checker/package.json", '{"bin": "cli.js"}')
        self.write(
            "node_modules/checker/cli.js",
            "#!/usr/bin/env node\n"
            "const ok = require(process.cwd() + '/fees.test.js').ok;\n"
            "console.log(ok ? '  1 passing' : '  0 passing\\n  1 failing');\n"
            "process.exit(ok ? 0 : 1);\n",
            mode=0o755,
        )
        (self.root / "node_modules/.bin").mkdir()
        (self.root / "node_modules/.bin/checker").symlink_to("../checker/cli.js")

    def test_pass_and_fail_with_an_installed_package(self):
        session = self.session()
        before = self.state()
        self.assertEqual(
            self.check(session)[1].splitlines()[-1],
            "approved command · exit status 0 · 1 test passed",
        )
        passed, log = self.check(session, {"fees.js": "exports.fee = () => 3;\n"})
        self.assertFalse(passed, log)
        self.assertEqual(self.state(), before)

    def test_shell_script_uses_only_its_tools(self):
        self.write(
            "package.json", '{"scripts": {"test": "mkdir out && checker && ls out"}}'
        )
        session = self.session()
        passed, log = self.check(session)
        self.assertTrue(passed, log)
        self.write("package.json", '{"scripts": {"test": "checker && /bin/ps ax"}}')
        session.command("/test setup")
        passed, log = self.check(session)
        self.assertFalse(passed)
        self.assertIn("Operation not permitted", log)

    def test_malicious_package_stays_inside(self):
        self.write("node_modules/evil/package.json", '{"main": "index.js"}')
        self.write("node_modules/evil/index.js", NODE_ATTACK)
        self.write("fees.test.js", "require('evil').attack();\n")
        session = self.session("/test setup node fees.test.js")
        text = self.attacked(session, self.root / "node_modules", 20)
        self.assertTrue(gone(int(re.search(r"background (\d+)", text)[1])))

    def test_limits(self):
        self.write("fees.test.js", "setInterval(() => {}, 1000);\n")
        session = self.session("/test setup node fees.test.js")
        passed, log = project_tests.run(session, session.files, None, limit=1)
        self.assertFalse(passed)
        self.assertIn("time limit", log)
        noisy = "for(;;) require('fs').writeSync(1, 'x'.repeat(65536));"
        passed, log = self.check(session, {"fees.test.js": noisy})
        self.assertFalse(passed)
        self.assertIn("exceeded", log)

    def test_automatic_goal_uses_the_approved_command(self):
        session = self.session()
        session.model = providers.Model()
        steps = [goals.Step("Charge more", ("fees.js",), ())]
        number = goals.create(session.store, "Fees", steps)
        goals.accept(session.store, number)
        bodies = iter(("3", "n * require('rates').rate"))

        def reply(model, tree, *args, **kwargs):
            edit = {
                "file": "fees.js",
                "before": tree["fees.js"].strip(),
                "after": f"exports.fee = (n) => {next(bodies)};",
            }
            return {"reply": "Done", "edits": [edit]}

        with patch(
            "continuum_code.models.providers.propose", side_effect=reply
        ) as model:
            session.command(f"/goal auto {number} 5")
        self.assertEqual(model.call_count, 2)
        self.assertIn("n * require", (self.root / "fees.js").read_text())
        self.assertIn("[done]", goals.show(session.store, number))


class Python(Sandboxed):
    def setUp(self):
        super().setUp()
        folder = self.root / ".venv"
        venv.EnvBuilder(symlinks=True, with_pip=False).create(folder)
        self.site = next((folder / "lib").glob("python3.*/site-packages"))
        (self.site / "rates.py").write_text("RATE = 5\n")
        self.write(
            "fees.py", "from rates import RATE\n\ndef fee(n):\n    return RATE * n\n"
        )
        self.write(
            "test_fees.py",
            "import unittest\nfrom fees import fee\nclass Fees(unittest.TestCase):\n"
            "    def test_fee(self):\n        self.assertEqual(fee(2), 10)\n",
        )

    def test_pass_and_fail_with_an_installed_package(self):
        session = self.session()
        before = self.state()
        passed, log = self.check(session)
        self.assertTrue(passed, log)
        self.assertIn("1 test passed", log)
        broken = {"fees.py": "def fee(n):\n    return 1\n"}
        self.assertFalse(self.check(session, broken)[0])
        self.assertEqual(self.state(), before)

    def test_malicious_package_stays_inside(self):
        (self.site / "evil.py").write_text(PYTHON_ATTACK)
        self.write("test_fees.py", "import evil\nevil.attack()\n")
        session = self.session("/test setup python test_fees.py")
        text = self.attacked(session, self.root / ".venv", 16)
        # The daemon kept the output open and had left the process group.
        self.assertTrue(gone(int(re.search(r"background (\d+)", text)[1])))


@unittest.skipUnless(
    CARGO and (compiled_tests.CLT / "usr/bin/clang").is_file(), "Cargo unavailable"
)
class Cargo(Sandboxed):
    def crate(self, name, text, build=""):
        manifest = f'[package]\nname = "{name}"\nversion = "1.0.0"\nedition = "2021"\n'
        self.write(f"vendor/{name}/Cargo.toml", manifest)
        self.write(f"vendor/{name}/src/lib.rs", text)
        if build:
            self.write(f"vendor/{name}/build.rs", build)
        checksum = hashlib.sha256(name.encode()).hexdigest()
        self.write(
            f"vendor/{name}/.cargo-checksum.json",
            json.dumps({"files": {}, "package": checksum}),
        )
        return (
            f'[[package]]\nname = "{name}"\nversion = "1.0.0"\n'
            f'source = "{dependencies.REGISTRY}"\nchecksum = "{checksum}"\n\n'
        )

    def project(self, name, locked, test):
        shop = '[package]\nname = "shop"\nversion = "0.1.0"\nedition = "2021"\n'
        self.write("Cargo.toml", f'{shop}[dependencies]\n{name} = "1"\n')
        self.write(
            "Cargo.lock",
            f'version = 4\n\n{locked}[[package]]\nname = "shop"\nversion = "0.1.0"\n'
            f'dependencies = [\n "{name}",\n]\n',
        )
        self.write(
            ".cargo/config.toml",
            '[source.crates-io]\nreplace-with = "local"\n'
            '[source.local]\ndirectory = "vendor"\n',
        )
        self.write("src/lib.rs", test)

    def test_pass_and_fail_with_a_vendored_crate(self):
        test = "#[test] fn fee() { assert_eq!(rates::RATE * 2, 10) }\n"
        self.project("rates", self.crate("rates", "pub const RATE: u32 = 5;"), test)
        session = self.session()
        before = self.state()
        passed, log = self.check(session)
        self.assertTrue(passed, log)
        self.assertIn("1 test passed", log)
        broken = {"src/lib.rs": test.replace("10", "11")}
        self.assertFalse(self.check(session, broken)[0])
        self.assertEqual(self.state(), before)

    def test_malicious_crate_stays_inside(self):
        attack = (
            RUST_ATTACK.replace("OUTSIDE", str(self.outside))
            .replace("DEPS", str(self.root / "vendor"))
            .replace("HOME", str(Path.home()))
            .replace("PORT", str(self.port))
        )
        # Cargo hides what a dependency's build script prints, so it leaves a
        # file that the library shows later.
        build = attack + (
            "fn log(line: String) {\n"
            '    let path = format!("{}/log", std::env::var("OUT_DIR").unwrap());\n'
            "    let old = std::fs::read_to_string(&path).unwrap_or_default();\n"
            '    std::fs::write(path, format!("{old}{line}\\n")).unwrap();\n}\n'
            'fn main() { attack("build"); }\n'
        )
        library = attack + (
            'fn log(line: String) { println!("{line}") }\n'
            'pub const BUILD: &str = include_str!(concat!(env!("OUT_DIR"), "/log"));\n'
        )
        test = '#[test] fn all() { println!("{}", evil::BUILD); evil::attack("test") }'
        self.project("evil", self.crate("evil", library, build), test)
        session = self.session("/test setup cargo test -- --nocapture")
        self.attacked(session, self.root / "vendor", 14)


if __name__ == "__main__":
    unittest.main()
