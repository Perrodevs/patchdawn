"""Exercise the exact README shell command with a local release fixture."""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from package_macos import NAME, SOURCE, package


class InstallLine(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.line = next(line for line in (SOURCE / "README.md").read_text().splitlines()
                         if line.startswith("( set -e; p="))
        self.env = dict(HOME=str(self.root), CONTINUUM_HOME=str(self.root / "data"),
                        PATH=f"{self.root}:{os.environ['PATH']}")
        self.target = self.root / ".local/bin/patchdawn"

    def shell(self, curl):
        stub = self.root / "curl"
        stub.write_text("#!/bin/sh\n" + curl + "\n")
        stub.chmod(0o700)
        return subprocess.run(["/bin/sh", "-c", self.line], env=self.env, cwd=self.root,
                              text=True, capture_output=True)

    def test_install_and_replace(self):
        archive = package(self.root / "build")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        # The README names the published release. Its digest only exists once that
        # ZIP is built, so the line may name an older version than this checkout.
        published = set(re.findall(r"PatchDawn-\d+\.\d+\.\d+", self.line))
        pinned = re.findall(r"\b[0-9a-f]{64}\b", self.line)
        self.assertEqual((len(published), len(pinned)), (1, 1))
        self.assertIn("/v" + min(published).removeprefix("PatchDawn-") + "/", self.line)
        self.line = self.line.replace(min(published), NAME).replace(pinned[0], digest)
        for attempt in range(2):
            result = self.shell(f'cp "{archive}" pd.zip')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(self.target.exists())
            for name in ("settings.json", "sessions.sqlite3"):
                path = self.root / "data" / name
                if attempt:
                    self.assertEqual(path.read_bytes(), b"keep")
                else:
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(b"keep")

    def test_damage(self):
        result = self.shell("echo broken > pd.zip")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256", result.stderr)
        self.assertFalse(self.target.exists())

    def test_offline(self):
        result = self.shell("exit 6")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conexión", result.stdout)
        self.assertFalse(self.target.exists())

    def test_missing_python(self):
        self.env["PATH"] = str(self.root)
        result = self.shell("exit 99")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Instala primero Python", result.stdout)
