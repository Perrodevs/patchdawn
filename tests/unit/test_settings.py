import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import COMMANDS, Session
from continuum_code.terminal import console_view as view
from continuum_code.terminal import settings
from continuum_code.terminal.preferences import BASE, Preferences, read


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / "private"
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.home)))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.app = self.session("demo")
        self.p = self.app.preferences
        self.path = self.p.paths["global"]

    def session(self, name):
        path = self.root / name
        path.mkdir(exist_ok=True)
        s = Session(path)
        self.addCleanup(s.store.db.close)
        return s

    def test_defaults_and_project_scope(self):
        self.assertEqual(self.p.options, BASE)
        self.p.update({"palette": "violet", "attempts": 2})
        self.p.scope = "project"
        self.p.update({"attempts": 1})
        self.assertEqual(self.session("demo").preferences.options["attempts"], 1)
        other = self.session("second").preferences
        self.assertEqual(other.options["palette"], "violet")
        self.assertEqual(other.options["attempts"], 2)
        self.assertFalse(list(self.app.root.iterdir()))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_migrate_and_corruption(self):
        self.path.write_text('{"version":1,"values":{"animations":false}}')
        prefs = Preferences(self.app.store)
        self.assertFalse(prefs.options["motion"])
        prefs.update({"stars": False})
        self.assertEqual(json.loads(self.path.read_bytes())["version"], 2)
        self.path.write_bytes(b"invalid")
        recovered = Preferences(self.app.store)
        self.assertEqual(recovered.options, BASE)
        self.assertEqual(next(self.home.glob("*.corrupt-*")).read_bytes(), b"invalid")

    def test_never_overwrite_future_or_symlink(self):
        version = '{"version":19,"values":{}}'
        self.path.write_text(version)
        with self.assertRaises(ValueError):
            Preferences(self.app.store).update({"fps": 20})
        self.assertEqual(self.path.read_text(), version)
        target = self.home / "other"
        self.path.rename(target)
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            Preferences(self.app.store).update({"fps": 20})
        self.assertEqual(target.read_text(), version)

    def test_validation_atomic_and_secrets(self):
        self.p.update({"stars": False})
        original = self.path.read_bytes()
        for bad in (
            {"api_key": "private"},
            {"startup": "direct"},
            {"fps": True},
            {"attempts": 0},
            {"speed": float("nan")},
            {"network": True},
        ):
            with self.assertRaises(ValueError):
                self.p.update(bad)
        with (
            patch(
                "continuum_code.terminal.preferences.os.replace", side_effect=OSError
            ),
            self.assertRaises(OSError),
        ):
            self.p.update({"fps": 10})
        self.assertEqual(original, self.path.read_bytes())
        self.assertEqual(self.p.options["fps"], 20)
        with patch.dict(os.environ, OPENAI_API_KEY="never-export"):
            self.p.export()
        self.assertNotIn("never-export", self.p.export_file.read_text())
        self.assertNotIn(str(self.root), self.p.export_file.read_text())

    def test_import_export_reset_and_denial(self):
        self.p.update({"stars": False})
        self.p.export()
        self.p.update({"stars": True})
        for action in ("import", "reset", "export"):
            with patch("continuum_code.terminal.settings.simple", return_value=action):
                settings.open_menu(self.app, "Advanced", lambda _: False)
            self.assertTrue(read(self.path)["stars"])
            self.assertFalse(read(self.p.export_file)["stars"])
        self.p.import_file()
        self.assertFalse(self.p.options["stars"])
        with patch("continuum_code.terminal.settings.simple", return_value="reset"):
            settings.open_menu(self.app, "Advanced", lambda _: True)
        self.assertEqual(self.p.options, BASE)

    def test_bad_import_preserves_preferences_and_history(self):
        self.p.update({"color": "16"})
        before = self.path.read_bytes()
        for invalid in (
            "[" * 2000 + "]" * 2000,
            '{"version":2,"values":{"startup":"direct"}}',
        ):
            self.p.export_file.write_text(invalid)
            with self.assertRaises(ValueError):
                self.p.import_file()
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(self.app.history, [])
            self.assertEqual(self.app.mode, "isolated")

    def test_parallel_writers_merge_and_guard_destructive_replace(self):
        second = Preferences(self.app.store)
        self.p.update({"stars": False})
        second.update({"fps": 5})
        self.assertEqual(read(self.path), {"fps": 5, "stars": False})
        with self.assertRaises(ValueError):
            self.p.update({}, replace=True)

    def test_navigation_and_search(self):
        m = settings.Menu(self.app, "General")
        for k in ("\033[C", "\033[Z", "\t", "\033[B", " "):
            m.handle(k)
        self.assertFalse(self.p.options["ambient"])
        m.handle("g")
        for k in "/pictures":
            m.handle(k)
        self.assertEqual(m.rows()[0][0], "fps")
        m.handle("\r")
        self.assertEqual(m.prefs.options["fps"], 24)
        self.assertEqual(read(self.p.paths["project"]), {"fps": 24})
        self.assertIsNone(m.handle("\033"))
        self.assertEqual(m.handle("\033"), "close")

    def test_universe_preferences_survive_both_scopes(self):
        menu = settings.Menu(self.app, "Appearance")
        keys = {
            "universe",
            "conversation",
            "stars",
            "nebula",
            "reactive",
            "jets",
            "intensity",
            "chat_intensity",
            "scale",
            "particles",
            "speed",
            "transition",
            "adaptive",
            "focus",
        }
        self.assertEqual(menu.value("scale"), "70%")
        self.assertEqual(menu.value("chat_intensity"), "30%")
        for index, (key, _, _) in enumerate(menu.rows()):
            if key in keys:
                menu.row = index
                menu.handle(" ")
        self.assertEqual(menu.changed, keys)
        self.assertEqual(set(read(self.path)), keys)
        menu.handle("g")
        menu.row = next(i for i, row in enumerate(menu.rows()) if row[0] == "scale")
        menu.handle(" ")
        opts = Preferences(self.app.store).options
        self.assertEqual(opts["scale"], 0.9)
        self.assertFalse(opts["jets"])
        self.assertTrue(opts["focus"])
        for invalid in ({"scale": 4.0}, {"focus": 0}, {"transition": -1.0}):
            with self.assertRaises(ValueError):
                self.p.update(invalid)

    def test_paste_cannot_operate_menu(self):
        m = settings.Menu(self.app, "Appearance")
        for k in ("\033[200~", "\t", " ", "\r", "\033[201~"):
            self.assertIsNone(m.handle(k))
        self.assertFalse(self.path.exists())

    def test_menu_rows_point_to_supported_commands(self):
        self.assertEqual(len(settings.TABS), 11)
        self.assertIn("Banner", settings.TABS)
        m = settings.Menu(self.app, "Appearance")
        for rows in settings.PAGES.values():
            for key, label, hint in rows:
                self.assertTrue(label and hint and m.value(key))
                if key.startswith("/"):
                    self.assertIn(key.split()[0], COMMANDS)

    def test_permissions_delegated_without_elevation(self):
        with (
            patch(
                "continuum_code.terminal.settings.simple", return_value="/permissions"
            ),
            patch(
                "continuum_code.terminal.terminal_ui.Terminal.workspace",
                return_value="2",
            ),
            patch("builtins.input", return_value=""),
        ):
            self.app.command("/settings")
        self.assertEqual(self.app.mode, "isolated")

    def test_keyboard_shortcut(self):
        editor = view.Composer()
        self.assertTrue(editor.edit("\x07"))
        self.assertEqual(editor.text, "/settings")

    def test_slash_controls(self):
        for cmd in (
            "/settings",
            "/theme",
            "/ambient",
            "/effects",
            "/model",
            "/status",
            "/permissions",
            "/memory",
            "/doctor",
            "/help",
        ):
            self.assertIn(cmd, COMMANDS)
        self.app.command("/theme Original")
        self.app.command("/ambient off")
        self.app.command("/effects off")
        prefs = self.session("demo").preferences.options
        self.assertEqual(prefs["theme"], "Original")
        self.assertFalse(prefs["ambient"] or prefs["reactive"])
        for cmd in ("/theme ???", "/ambient 0", "/effects false"):
            with self.assertRaises(ValueError):
                self.app.command(cmd)
        with patch(
            "continuum_code.terminal.settings.simple", return_value="close"
        ) as select:
            self.app.command("/effects")
            menu = select.call_args.args[0]
            self.assertEqual(menu.rows()[menu.row][0], "reactive")
