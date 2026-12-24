"""Launch real zipapps on a disposable terminal while replacing their files."""

import fcntl
import os
import pty
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.execution import compiled_tests

RUSTC = compiled_tests.executable("rust")


class LiveUpgrade(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = root / "Empty project"
        self.project.mkdir()
        self.binary = root / "Test account/.local/bin/continuum"
        self.env = {
            "HOME": str(self.binary.parents[2]),
            "PATH": "/usr/bin:/bin",
            "CONTINUUM_HOME": str(root / "state"),
            "LANG": "en_US.UTF-8",
            "NO_COLOR": "1",
            "CONTINUUM_SIMPLE": "1",
        }
        self.source = root / "source"
        for module in install.MODULES:
            dest = self.source / (module + ".py")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(install.SOURCE / (module + ".py"), dest)
        self.enterContext(patch.dict(os.environ, self.env))
        self.enterContext(patch.object(install, "SOURCE", self.source))

    def update(self):
        # Shift compressed offsets and give the new late import a unique message.
        module = self.source / "continuum_code/agents/fleet.py"
        module.write_text(module.read_text().replace("/fleet add ROLE", "SECOND BUILD"))
        install.install(self.binary)

    @contextmanager
    def session(self, interrupt=None):
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen(
                [str(self.binary)],
                cwd=self.project,
                env=self.env,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
            )
        finally:
            os.close(slave)
        output = bytearray()

        def expect(text, command=None):
            if command is not None:
                os.write(master, (command + "\n").encode())
            deadline = time.monotonic() + 10
            while text.encode() not in output:
                wait = max(0, deadline - time.monotonic())
                if not wait or not select.select([master], [], [], wait)[0]:
                    break
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                output.extend(data)
            self.assertIn(text.encode(), output, output.decode(errors="replace"))
            del output[: output.index(text.encode()) + len(text.encode())]

        try:
            expect("Project › ")
            expect("Mode › ", "2")
            expect("❯ ", "3")
            yield expect
            if interrupt:
                process.send_signal(interrupt)
                code = process.wait(timeout=10)
                self.assertEqual(code, -9 if interrupt == signal.SIGKILL else 129)
                return
            expect("Tokens ·", "/exit")
            self.assertEqual(process.wait(timeout=10), 0)
        finally:
            os.close(master)
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)

    def test_late_import_after_update(self):
        install.install(self.binary)
        with self.session() as old:
            self.update()
            old("/fleet add ROLE", "/fleet")
            with self.session() as new:
                new("SECOND BUILD", "/fleet")
        self.assertFalse(list(self.project.iterdir()))

    def test_remove_before_exit(self):
        install.install(self.binary)
        with self.session():
            install.install(self.binary, remove=True)
            self.assertFalse(self.binary.exists())

    def test_legacy_session_must_close_before_replacement(self):
        entry = self.source / "continuum_code/__main__.py"
        current = entry.read_bytes()
        entry.write_text("from continuum import main\nraise SystemExit(main())\n")
        with patch.object(install, "PINNED", b""):
            install.install(self.binary)
        entry.write_bytes(current)
        previous = self.binary.read_bytes()
        with self.session() as old:
            for remove in (False, True):
                with self.assertRaisesRegex(ValueError, "Close all older"):
                    install.install(self.binary, remove=remove)
                self.assertEqual(self.binary.read_bytes(), previous)
            old("/fleet add ROLE", "/fleet")
        install.install(self.binary)
        install.check(self.binary)

    @unittest.skipUnless(RUSTC, "Rust compiler unavailable")
    def test_native_helper_survives_python_only_upgrade(self):
        rust = self.source / install.RUST_SOURCE
        rust.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[2] / install.RUST_SOURCE, rust)
        module = self.source / "continuum_code/agents/fleet.py"
        with module.open("a") as file:
            file.write(
                "\nfrom continuum_code.workspace import native_index\n"
                "print('backend active', native_index.backend() is not None)\n"
            )
        with patch.object(
            install, "compile_index", partial(install.compile_index, compiler=RUSTC)
        ):
            install.install(self.binary, native=True)
        lib = install.library(self.binary, install._native(self.binary))
        # Probe the real native backend on first import without contacting a provider.
        with self.session() as old:
            self.update()
            self.assertFalse(lib.exists())
            old("backend active True", "/fleet")

    @property
    def runtime(self):
        place = "Library/Application Support/Continuum Code/Runtime"
        if sys.platform != "darwin":
            place = ".local/state/patchdawn/runtime"
        return self.binary.parents[2] / place

    def test_window_close_releases_snapshot(self):
        install.install(self.binary)
        with self.session(signal.SIGHUP):
            self.assertEqual(len(list(self.runtime.iterdir())), 1)
        self.assertEqual(list(self.runtime.iterdir()), [])

    def close_window(self, busy=False):
        """Close a full-screen terminal for real, instead of only sending SIGHUP."""
        if busy:
            module = self.source / "continuum_code/agents/fleet.py"
            with module.open("a") as file:
                file.write(
                    "\nimport time\n"
                    "from continuum_code.terminal import console_view\n"
                    "with console_view.working('Waiting'):\n"
                    "    print('BLOCKED HERE', flush=True)\n"
                    "    time.sleep(60)\n"
                )
        install.install(self.binary)
        env = {**self.env, "TERM": "xterm-256color"}
        del env["CONTINUUM_SIMPLE"], env["NO_COLOR"]
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("4H", 40, 120, 0, 0))
        try:
            process = subprocess.Popen(
                [str(self.binary)],
                cwd=self.project,
                env=env,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
                # Closing the window only hangs up its controlling terminal.
                preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0),  # noqa: PLW1509
            )
        finally:
            os.close(slave)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.kill)
        output = bytearray()
        steps = [("Project ›", "2\r"), ("Mode ›", "3\r"), ("Type a message", "")]
        if busy:
            steps[-1] = ("Type a message", "/fleet\r")
            steps.append(("BLOCKED HERE", ""))
        try:
            for text, answer in steps:
                deadline = time.monotonic() + 10
                while text.encode() not in output:
                    wait = max(0, deadline - time.monotonic())
                    ready = select.select([master], [], [], wait)[0]
                    self.assertTrue(ready, output[-2000:].decode(errors="replace"))
                    output.extend(os.read(master, 65536))
                output.clear()
                os.write(master, answer.encode())
            self.assertEqual(len(list(self.runtime.iterdir())), 1)
        finally:
            os.close(master)
        self.assertEqual(process.wait(timeout=10), 129)
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_closed_window_ends_an_idle_session(self):
        self.close_window()

    def test_closed_window_ends_a_busy_session(self):
        self.close_window(busy=True)

    def test_reap_only_abandoned_session(self):
        install.install(self.binary)
        with self.session() as active:
            (original,) = self.runtime.iterdir()
            with self.session(signal.SIGKILL):
                pass
            self.assertEqual(len(list(self.runtime.iterdir())), 2)
            keep = self.runtime / "run-12345678"
            keep.mkdir(mode=0o700)
            (keep / "notes").write_text("keep")
            link = self.runtime / "run-abcdefgh"
            link.symlink_to(keep)
            with self.session():
                self.assertEqual(len(list(self.runtime.iterdir())), 4)
            self.assertEqual(set(self.runtime.iterdir()), {original, keep, link})
            active("/fleet add ROLE", "/fleet")
            self.assertEqual((keep / "notes").read_text(), "keep")

    def test_reap_incomplete_startup(self):
        install.install(self.binary)
        self.runtime.mkdir(mode=0o700, parents=True)
        installed = self.binary.read_bytes()
        folders = {}
        for name, data in {
            "abandon1": None,
            "starting": None,
            "nocopied": b"",
            "halfcopy": installed[: len(installed) // 2],
            "personal": installed[:100] + b"personal notes",
        }.items():
            folder = folders[name] = self.runtime / f"run-{name}"
            folder.mkdir(mode=0o700)
            if data is not None:
                (folder / "continuum").write_bytes(data)
        # Another session may sit between creating its directory and locking it.
        old = time.time() - 7200
        os.utime(folders["abandon1"], (old, old))
        with self.session():
            left = {folder for folder in folders.values() if folder.exists()}
            self.assertEqual(left, {folders["starting"], folders["personal"]})

    def test_unrecognized_archive_is_never_reaped(self):
        install.install(self.binary)
        keep = self.runtime / "run-12345678"
        self.runtime.mkdir(mode=0o700, parents=True)
        keep.mkdir(mode=0o700)
        path = keep / "continuum"
        path.write_bytes(b"personal file")
        with self.session():
            self.assertEqual(path.read_bytes(), b"personal file")
