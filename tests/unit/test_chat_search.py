"""Chat discovery must return the same visible requests across searches."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.memory import storage


class ChatSearch(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        self.project = root / "project"
        self.project.mkdir()
        self.store = self.open(self.project)

    def open(self, project, profile=""):
        store = storage.Store(project, profile=profile)
        self.addCleanup(store.db.close)
        return store

    def add(self, text, *, title=None, pending=False):
        self.store.id = None
        self.store.save(
            [{"role": "user", "content": text}],
            {"store.py": ["before", "after"]} if pending else {},
            title=title,
        )
        return self.store.id

    def test_filter_before_paging_and_break_ties_by_id(self):
        first = self.add("café con leche", pending=True)
        second = self.add("Otra cosa", title="Café")
        self.add("Té")
        last = self.add("CAFE\u0301\tcon\n leche", title="Bebidas", pending=True)
        with self.store.db:
            self.store.db.execute("UPDATE chats SET updated=1")
        rows = self.store.chat_rows("cafe")
        self.assertEqual([r.number for r in rows], [last, second, first])
        self.assertEqual([r.current for r in rows], [True, False, False])
        self.assertEqual([r.pending for r in rows], [1, 0, 1])
        self.assertEqual(rows[0].label, "Bebidas · CAFE\u0301 con leche")
        self.assertEqual(rows[1].label, "Café")
        self.assertEqual(self.store.chat_rows("CAFÉ", offset=1, limit=1), rows[1:2])
        self.assertEqual(self.store.chat_rows("cafe", pending=True, offset=1), rows[2:])
        self.assertEqual(self.store.chat_rows(" café   con leche "), rows[::2])
        self.assertFalse(self.store.chat_rows("cafe", offset=3))
        self.assertEqual(self.store.chat_rows(offset=2, limit=1), rows[1:2])

    def test_only_first_visible_matching_request_is_shown(self):
        self.store.save(
            [
                {"role": "assistant", "content": "hidden answer"},
                {"role": "user", "content": "hidden file", "kind": "context"},
                {"role": "user", "content": "hidden draft", "checkpoint": True},
                {"role": "user", "content": "Fragmentos leídos hidden"},
                {"role": "user", "content": "Snippets read hidden"},
                {"role": "user", "content": "Retry after failure"},
                {"role": "user", "content": "Reintento tras fallo"},
                {"role": "user", "content": "Study"},
                {
                    "role": "user",
                    "content": "Pi\x00zza napolitana",
                    "kind": "goal_request",
                },
                {"role": "user", "content": "Pizza romana", "kind": "request"},
            ],
            {},
        )
        for word in ("hidden", "failure", "fallo"):
            self.assertFalse(self.store.chat_rows(word))
        self.assertEqual(self.store.chat_rows()[0].label, "Study")
        self.assertEqual(self.store.chat_rows("pizza")[0].label, "Pizza napolitana")

    def test_search_respects_live_redaction_and_its_boundaries(self):
        value = "cactus-puzzle-blue"
        self.add("left" + value + "right")
        self.assertTrue(self.store.chat_rows("puzzle"))
        with patch.dict(os.environ, CONTINUUM_API_KEY=value):
            self.assertFalse(self.store.chat_rows("puzzle"))
            for query in ("", "left", "[redacted]", "dact", "ft[red", "ed]ri"):
                with self.subTest(query=query):
                    (row,) = self.store.chat_rows(query)
                    self.assertEqual(row.label, "left[REDACTED]right")
        self.assertTrue(self.store.chat_rows("puzzle"))

    def test_same_words_in_other_profiles_or_projects_stay_private(self):
        other = self.project.parent / "other"
        other.mkdir()
        for peer in (self.open(other), self.open(self.project, "companion")):
            peer.save([{"role": "user", "content": "pizza"}], {}, title="Other")
        self.assertFalse(self.store.chat_rows("pizza"))
        self.assertFalse(self.store.chat_rows("Other"))
        number = self.add("pizza")
        (row,) = self.store.chat_rows("pizza")
        self.assertEqual(row.number, number)
        peer = self.open(self.project)
        peer.load(number)
        peer.save([{"role": "user", "content": "tacos"}], {}, title="Lunch")
        self.assertFalse(self.store.chat_rows("pizza"))
        self.assertEqual(self.store.chat_rows("tacos")[0].label, "Lunch · tacos")

    def test_skip_expensive_redaction_only_for_misses(self):
        self.add("Pizza de champiñones")
        self.add("Bananas")
        self.add("Tacos", title="Pizza")
        with patch.object(storage, "redact", wraps=storage.redact) as mask:
            self.assertFalse(self.store.chat_rows("margherita"))
            mask.assert_not_called()
            self.assertEqual(len(self.store.chat_rows("pizza")), 2)
            mask.assert_called_once_with("Pizza de champiñones")
