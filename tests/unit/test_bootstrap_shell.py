"""The shell sees only fake Python executables and cannot reach the installer."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools/bootstrap/install.sh"


class Interpreter(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.bin = self.root / "python choices"
        self.bin.mkdir()

    def interpreter(self, name, *, compatible):
        exe = self.bin / name
        exe.write_text(
            "#!/bin/sh\n"
            '[ "$1" = "-I" ] && [ "$2" = "-B" ] || exit 9\n'
            'if [ "$3" = "-c" ]; then\n'
            '  case "$4" in *"(3,12)"*"(3,16)"*) ;; *) exit 9 ;; esac\n'
            f"  exit {0 if compatible else 1}\n"
            "fi\n"
            'printf "%s\\n%s\\n" "$0" "$3"\n'
        )
        exe.chmod(0o700)
        return exe

    def run_script(self):
        return subprocess.run(
            ["/bin/sh", str(SCRIPT)],
            cwd=self.root,
            env={
                "PATH": str(self.bin),
                "HOME": str(self.root),
                "CONTINUUM_HOME": str(self.root / "data"),
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_unavailable(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Nothing downloaded or installed", result.stderr)
        self.assertEqual(list(self.root.iterdir()), [self.bin])

    def test_missing(self):
        self.assert_unavailable()

    def test_too_old(self):
        self.interpreter("python3", compatible=False)
        self.assert_unavailable()

    def test_supported_default(self):
        python = self.interpreter("python3", compatible=True)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [str(python), str(SCRIPT.with_name("bootstrap.py"))],
        )

    def test_finds_supported_version_even_if_default_is_old(self):
        self.interpreter("python3", compatible=False)
        self.interpreter("python3.15", compatible=False)
        python = self.interpreter("python3.14", compatible=True)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], str(python))
