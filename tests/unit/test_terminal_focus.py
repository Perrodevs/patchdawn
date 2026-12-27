"""Focus reports pause terminal animation without acting as keystrokes."""

import os
import pty
import threading
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from continuum_code.terminal import console_view as view
from continuum_code.terminal import settings


class TerminalFocus(unittest.TestCase):
    def setUp(self):
        self.ui = view.Composer()
        self.enterContext(patch.object(view, "_active", self.ui))
        self.enterContext(patch.object(view, "frame"))
        self.enterContext(
            patch("shutil.get_terminal_size", return_value=os.terminal_size((120, 32)))
        )
        self.ui.resize()

    def feed(self, data):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        os.write(w, data)
        os.close(w)
        self.enterContext(patch.object(view, "keys", return_value=nullcontext(r)))
        return r

    def test_terminal_reporting_is_paired_even_on_interrupt(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        writes = []
        with (
            os.fdopen(slave) as terminal,
            patch("sys.stdin", terminal),
            patch.object(view, "emit", writes.append),
            self.assertRaises(KeyboardInterrupt),
            view.keys(),
        ):
            self.assertIn("\033[?1004h", writes[-1])
            raise KeyboardInterrupt
        self.assertIn("\033[?1004l", writes[-1])

    def test_split_utf8_and_menu_selection_survive_focus_changes(self):
        ui = self.ui
        ui.menu = 2
        ui.dismiss = True
        fd = self.feed(b"\xc3\033[O\033[I\xb1")
        for focused in (True, False, True):
            ui.edit(view.key(fd, ui.decoder))
            self.assertEqual(ui.focused, focused)
            self.assertEqual(ui.menu, 2)
            self.assertTrue(ui.dismiss)
        ui.edit(view.key(fd, ui.decoder))
        self.assertEqual(ui.text, "ñ")
        self.assertIsNone(ui._engine)

    def test_paste_cannot_suspend_a_prompt_or_send_it_early(self):
        self.feed(b"\033[200~A\033[O\rB\033[201~\r")
        with patch.object(self.ui, "draw"):
            line = self.ui.prompt(MagicMock(history=[]), 0, {}, None)
        self.assertEqual(line, "A\nB")
        self.assertTrue(self.ui.focused)

    def test_repeated_focus_events_pause_visual_clocks_only(self):
        ui = self.ui
        ui.full = True
        ui.started = 5
        ui.intro = 9
        ui.transition_start = 9.8
        with patch("time.monotonic", return_value=10) as clock:
            engine = ui.engine
            ui.set_focused(False)
            clock.return_value = 55
            ui.set_focused(False)
            self.assertFalse(engine.focused)
            self.assertEqual(ui.refresh_delay(0.1), 0.1)
            with patch.object(ui, "scene") as scene:
                ui.tick()
                scene.assert_not_called()
            clock.return_value = 110
            ui.set_focused(True)
            self.assertTrue(engine.focused)
            self.assertEqual(ui.intro, 109)
            self.assertAlmostEqual(ui.transition_start, 109.8)
            self.assertEqual(ui.started, 5)
            with patch.object(ui, "scene", return_value="") as scene:
                ui.tick()
                scene.assert_called_once()

    def test_hidden_replacement_engine_and_no_background(self):
        ui = self.ui
        ui.set_focused(False)
        self.assertFalse(ui.engine.focused)
        view.configure(ui.options | {"ambient": False})
        self.assertFalse(ui.engine.focused)
        ui.set_focused(True)
        self.assertTrue(ui.engine.focused)
        self.assertEqual(ui.refresh_delay(0.1), 0.1)
        self.assertEqual(ui.scene(), "")

    def test_background_work_keeps_running_and_keeps_the_draft(self):
        ui = self.ui
        ui.session = SimpleNamespace(model=SimpleNamespace(provider="local"))
        ui.started = 1
        self.feed(b"\033[Ox\033[Iy")
        read = threading.Event()
        edit = ui.edit

        def edited(k, working):
            edit(k, working)
            if k == "y":
                read.set()

        with (
            patch.object(ui, "draw"),
            patch.object(ui, "edit", edited),
            patch("os.kill") as interrupt,
            view.working(),
        ):
            self.assertTrue(read.wait(3))
            interrupt.assert_not_called()
            self.assertEqual(ui.engine.react.state, "THINKING")
            self.assertTrue(ui.focused)
            self.assertEqual(ui.text, "xy")

    def test_reports_do_not_answer_an_approval(self):
        self.ui.compact = True
        self.ui.session = SimpleNamespace(mode="isolated")
        self.feed(b"\033[O\033[200~y\r\033[201~\033[In\r")
        with patch.object(view, "discard_input"):
            self.assertEqual(view.ask("Apply?", approval=True), "n")
        self.assertTrue(self.ui.focused)

    def test_settings_preview_is_suspended_too(self):
        session = MagicMock()
        session.preferences.options = view.DEFAULTS
        menu = settings.Menu(session, "General")
        with (
            patch.object(menu, "rows", return_value=(("transition", "Fade", ""),)),
            patch.object(menu, "value", return_value="0.6"),
            patch.object(menu, "shown", return_value=view.DEFAULTS),
        ):
            menu.draw(self.ui)
            preview = menu.preview
            self.ui.set_focused(False)
            with patch.object(preview, "draw", return_value="") as draw:
                menu.draw(self.ui)
                menu.draw(self.ui)
                self.assertFalse(preview.focused)
                draw.assert_not_called()
                self.ui.set_focused(True)
                menu.draw(self.ui)
                self.assertTrue(preview.focused)
                draw.assert_called_once()
