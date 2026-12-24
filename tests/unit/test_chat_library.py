"""Favorites, archive, filters and branches keep the original chats untouched."""

import io
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import profiles
from continuum_code.core.app import Session
from continuum_code.memory import chat_library
from continuum_code.models.providers import Model
from continuum_code.terminal import console_view as view


class ChatLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.tmp / "state"))
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = self.tmp / "tienda"
        self.root.mkdir()
        (self.root / "main.py").write_text("x = 1")
        self.s = self.open(self.root)

    def open(self, root, profile=None):
        session = Session(root, profile=profile or profiles.Profile())
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, line, session=None):
        with redirect_stdout(io.StringIO()) as out:
            (session or self.s).command(line)
        return out.getvalue()

    def chat(self, *texts, session=None, model=None):
        s = session or self.s
        self.cmd("/new", s)
        s.model = model or s.model
        for text in texts:
            s.log("user", text, kind="request")
            s.log("assistant", "Respuesta a " + text)
        s.save()
        return s.store.id

    def numbers(self, *args, session=None, **kwargs):
        rows = (session or self.s).store.chat_rows(*args, **kwargs)
        return [row.number for row in rows]

    def raw(self, number):
        return tuple(
            self.s.store.db.execute(
                "SELECT * FROM chats WHERE id=?", (number,)
            ).fetchone()
        )

    def test_marks_never_touch_the_chat(self):
        first, second = self.chat("pizza"), self.chat("planetas")
        before = self.raw(first)
        self.assertIn("Favorite", self.cmd(f"/favorite {first}"))
        self.assertIn("not deleted", self.cmd(f"/archive {first}"))
        self.assertEqual(self.raw(first), before)
        self.assertEqual(self.numbers(), [second])
        self.assertEqual(self.numbers("pizza"), [])
        self.assertEqual(self.numbers(show="archived"), [first])
        self.assertIn("Back in", self.cmd(f"/archive {first}"))
        self.assertEqual(self.numbers(), [second, first])
        self.assertEqual(self.numbers(show="favorites"), [first])
        self.assertIn("favorite", self.cmd("/sessions favorites"))
        self.assertIn("Removed", self.cmd(f"/favorite {first}"))
        self.assertIn("No favorites yet", self.cmd("/sessions favorites"))
        self.assertEqual(self.raw(first), before)

    def test_resume_skips_archived_but_a_number_still_opens_it(self):
        first, second = self.chat("pizza"), self.chat("planetas")
        self.cmd("/archive")
        self.assertEqual(self.s.store.latest_id(), first)
        self.assertIn("Archived", self.cmd(f"/resume {second}"))
        self.assertIn("/sessions archived", self.cmd("/chats planetas"))

    def test_archived_pending_work_is_still_listed(self):
        self.s.log("user", "cambia el total", kind="request")
        self.s.files["main.py"] = "x = 2"
        self.s.save()
        number = self.s.store.id
        self.cmd("/archive")
        self.assertEqual(self.numbers(pending=True), [number])
        self.assertIn(f"/resume {number}", self.cmd("/sessions pending"))
        self.assertIn("1 pending", self.cmd("/sessions archived"))

    def test_other_profiles_and_projects_stay_apart(self):
        mine = self.chat("pizza")
        folder = self.tmp / "otra"
        folder.mkdir()
        for other in (
            self.open(folder),
            self.open(self.root, profiles.Profile("Tutor", uid="t" * 32)),
        ):
            for command in ("/favorite", "/archive"):
                with self.assertRaisesRegex(ValueError, "not found here"):
                    other.command(f"{command} {mine}")
            self.assertEqual(self.numbers(session=other), [])
            self.assertEqual(chat_library.models(other.store), [])
        self.assertEqual(chat_library.marks(self.s.store, mine)["favorite"], 0)
        # A mark already made here cannot be flipped from another place either.
        self.cmd(f"/favorite {mine}")
        with self.assertRaises(ValueError):
            chat_library.toggle(other.store, mine, "favorite")
        self.assertEqual(self.numbers(show="favorites"), [mine])

    def test_projects_lists_folders_of_this_profile_only(self):
        self.chat("pizza secreta")
        folder = self.tmp / "otra"
        folder.mkdir()
        self.chat("planetas", session=self.open(folder))
        tutor = self.open(self.root, profiles.Profile("Tutor", uid="t" * 32))
        self.chat("privado", "otra vez", session=tutor)
        shown = self.cmd("/sessions projects")
        self.assertIn("› tienda · 1 chat", shown)
        self.assertIn("otra · 1 chat", shown)
        self.assertNotIn("pizza", shown)
        self.assertNotIn("otra", self.cmd("/sessions projects", tutor))

    def test_filters_by_date_and_model(self):
        old = self.chat("pizza", model=Model("Ollama", "qwen3:8b"))
        new = self.chat("pizza y pan", model=Model("Ollama", "gemma3:4b"))
        with self.s.store.db as db:
            db.execute(
                "UPDATE chats SET updated=? WHERE id=?", (time.time() - 10 * 86400, old)
            )
        self.assertIn(f"/resume {new} ", self.cmd("/sessions week"))
        self.assertNotIn(f"/resume {old} ", self.cmd("/sessions week"))
        self.assertIn(f"/resume {old} ", self.cmd("/sessions mes"))
        self.assertIn(f"/resume {old} ", self.cmd("/sessions model QWEN"))
        self.assertNotIn(f"/resume {new} ", self.cmd("/sessions model QWEN"))
        self.assertIn("from version 10.2", self.cmd("/sessions model otro"))
        self.assertEqual(chat_library.models(self.s.store), ["gemma3:4b", "qwen3:8b"])
        self.assertEqual(self.numbers("pizza", model="qwen", since=1), [old])
        with self.assertRaisesRegex(ValueError, "favorites"):
            self.cmd("/sessions ayer")

    def test_model_name_stays_out_of_the_messages(self):
        for model in (Model("Ollama", "qwen3:8b"), Model("OpenAI", "gpt-x")):
            self.chat("pizza", model=model)
            self.assertEqual(self.s.history[0]["model"], model.name)
            sent = []

            def answer(model, messages, *args, sent=sent, **kwargs):
                sent.extend(messages)
                return {"reply": "ok", "read": "", "edits": []}

            with (
                patch("continuum_code.models.providers._ask_again", answer),
                patch("continuum_code.models.providers.approve_cloud", lambda *_: True),
            ):
                self.s.converse("hola")
            self.assertIn("pizza", json.dumps(sent))
            self.assertNotIn(model.name, json.dumps(sent))

    def test_fork_leaves_the_original_intact(self):
        source = self.chat("uno", "dos", "tres")
        before = self.raw(source)
        self.s.model = Model("Ollama", "gemma3:4b")
        shown = self.cmd("/fork 3")
        branch = self.s.store.id
        self.assertNotEqual(branch, source)
        self.assertIn("4 of 6 messages", shown)
        self.assertIn(f"/resume {source}", shown)
        self.assertEqual(self.s.model.name, "gemma3:4b")
        self.s.log("user", "otro camino", kind="request")
        self.s.save()
        self.assertEqual(self.raw(source), before)
        self.assertEqual([m["content"] for m in self.s.history][-1], "otro camino")
        self.assertIn(f"branch of #{source}", self.cmd("/sessions"))
        self.assertIn(f"Branch of · /resume {source}", self.cmd(f"/resume {branch}"))
        self.cmd(f"/resume {source}")
        self.assertEqual(len(self.s.history), 6)

    def test_fork_refuses_what_it_cannot_copy_safely(self):
        with self.assertRaisesRegex(ValueError, "Send a message first"):
            self.cmd("/fork")
        self.chat("uno")
        for wrong in ("0", "3", "x", "9" * 30):
            with self.assertRaisesRegex(ValueError, "from 1 to 2"):
                self.cmd("/fork " + wrong)
        self.s.files["main.py"] = "x = 2"
        with self.assertRaisesRegex(ValueError, "before /fork"):
            self.cmd("/fork")

    def test_fork_stops_when_another_window_changed_the_chat(self):
        source = self.chat("uno")
        other = self.open(self.root)
        self.cmd(f"/resume {source}", other)
        other.log("user", "dos", kind="request")
        other.save()
        with self.assertRaises(ValueError):
            self.cmd("/fork")
        self.assertEqual(self.numbers(), [source])
        self.assertEqual(self.s.store.id, source)

    def test_an_earlier_version_reads_the_same_chats(self):
        number = self.chat("pizza")
        self.cmd("/archive")
        columns = [r[1] for r in self.s.store.db.execute("PRAGMA table_info(chats)")]
        self.assertNotIn("archived", columns)
        self.s.store.db.execute("DROP TABLE chat_marks")
        again = self.open(self.root)
        self.assertEqual(self.numbers(session=again), [number])

    def pick(self, keys, query="", height=24, width=100, session=None):
        ui = view.Composer()
        ui.session = session or self.s
        self.frames = []
        with (
            patch.object(view, "_active", ui),
            patch.object(view, "keys", return_value=nullcontext(42)),
            patch.object(view, "frame", side_effect=self.frames.append),
            patch("select.select", return_value=([42], [], [])),
            patch.object(view, "key", side_effect=keys),
            patch(
                "shutil.get_terminal_size",
                return_value=os.terminal_size((width, height)),
            ),
        ):
            return view.pick_chat(ui.session.store, query)

    def test_picker_marks_and_filters(self):
        first, second = self.chat("pizza"), self.chat("planetas")
        self.assertIsNone(self.pick(["\x06", "\x1b"]))
        self.assertIn("★", self.frames[-1])
        self.assertIn(f"#{second} · Favorite", self.frames[-1])
        self.assertEqual(self.pick(["\t", "\t", "\r"]), second)
        self.assertIn("Favorite chats", self.frames[-1])
        self.assertEqual(self.pick(["\x01", "\r"]), first)
        self.assertEqual(self.pick(["\t", "\t", "\t", "\r"]), second)
        self.assertIn("Archived chats", self.frames[-1])
        # Bring it back from the archived list, then return to all chats.
        self.assertEqual(self.pick(["\t"] * 3 + ["\x01", "\t", "\r"]), second)
        self.assertEqual(self.numbers(), [second, first])

    def test_picker_dates_models_and_archived_matches(self):
        old = self.chat("pizza", model=Model("Ollama", "qwen3:8b"))
        new = self.chat("pan", model=Model("Ollama", "gemma3:4b"))
        with self.s.store.db as db:
            db.execute("UPDATE chats SET updated=5 WHERE id=?", (old,))
        self.assertEqual(self.pick(["\x14", "\x1b[B", "\r"]), new)
        self.assertIn("Today", self.frames[-1])
        self.assertEqual(self.pick(["\x0c", "\x0c", "\r"]), old)
        self.assertIn("qwen3:8b", self.frames[-1])
        self.cmd(f"/archive {old}")
        self.assertEqual(self.pick(["\x1b[B", "\r", "\r"], "pizza"), old)
        self.assertIn("1 archived chat that match", self.frames[0])

    def test_picker_fits_every_size_and_companion_has_no_pending(self):
        self.chat("pizza " * 40)
        for width in (24, 40, 54, 71, 80, 100, 160):
            for keys in (["\x1b"], ["\x06", "\x1b"], ["\t", "\t", "\t", "\x1b"]):
                self.pick(keys, width=width)
                for frame in self.frames:
                    for line in re.split(r"\x1b\[\d+;\d+H", frame)[1:]:
                        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line)
                        self.assertLessEqual(view.cells(text), width)
        companion = self.open(None, profiles.Profile("Companion", "Companion"))
        self.chat("hola", session=companion)
        self.pick(["\t", "\x1b"], session=companion)
        self.assertIn("Favorite chats", self.frames[-1])

    def test_archiving_the_last_page_goes_back(self):
        numbers = [self.chat(f"tema {i}") for i in range(11)]
        self.assertEqual(self.pick(["\x1b[6~", "\x01", "\r"]), numbers[-1])


if __name__ == "__main__":
    unittest.main()
