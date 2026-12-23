import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.memory import session_schema as schema
from continuum_code.memory.storage import Store

HISTORY = [{"role": "user", "content": "Remember the blue theme ∞"}]


class Migration(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = root / "state"
        self.project = root / "project"
        self.project.mkdir()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.folder)))
        self.path = self.folder / "sessions.sqlite3"

    def seed(self):
        store = Store(self.project)
        with closing(store.db):
            self.assertIsNone(store.backup_path)
            store.save(HISTORY, {"file.py": ["first", "second"]})
            self.assertEqual(schema.version(store.db), 3)
            self.assertEqual(store.id, 1)

    def rows(self, path, expected):
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(schema.version(db), expected)
            schema.integrity(db)
            return db.execute("SELECT * FROM chats ORDER BY id").fetchall()

    def test_round_trip_new_and_existing_rows(self):
        self.seed()
        original = self.rows(self.path, 3)
        first = schema.downgrade(self.folder, lambda: True)
        self.assertEqual(first.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.rows(first, 3), original)
        self.assertEqual(self.rows(self.path, 2), original)
        with closing(sqlite3.connect(self.path)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("INSERT INTO usage_log VALUES(1,2,3,4,0)")
            writer.commit()
            store = Store(self.project)
            with closing(store.db):
                self.assertEqual(self.rows(store.backup_path, 2), original)
                with closing(sqlite3.connect(store.backup_path)) as copy:
                    self.assertEqual(
                        copy.execute("SELECT count(*) FROM usage_log").fetchone()[0], 1
                    )
                store.save([{"role": "user", "content": "After upgrade"}], {})
        expected = self.rows(self.path, 3)
        self.assertEqual(len(expected), 2)
        self.assertEqual(expected[:1], original)
        self.assertEqual(
            self.rows(schema.downgrade(self.folder, lambda: True), 3), expected
        )
        self.assertEqual(self.rows(self.path, 2), expected)
        reopened = Store(self.project)
        with closing(reopened.db):
            self.assertEqual(
                reopened.load(1), (HISTORY, {"file.py": ["first", "second"]})
            )
            self.assertEqual(reopened.load(2)[0][0]["content"], "After upgrade")

    def test_live_session_and_denial(self):
        self.seed()
        original = self.path.read_bytes()
        session = Store(self.project)
        confirm = Mock(return_value=False)
        with closing(session.db), self.assertRaisesRegex(ValueError, "busy"):
            schema.downgrade(self.folder, confirm)
        confirm.assert_not_called()
        self.assertIsNone(schema.downgrade(self.folder, confirm))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(list(self.folder.glob("sessions-v*")))

    def test_incomplete_upgrade_and_no_disk_space_leave_v2_usable(self):
        self.seed()
        schema.downgrade(self.folder, lambda: True)
        expected = self.rows(self.path, 2)
        with (
            patch(
                "continuum_code.memory.session_schema.os.link",
                side_effect=OSError("No space"),
            ),
            self.assertRaises(OSError),
        ):
            Store(self.project)
        self.assertFalse(list(self.folder.glob("*.tmp")))
        with (
            patch.dict(schema.INDEXES, {"broken": "missing(field)"}),
            self.assertRaises(sqlite3.Error),
        ):
            Store(self.project)
        self.assertEqual(self.rows(self.path, 2), expected)
        self.assertEqual(
            self.rows(next(self.folder.glob("sessions-v2-*.sqlite3")), 2), expected
        )
        session = Store(self.project)
        session.db.close()
        self.assertEqual(self.rows(self.path, 3), expected)

    def test_unsafe_store_unknown_version_and_malformed_files(self):
        self.folder.mkdir(mode=0o700)
        other = self.project / "other"
        other.write_text("unchanged")
        self.path.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            Store(self.project)
        self.assertEqual(other.read_text(), "unchanged")
        self.path.unlink()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version=99")
        original = self.path.read_bytes()
        with self.assertRaises(ValueError):
            Store(self.project)
        self.assertEqual(self.path.read_bytes(), original)
        self.path.write_bytes(b"bad database")
        with self.assertRaises(sqlite3.DatabaseError):
            Store(self.project)
        self.assertEqual(self.path.read_bytes(), b"bad database")

    def test_unrecognized_v3_layout_is_never_changed(self):
        self.seed()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP INDEX usage_by_chat")
            db.execute("CREATE INDEX usage_by_chat ON chats(project)")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "indexes"):
            schema.downgrade(self.folder, lambda: True)
        with self.assertRaisesRegex(ValueError, "indexes"):
            Store(self.project)
        self.assertEqual(original, self.path.read_bytes())
