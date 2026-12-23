"""Verify native upgrades and failure recovery in a disposable installation."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.execution import compiled_tests

RUSTC = compiled_tests.executable("rust")


@unittest.skipUnless(RUSTC, "Rust compiler unavailable")
class NativeInstallation(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = root / "Test account"
        self.binary = home / ".local/bin/continuum"
        self.enterContext(patch.dict(os.environ, HOME=str(home)))
        self.enterContext(
            patch.object(
                install, "compile_index", partial(install.compile_index, compiler=RUSTC)
            )
        )
        source = root / "source"
        source.mkdir()
        self.rust = source / install.RUST_SOURCE
        for name in [
            install.RUST_SOURCE,
            *(f"{module}.py" for module in install.MODULES),
        ]:
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(install.SOURCE / name, source / name)
        self.enterContext(patch.object(install, "SOURCE", source))

    def install_native(self):
        install.install(self.binary, native=True)
        install.check(self.binary)
        digest = install._native(self.binary)
        self.assertTrue(digest)
        lib = install.library(self.binary, digest)
        self.assertCountEqual(self.binary.parent.iterdir(), [self.binary, lib])
        return lib

    def test_repeat_update_and_remove(self):
        lib = self.install_native()
        initial = self.binary.read_bytes()
        self.assertEqual(lib, self.install_native())
        self.assertEqual(self.binary.read_bytes(), initial)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                (
                    "import sys; sys.path.insert(0, sys.argv[1]); from continuum_code.workspace import native_index; "
                    "assert native_index.tokens('x ' * 150, 'web') == [('x', None, 1)] * 150"
                ),
                str(self.binary),
            ],
            check=True,
            timeout=10,
        )
        with self.rust.open("a") as source:
            source.write('\n#[no_mangle] pub extern "C" fn new_version() {}\n')
        updated = self.install_native()
        self.assertNotEqual(updated, lib)
        self.assertFalse(lib.exists())
        install.install(self.binary, remove=True)
        self.assertEqual(list(self.binary.parent.iterdir()), [])

    def test_failed_replace_preserves_command_and_reused_library(self):
        install.install(self.binary)
        previous = self.binary.read_bytes()
        with (
            patch.object(os, "replace", side_effect=OSError("replace failed")),
            self.assertRaisesRegex(OSError, "replace failed"),
        ):
            install.install(self.binary, native=True)
        self.assertEqual(self.binary.read_bytes(), previous)
        self.assertEqual(list(self.binary.parent.iterdir()), [self.binary])
        lib = self.install_native()
        with (
            patch.object(os, "replace", side_effect=OSError("replace failed")),
            self.assertRaisesRegex(OSError, "replace failed"),
        ):
            install.install(self.binary, native=True)
        install.check(self.binary)
        install.install(self.binary)
        self.assertFalse(lib.exists())
        install.check(self.binary)

    def test_tamper_check_and_removal_leave_modified_library_alone(self):
        lib = self.install_native()
        lib.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "modified Rust"):
            install.check(self.binary)
        install.install(self.binary, remove=True)
        self.assertFalse(self.binary.exists())
        self.assertEqual(lib.read_bytes(), b"replaced")
