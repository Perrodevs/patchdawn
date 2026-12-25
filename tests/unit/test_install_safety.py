"""Exercise deletion and rollback with synthetic records and inert zip files."""

import fcntl
import io
import os
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import install
from continuum_code.core import previous


def fake_launcher(path, version):
    # No executable code. These two comments are the installer's identity markers.
    with zipfile.ZipFile(path, "w") as archive:
        archive.comment = previous.MARKER
        entry = zipfile.ZipInfo("__main__.py")
        entry.comment = previous.PINNED
        archive.writestr(entry, b"")
        archive.writestr(
            "continuum_code/terminal/terminal_ui.py", f'VERSION = "{version}"'
        )
    path.chmod(0o600)


class Isolated(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / ".local/share/continuum-code"
        self.target = self.home / ".local/bin/patchdawn"
        self.enterContext(
            patch.dict(os.environ, HOME=str(self.home), CONTINUUM_HOME=str(self.data))
        )

    def seed(self):
        self.data.mkdir(mode=0o700, parents=True)
        (self.data / "schema.lock").touch()
        self.db = self.data / "sessions.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute(
                "CREATE TABLE chats(id INTEGER PRIMARY KEY, project TEXT, updated REAL, history TEXT, pending TEXT)"
            )
            db.execute("INSERT INTO chats VALUES(1,'demo',1,'example','{}')")
            db.commit()
        (self.data / "settings.json").write_bytes(b'{"version":10,"values":{}}')

    def records(self):
        return {p.name: p.read_bytes() for p in self.data.iterdir() if p.is_file()}


class CommandDirectory(Isolated):
    def test_debian_group_umask_keeps_rollback_and_all_records(self):
        mask = os.umask(0o002)
        try:
            install.command_directory(self.target)
            for folder in (self.target.parent, self.target.parent.parent):
                self.assertEqual(folder.stat().st_mode & 0o777, 0o755)
            self.seed()
            before = self.records()
            candidate = self.home / "new"
            fake_launcher(self.target, "12.4.0")
            fake_launcher(candidate, "12.5.0")
            previous.keep(self.target, candidate)
            os.replace(candidate, self.target)
            self.assertEqual(previous.version(previous.place(self.target)), "12.4.0")
            self.assertTrue(previous.rollback(self.target, lambda _: True))
            self.assertEqual(previous.version(self.target), "12.4.0")
            self.assertEqual(previous.version(previous.place(self.target)), "12.5.0")
            self.assertEqual(self.records(), before)
        finally:
            os.umask(mask)

    def test_respects_stricter_umask(self):
        mask = os.umask(0o077)
        try:
            install.command_directory(self.target)
            self.assertEqual(self.target.parent.stat().st_mode & 0o777, 0o700)
        finally:
            os.umask(mask)

    def test_existing_group_write_installs_and_warns_without_chmod(self):
        for path in (self.target.parent, self.target.parent.parent):
            path.mkdir(mode=0o755, parents=True, exist_ok=True)
            path.chmod(0o775)
            self.assertEqual(install.command_directory(self.target), path)
            said = io.StringIO()
            with redirect_stdout(said):
                install.install(self.target)
            self.assertIn("rollback' will not work", said.getvalue())
            self.assertTrue(self.target.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o775)
            with redirect_stdout(io.StringIO()):
                install.install(self.target, remove=True)
            self.assertFalse(self.target.exists())
            self.assertEqual(path.stat().st_mode & 0o777, 0o775)
            path.chmod(0o755)

    def test_a_linked_private_folder_keeps_rollback(self):
        other = self.home / "dotfiles"
        other.mkdir(mode=0o700)
        self.target.parent.parent.mkdir(mode=0o755)
        self.target.parent.symlink_to(other)
        said = io.StringIO()
        with redirect_stdout(said):
            install.install(self.target)
            install.install(self.target, remove=True)
        self.assertNotIn("rollback", said.getvalue())
        self.assertTrue(self.target.parent.is_symlink())
        self.assertFalse((other / "patchdawn").exists())


class Removal(Isolated):
    def setUp(self):
        super().setUp()
        self.seed()
        del os.environ["CONTINUUM_HOME"]

    def test_enter_yes_or_interruption_keep_data(self):
        before = self.records()
        for ask in (
            Mock(return_value=""),
            Mock(return_value="y"),
            Mock(side_effect=EOFError),
            Mock(side_effect=KeyboardInterrupt),
        ):
            install.offer_delete_data(ask)
            ask.assert_called_once()
            self.assertEqual(self.records(), before)

    def test_only_explicitly_identified_data_removed(self):
        (self.data / "model.json").write_text("{}")
        (self.data / "settings-export.json").write_text("export")
        (self.data / "notes.txt").write_text("manual")
        project = self.data / "study"
        project.mkdir()
        (project / "settings.json").write_text("unrelated")
        install.offer_delete_data(lambda _: "DELETE")
        self.assertEqual(
            self.records(), {"settings-export.json": b"export", "notes.txt": b"manual"}
        )
        self.assertEqual((project / "settings.json").read_text(), "unrelated")
        self.assertFalse(list(self.data.glob(".removal-*")))

    def test_custom_location_stays(self):
        before = self.records()
        with patch.dict(os.environ, CONTINUUM_HOME=str(self.data)):
            install.offer_delete_data(Mock(side_effect=AssertionError))
        self.assertEqual(self.records(), before)

    def test_damaged_or_foreign_database_stays(self):
        self.db.write_bytes(b"foreign")
        before = self.records()
        install.offer_delete_data(Mock(side_effect=AssertionError))
        self.assertEqual(self.records(), before)

    def test_active_sessions_block_deletion(self):
        before = self.records()
        with (self.data / "schema.lock").open("rb") as held:
            fcntl.flock(held, fcntl.LOCK_SH)
            with self.assertRaisesRegex(ValueError, "Close PatchDawn"):
                install.offer_delete_data(Mock(side_effect=AssertionError))
        self.assertEqual(self.records(), before)

    def test_change_during_question_stops_delete(self):
        def changed(_):
            (self.data / "model.json").write_text("manual")
            return "DELETE"

        before = self.records()
        with self.assertRaisesRegex(ValueError, "changed"):
            install.offer_delete_data(changed)
        self.assertEqual(self.records(), before | {"model.json": b"manual"})

    def test_replacement_at_removal_boundary_is_preserved_even_with_same_bytes(self):
        target = self.data / "model.json"
        target.write_bytes(b"{}")
        alternate = self.data / "editor"
        alternate.write_bytes(target.read_bytes())
        identity = alternate.stat()
        rename = os.rename

        def replace_first(name, *args, **kwargs):
            if name == target.name:
                os.replace(alternate, target)
            return rename(name, *args, **kwargs)

        with (
            patch.object(os, "rename", side_effect=replace_first),
            self.assertRaisesRegex(ValueError, "review"),
        ):
            install.offer_delete_data(lambda _: "DELETE")
        kept = list(self.data.glob(".removal-*/model.json"))
        self.assertEqual(len(kept), 1)
        self.assertTrue(os.path.samestat(identity, kept[0].stat()))
        self.assertEqual(kept[0].read_bytes(), b"{}")
        self.assertTrue(self.db.exists())

    def test_late_save_after_capture_stays_at_original_path(self):
        target = self.data / "model.json"
        target.write_bytes(b"{}")
        rename = os.rename

        def save_after(name, *args, **kwargs):
            rename(name, *args, **kwargs)
            if name == target.name:
                target.write_bytes(b"new")

        with (
            patch.object(os, "rename", side_effect=save_after),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            install.offer_delete_data(lambda _: "DELETE")
        self.assertEqual(target.read_bytes(), b"new")
        self.assertTrue(self.db.exists())

    def test_in_place_save_before_capture_survives(self):
        target = self.data / "model.json"
        target.write_bytes(b"{}")
        rename = os.rename

        def edit_first(name, *args, **kwargs):
            if name == target.name:
                target.write_bytes(b"last edit")
            return rename(name, *args, **kwargs)

        with (
            patch.object(os, "rename", side_effect=edit_first),
            self.assertRaisesRegex(ValueError, "review"),
        ):
            install.offer_delete_data(lambda _: "DELETE")
        self.assertEqual(
            [f.read_bytes() for f in self.data.glob(".removal-*/model.json")],
            [b"last edit"],
        )

    def test_linked_data_file_stays(self):
        file = self.home / "other"
        file.write_bytes(b"manual")
        (self.data / "model.json").symlink_to(file)
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            install.offer_delete_data(Mock(side_effect=AssertionError))
        self.assertEqual(file.read_bytes(), b"manual")
        self.assertTrue(self.db.is_file())
