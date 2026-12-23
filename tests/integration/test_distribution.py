"""Exercise the installer with disposable source files and a private test home."""

import os
import shutil
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.memory.project_memory import records
from continuum_code.memory.storage import Store
from continuum_code.terminal.preferences import Preferences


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

    def test_rename_keeps_history_memory_and_theme_in_place(self):
        target = self.binary.with_name("patchdawn")
        os.environ.pop("CONTINUUM_HOME")
        self.enterContext(patch.dict(os.environ, PATH=str(target.parent)))
        history = [
            {
                "role": "user",
                "kind": "request",
                "content": "Use SQLite for the database",
            }
        ]
        store = Store(self.source)
        with closing(store.db):
            store.save(history, {})
            self.assertEqual([r["choice"] for r in records(store)], ["SQLite"])
            Preferences(store).update({"theme": "Milky Way"})
        with patch.object(install, "MARKER", install.PREVIOUS_MARKER):
            install.install(self.binary)
        install.install(target)
        self.assertEqual(self.binary.readlink(), Path("patchdawn"))
        install.install(target)
        install.check(target)
        self.assertTrue(self.binary.samefile(target))
        self.assertTrue(target.with_name("pd").samefile(target))
        reopened = Store(self.source)
        with closing(reopened.db):
            self.assertEqual(reopened.load(store.id), (history, {}))
            self.assertEqual([r["choice"] for r in records(reopened)], ["SQLite"])
            self.assertEqual(Preferences(reopened).options["theme"], "Milky Way")
        install.install(target, remove=True)
        self.assertFalse(self.binary.is_symlink())
        self.assertFalse(target.exists())

    def test_short_command_follows_updates_and_is_removed(self):
        target = self.binary.with_name("patchdawn")
        short = target.with_name("pd")
        with patch.dict(os.environ, PATH=str(target.parent)):
            install.install(target)
            self.assertEqual(shutil.which("pd"), str(short))
            self.assertTrue(short.is_symlink())
            with (self.source / "continuum.py").open("a") as f:
                f.write("\n# newer build\n")
            install.install(target)
            self.assertTrue(short.samefile(target))
            self.assertFalse(self.binary.exists())
            install.install(target, remove=True)
            self.assertFalse(os.path.lexists(short))

    def test_short_command_never_shadows_other_executable(self):
        target = self.binary.with_name("patchdawn")
        other = self.source / "pd"
        other.write_bytes(b"existing program")
        other.chmod(0o755)
        with patch.dict(
            os.environ, PATH=os.pathsep.join(map(str, (target.parent, self.source)))
        ):
            install.install(target)
            self.assertEqual(shutil.which("pd"), str(other))
            self.assertFalse(os.path.lexists(target.with_name("pd")))
            install.check(target)
            install.install(target, remove=True)
            self.assertEqual(other.read_bytes(), b"existing program")

    def test_shortcut_preserves_unrelated_entries(self):
        target = self.binary.with_name("patchdawn")
        short = target.with_name("pd")
        short.parent.mkdir(parents=True)
        with patch.dict(os.environ, PATH=str(target.parent)):
            short.symlink_to("missing")
            install.install(target)
            self.assertEqual(short.readlink(), Path("missing"))
            short.unlink()
            short.write_bytes(b"user data")
            install.install(target)
            install.install(target, remove=True)
            self.assertEqual(short.read_bytes(), b"user data")

    def test_failed_rename_leaves_old_command_usable(self):
        install.install(self.binary)
        target = self.binary.with_name("patchdawn")
        with (
            patch.object(os, "replace", side_effect=OSError("alias failed")),
            self.assertRaisesRegex(OSError, "alias failed"),
        ):
            install.install(target)
        install.check(self.binary)
        self.assertFalse(target.exists())

    def test_other_programs_are_not_renamed_or_removed(self):
        self.binary.parent.mkdir(parents=True)
        self.binary.write_bytes(b"another continuum")
        target = self.binary.with_name("patchdawn")
        install.install(target)
        install.install(target, remove=True)
        self.assertEqual(self.binary.read_bytes(), b"another continuum")
        target.write_bytes(b"another patchdawn")
        for remove in (True, False):
            with self.assertRaises(ValueError):
                install.install(target, remove=remove)
            self.assertEqual(target.read_bytes(), b"another patchdawn")

    def test_uninstall_preserves_user_created_link(self):
        target = self.binary.with_name("patchdawn")
        self.binary.parent.mkdir(parents=True)
        self.binary.symlink_to(target.name)
        install.install(target)
        install.install(target, remove=True)
        self.assertEqual(self.binary.readlink(), Path(target.name))

    def test_concurrent_legacy_replacement_survives_migration(self):
        install.install(self.binary)
        target = self.binary.with_name("patchdawn")
        build = install.build

        def replace_during_build(path):
            build(path)
            self.binary.write_bytes(b"another owner")

        with (
            patch.object(install, "build", replace_during_build),
            self.assertRaisesRegex(ValueError, "Previous command changed"),
        ):
            install.install(target)
        self.assertEqual(self.binary.read_bytes(), b"another owner")
        self.assertFalse(target.exists())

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
