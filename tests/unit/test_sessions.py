"""Check saved conversations, metadata isolation and switching across restarts."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.models.providers import Model


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(tmp / "state")))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = tmp / "Pruebas locales"
        self.root.mkdir()
        self.file = self.root / "main.py"
        self.file.write_text("x = 1")
        self.s = self.open(self.root)

    def open(self, root):
        session = Session(root)
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, line):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def edit(self):
        self.s.log("user", "Reparar suma", kind="request")
        self.s.files["main.py"] = "x = 2"
        self.s.files["docs/nota.md"] = "texto nuevo"
        self.s.log(
            "assistant",
            "Proposal · datos internos",
            implementation=["LM Studio", "qwen"],
        )
        self.s.save()
        return self.s.store.id

    def test_legacy_history_is_data_and_commands_still_work(self):
        history = [
            {"role": "user", "content": "Fragmento de file.txt\nSECRET_SNIPPET"},
            {"role": "user", "content": "Reintento tras fallo"},
            {"role": "user", "content": "Revisa el total"},
            {"role": "assistant", "content": "Propuesta · INTERNAL_EDITS"},
        ]
        self.s.store.save(history, {})
        number = self.s.store.id
        self.cmd("/new")
        self.assertNotIn("SECRET_SNIPPET", self.cmd("/sessions search SECRET_SNIPPET"))
        self.assertNotIn("Reintento", self.cmd("/sessions buscar Reintento"))
        self.assertIn(f"/resume {number}", self.cmd("/sessions buscar total"))
        output = self.cmd(f"/resume {number}")
        self.assertNotIn("INTERNAL_EDITS", output)
        self.assertEqual(self.s.history, history)
        self.assertEqual(
            self.cmd("/history buscar total"), self.cmd("/history search total")
        )
        self.assertEqual(self.cmd("/context resumen"), self.cmd("/context summary"))

    def test_pause_resume_no_overwrite_no_implicit_permissions(self):
        number = self.edit()
        original = self.s.pending()
        history = self.s.history.copy()
        self.s.mode = "direct"
        self.s.model = Model("OpenAI", "external")
        self.s.agent_report = {"result": "old"}
        self.s.verified = {"runs": 2}
        self.s.interactive = True
        with (
            patch("builtins.input", side_effect=AssertionError),
            patch.object(self.s.mcp, "close") as close,
            patch(
                "continuum_code.models.providers.request", side_effect=AssertionError
            ),
        ):
            result = self.cmd("/pause Mi página")
            close.assert_called_once()
            self.assertIn(f"/resume {number}", result)
            self.assertFalse(self.s.history)
            self.assertIsNone(self.s.store.id)
            self.assertIsNone(self.s.agent_report)
            self.assertIsNone(self.s.verified)
            self.assertEqual(self.s.mode, "isolated")
            self.assertEqual(self.s.model, Model())
            self.assertFalse(self.s.pending())
            self.assertEqual(self.file.read_text(), "x = 1")
            self.assertFalse((self.root / "docs").exists())
            self.s = self.open(self.root)
            self.assertIn("Mi página", self.cmd("/sessions pending"))
            output = self.cmd("/resume MI   PA\u0301GINA")
            self.assertNotIn("datos internos", output)
            self.assertEqual(self.s.store.id, number)
            self.assertEqual(self.s.history, history)
            self.assertEqual(self.s.pending(), original)
            self.assertEqual(self.s.mode, "isolated")
            self.assertIn("Mi página", self.cmd("/status"))
        with patch("builtins.input", return_value="s"):
            self.cmd("/apply")
            self.assertEqual(self.file.read_text(), "x = 2")
            self.assertTrue((self.root / "docs/nota.md").exists())
            self.cmd("/batch undo")
        self.assertEqual(self.file.read_text(), "x = 1")
        self.assertFalse((self.root / "docs/nota.md").exists())
        self.assertNotIn("Mi página", self.cmd("/sessions pending"))

    def test_duplicate_title_rolls_back_new_and_existing_chat(self):
        self.edit()
        self.cmd("/pause Primer lote")
        self.s.log("user", "otra tarea")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.cmd("/pause primer LOTE")
        self.assertIsNone(self.s.store.id)
        self.assertEqual(len(self.s.store.sessions()), 1)
        self.cmd("/rename Otro")
        rev = self.s.store.rev
        self.s.files["main.py"] = "different"
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.cmd("/pause PRIMER LOTE")
        self.assertEqual(self.s.store.rev, rev)
        self.assertEqual(self.s.store.title(), "Otro")
        self.assertEqual(self.s.files["main.py"], "different")
        self.assertEqual(json.loads(self.s.store.sessions()[0]["pending"]), {})
        self.cmd("/pause")
        self.cmd("/resume Otro")
        self.assertEqual(self.s.files["main.py"], "different")

    def test_other_terminal_and_manual_disk_edits(self):
        number = self.edit()
        other = self.open(self.root)
        other.command("/resume")
        other.command("/rename Actualizado")
        with self.assertRaisesRegex(ValueError, "Another terminal"):
            self.cmd("/pause")
        self.assertEqual(self.s.store.id, number)
        self.assertEqual(len(self.s.pending()), 2)
        self.file.write_text("manual")
        other.command("/pause")
        self.s = self.open(self.root)
        self.assertIn("External conflict", self.cmd("/resume Actualizado"))
        with self.assertRaises(ValueError):
            self.cmd("/apply")
        self.assertEqual(self.file.read_text(), "manual")
        self.assertFalse((self.root / "docs").exists())

    def test_titles_are_per_project_and_never_in_history(self):
        number = self.edit()
        self.cmd("/pause Project privado")
        other = self.root.parent / "Otro"
        other.mkdir()
        self.s = self.open(other)
        for target in (str(number), "Project privado"):
            with self.assertRaises(ValueError):
                self.cmd("/resume " + target)
        self.assertNotIn("privado", self.cmd("/sessions search privado"))
        self.s.log("user", "diferente")
        self.cmd("/pause Project privado")
        self.cmd("/resume Project privado")
        self.assertNotEqual(number, self.s.store.id)
        self.assertNotIn("privado", self.cmd("/history"))
        self.assertFalse(self.s.pending())

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.cmd("/pause")
        self.edit()
        for title in (
            "",
            "0",
            "9" * 100,
            "a" * 81,
            "secreto\x1b[2J",
            "password=privado",
        ):
            with self.subTest(title=title), self.assertRaises(ValueError):
                self.cmd("/rename " + title)
        self.assertTrue(self.s.pending())
        self.cmd("/pause")
        for bad in (
            "/sessions 0",
            "/sessions search",
            "/sessions foo",
            "/resume " + "9" * 90,
            "/resume 0",
        ):
            with self.subTest(cmd=bad), self.assertRaises(ValueError):
                self.cmd(bad)

    def test_literal_search_across_pages_and_redaction(self):
        self.s.log("user", "Pregunta [7].* password=oculto123", kind="request")
        self.s.log("user", "contenido excluido", kind="context")
        self.s.log("assistant", "datos de modelo")
        self.s.log("user", "Excerpt from legacy.py\ndatos antiguos")
        self.s.log("user", "summary intermedio", checkpoint=True)
        self.cmd("/pause")
        for n in range(21):
            self.s.log("user", f"Session {n}", kind="request")
            self.cmd("/pause")
        first = self.cmd("/sessions")
        self.assertEqual(first.count("/resume"), 20)
        self.assertIn("/sessions 2", first)
        second = self.cmd("/sessions 2")
        self.assertIn("Pregunta", second)
        self.assertNotIn("oculto123", second)
        self.assertIn("[REDACTED]", self.cmd("/sessions search [7].*"))
        for text in (
            "oculto123",
            "excluded",
            "datos de modelo",
            "intermedio",
            "antiguos",
        ):
            self.assertNotIn("/resume", self.cmd("/sessions search " + text))

    def test_rename_preserves_id_usage_and_full_history(self):
        number = self.edit()
        with self.s.store.db as db:
            db.execute("INSERT INTO usage_log VALUES(?,10,5,0,0)", (number,))
        self.cmd("/rename Nombre uno")
        self.cmd("/rename Nombre dos")
        self.cmd("/pause")
        with self.assertRaises(ValueError):
            self.cmd("/resume Nombre uno")
        self.cmd(f"/resume {number}")
        self.assertIn("total 15", self.cmd("/status"))
        self.assertIn("Nombre dos", self.cmd("/status"))
        self.assertIn("Reparar suma", self.cmd("/history 1"))

    def test_empty_history_offers_real_shortcuts_without_opening_a_chat(self):
        self.assertIn("Send a message", self.cmd("/history"))
        for i in range(4):
            self.s.log("user", f"Festival {i}", kind="request")
            self.s.log("user", "excluded secret", kind="context")
            self.s.save()
            self.cmd("/pause")
        with patch(
            "continuum_code.models.providers.request", side_effect=AssertionError
        ):
            shown = self.cmd("/history")
            self.assertIn("no messages yet", shown)
            self.assertIn("/chats", shown)
            self.assertIn("/resume 4", shown)
            self.assertIn("Festival 3", shown)
            self.assertNotIn("Festival 0", shown)
            self.assertNotIn("excluded secret", shown)
            self.assertIsNone(self.s.store.id)
            self.assertFalse(self.s.history)
            self.cmd("/profile Companion")
            self.addCleanup(self.s.store.db.close)
            self.assertNotIn("Festival", self.cmd("/history"))

    def test_history_examples_and_picker_numbers_are_actionable(self):
        with self.assertRaisesRegex(ValueError, "/chats"):
            self.cmd("/history number")
        self.assertIn("/chats", self.cmd("/history search text"))
        self.s.log("user", "Study plants", kind="request")
        self.s.save()
        self.cmd("/pause")
        self.cmd("/resume #1")
        self.assertIn("Study plants", self.cmd("/history 1"))
        for bad in ("number", "42", "9" * 5000):
            with self.assertRaisesRegex(ValueError, "/history 1"):
                self.cmd("/history " + bad)
        self.assertIn("/chats", self.cmd("/history search text"))
        self.assertIn("/history 1", self.cmd("/history"))
        self.assertIn("Study plants", self.cmd("/chats plants"))
        self.assertIn("No matching sessions", self.cmd("/chats absent"))
        self.assertEqual(self.s.store.id, 1)
        for name in ("chats", "history", "/chats", "resume", "rename"):
            guide = self.cmd("/help " + name)
            self.assertIn("/history 1", guide)
            self.assertIn("/rename Pizza ideas", guide)

    def test_chats_simple_lookup_is_local_only(self):
        self.assertIn("No matching sessions", self.cmd("/chats"))
        self.edit()
        self.cmd("/pause Tienda")
        self.s.log("user", "Otro mensaje")
        self.s.save()
        before = self.s.history.copy()
        with patch(
            "continuum_code.models.providers.request", side_effect=AssertionError
        ):
            self.assertIn("› /resume 2", self.cmd("/chats"))
            result = self.cmd("/chats SUMA")
            self.assertIn("Tienda · Reparar suma", result)
            self.assertIn("2 pending", result)
            self.assertNotIn("Otro mensaje", result)
            self.assertNotIn("internos", result)
        self.assertEqual(before, self.s.history)

    def test_picker_cannot_replace_pending_and_cancel_keeps_mode(self):
        self.edit()
        self.cmd("/pause Otra")
        self.edit()
        original = self.s.pending()
        self.s.mode = "direct"
        with (
            patch("continuum_code.terminal.console_view.active", return_value=True),
            patch(
                "continuum_code.terminal.console_view.pick_chat",
                side_effect=[None, self.s.store.id, 1],
            ),
        ):
            self.cmd("/chats")
            self.cmd("/chats")
            with self.assertRaisesRegex(ValueError, "/pause"):
                self.cmd("/chats")
        self.assertEqual(self.s.mode, "direct")
        self.assertEqual(original, self.s.pending())
        self.assertEqual(self.file.read_text(), "x = 1")

    def test_chats_paging_filter_and_isolation(self):
        self.edit()
        self.cmd("/pause Tienda")
        for index in range(23):
            self.s.log("user", f"Página {index}", kind="request")
            self.cmd("/pause")
        rows = self.s.store.chat_rows
        self.assertEqual([r.number for r in rows("página", offset=20, limit=2)], [4, 3])
        self.assertEqual([r.number for r in rows(offset=20, limit=2)], [4, 3])
        self.assertEqual([r.number for r in rows("suma", True)], [1])
        self.assertEqual(rows("página", True), [])
        other = self.root.parent / "otro"
        other.mkdir()
        self.assertEqual(self.open(other).store.chat_rows(), [])

    def pick(self, keys, query="", height=24):
        from contextlib import nullcontext

        from continuum_code.terminal import console_view as view

        with (
            patch.object(view, "_active", view.Composer()),
            patch.object(view, "keys", return_value=nullcontext(42)),
            patch("select.select", return_value=([42], [], [])),
            patch.object(view, "key", side_effect=keys),
            patch(
                "shutil.get_terminal_size", return_value=os.terminal_size((71, height))
            ),
        ):
            return view.pick_chat(self.s.store, query)

    def test_picker_keys_and_selection(self):
        self.assertIsNone(self.pick(["\r", "\x1b"]))
        self.edit()
        self.cmd("/pause Mi pedido")
        for index in range(14):
            self.s.log("user", f"Página {index}", kind="request")
            self.cmd("/pause")
        self.assertEqual(self.pick(["\x1b[B", "\r"]), 14)
        self.assertEqual(self.pick(["\x1b[6~", "\r"]), 5)
        self.assertEqual(self.pick(["\x1b[6~", "\x1b[A", "\r"]), 6)
        self.assertEqual(self.pick(["\x1b[6~", "\x1b[5~", "\r"]), 15)
        self.assertEqual(self.pick(["\t", "\r"]), 1)
        self.assertEqual(
            self.pick(["\x15", "s", "u", "x", "\x7f", "m", "\r"], "Nada"), 1
        )
        self.assertIsNone(self.pick(["\033[200~", "m", "i", "\r", "\033[201~", "\x1b"]))
        self.assertIsNone(self.pick(["\r", "\x04"], "No matches"))
        with self.assertRaisesRegex(ValueError, "/sessions"):
            self.pick([], height=8)

    def test_picker_opens_isolated_and_does_not_replay(self):
        self.edit()
        self.cmd("/pause Mi tienda")
        self.s.mode = "direct"
        with (
            patch("continuum_code.terminal.console_view.active", return_value=True),
            patch(
                "continuum_code.terminal.console_view.pick_chat", return_value=1
            ) as picker,
            patch(
                "continuum_code.models.providers.request", side_effect=AssertionError
            ),
            patch("builtins.input", side_effect=AssertionError),
            patch.object(self.s, "welcome"),
        ):
            self.assertIn("Proposals restored", self.cmd("/chats tienda"))
            picker.assert_called_once_with(self.s.store, "tienda")
        self.assertEqual(self.s.mode, "isolated")
        self.assertEqual(len(self.s.pending()), 2)
        self.assertEqual(self.file.read_text(), "x = 1")
