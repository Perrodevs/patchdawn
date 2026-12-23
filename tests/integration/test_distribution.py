"""Exercise the installer with disposable source files and a private test home."""

import os
import shutil
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.memory.storage import Store


class Distribution(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = root / "Test account"
        self.binary = home / ".local/bin/continuum"
        state = home / ".local/share/continuum-code"
        self.enterContext(
            patch.dict(os.environ, HOME=str(home), CONTINUUM_HOME=str(state))
        )
        self.source = root / "source"
        self.source.mkdir()
        for name in install.MODULES:
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(install.SOURCE / f"{name}.py", self.source / f"{name}.py")
        self.enterContext(patch.object(install, "SOURCE", self.source))

    def test_build_ignores_source_timestamps(self):
        first = self.source.parent / "first"
        second = self.source.parent / "second"
        install.build(first)
        for module in self.source.rglob("*.py"):
            os.utime(module, (946684800, 946684800))
        install.build(second)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_symlinked_module_is_rejected(self):
        module = self.source / "continuum_code/memory/storage.py"
        original = module.rename(self.source.parent / "outside.py")
        module.symlink_to(original)
        with self.assertRaises(ValueError):
            install.build(self.source.parent / "output")

    def test_syntax_error_preserves_previous_install(self):
        install.install(self.binary)
        previous = self.binary.read_bytes()
        module = self.source / "continuum_code/memory/storage.py"
        module.write_text("def broken(:\n")
        with self.assertRaises(ValueError):
            install.build(self.source.parent / "output")
        with self.assertRaises(ValueError):
            install.install(self.binary)
        self.assertEqual(self.binary.read_bytes(), previous)
        self.assertTrue(os.access(self.binary, os.X_OK))

    def test_update_does_not_overwrite_a_concurrent_replacement(self):
        install.install(self.binary)
        replacement = self.binary.with_name("other")
        replacement.write_bytes(b"new occupant")
        build = install.build

        def replace_during_build(path):
            build(path)
            replacement.replace(self.binary)

        with (
            patch.object(install, "build", replace_during_build),
            self.assertRaises(ValueError),
        ):
            install.install(self.binary)
        self.assertEqual(self.binary.read_bytes(), b"new occupant")

    def test_install_and_remove_leave_unrelated_links_intact(self):
        other = self.source.parent / "other"
        self.binary.parent.mkdir(parents=True)
        self.binary.symlink_to(other)
        for exists in (False, True):
            if exists:
                other.write_bytes(b"other program")
            for remove in (False, True):
                with self.subTest(exists=exists, remove=remove):
                    with self.assertRaises(ValueError):
                        install.install(self.binary, remove=remove)
                    self.assertEqual(self.binary.readlink(), other)
                    self.assertEqual(other.exists(), exists)
                    if exists:
                        self.assertEqual(other.read_bytes(), b"other program")

    def test_check_detects_changed_launcher_without_repairing_it(self):
        install.install(self.binary)
        install.check(self.binary)
        link = self.binary.with_name("link")
        link.symlink_to(self.binary)
        with self.assertRaises(ValueError):
            install.check(link)
        self.binary.chmod(0o644)
        with self.assertRaises(ValueError):
            install.check(self.binary)
        self.binary.chmod(0o755)
        # The embedded ZIP and its marker remain valid.
        changed = b"?" + self.binary.read_bytes()[1:]
        self.binary.write_bytes(changed)
        with self.assertRaises(ValueError):
            install.check(self.binary)
        self.assertEqual(self.binary.read_bytes(), changed)

    def test_install_update_and_remove_preserve_sessions(self):
        history = [{"role": "user", "content": "Keep this session"}]
        pending = {"main.py": ["old", "new"]}
        store = Store(self.source)
        with closing(store.db):
            store.save(history, pending)
        install.install(self.binary)
        with (self.source / "continuum_code/memory/storage.py").open("a") as module:
            module.write("\n# Updated module\n")
        with self.assertRaises(ValueError):
            install.check(self.binary)
        install.install(self.binary)
        install.check(self.binary)
        install.install(self.binary, remove=True)
        self.assertFalse(self.binary.exists())
        reopened = Store(self.source)
        with closing(reopened.db):
            self.assertEqual(reopened.load(store.id), (history, pending))


class Archive(unittest.TestCase):
    def test_failed_build_preserves_previous_package_and_checksum(self):
        import package_macos as bundle

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = bundle.package(root)
            checksum = root / "SHA256SUMS.txt"
            before = archive.read_bytes(), checksum.read_bytes()
            with (
                patch.object(bundle, "CONTENTS", ("README.md", "nonexistent.py")),
                self.assertRaises(OSError),
            ):
                bundle.package(root)
            self.assertEqual(before, (archive.read_bytes(), checksum.read_bytes()))
            other = root / "unrelated"
            other.write_text("untouched")
            checksum.unlink()
            checksum.symlink_to(other)
            with self.assertRaises(ValueError):
                bundle.package(root)
            self.assertEqual(other.read_text(), "untouched")
