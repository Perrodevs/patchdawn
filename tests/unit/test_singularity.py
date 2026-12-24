import os
import re
import tempfile
import unittest
from unittest.mock import patch

from continuum_code.worlds.engine.singularity import DEFAULTS, Engine, Reaction, depth


class SceneTests(unittest.TestCase):
    def test_levels_and_ascii(self):
        for env, expected in [
            ({"TERM": "dumb"}, "mono"),
            ({"TERM": "vt100"}, "16"),
            ({"TERM": "xterm-256color"}, "256"),
            ({"COLORTERM": "truecolor"}, "truecolor"),
            ({"NO_COLOR": "1"}, "mono"),
        ]:
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(depth(), expected)
                frame = Engine({**DEFAULTS, "ascii": True}).draw(3, 2, 126, 40)
                self.assertTrue(frame.isascii())
                self.assertEqual("38;2;" in frame, expected == "truecolor")
                self.assertEqual("38;5;" in frame, expected == "256")
                if expected == "mono":
                    self.assertNotRegex(frame, r"\x1b\[[1-9][0-9;]*m")

    def test_differential_and_geometry(self):
        scene = Engine(DEFAULTS)
        now = scene.react.last
        first = scene.draw(7, 1, 126, 46, now=now)
        self.assertFalse(scene.draw(7, 1, 126, 46, now=now))
        self.assertEqual(scene.front[22 * 126 + 63], 0)
        self.assertGreater(max(scene.front), 20)
        delta = scene.draw(7, 1, 126, 46, now=now + 0.1)
        self.assertLess(len(delta), len(first))
        self.assertIn("[4;2H", scene.draw(4, 2, 44, 10))
        for y, x in re.findall(r"\[(\d+);(\d+)H", delta):
            self.assertTrue(7 <= int(y) < 53 and 1 <= int(x) <= 126)
        self.assertLessEqual(len(scene.scene.dust), 180)

    def test_still_and_states(self):
        scene = Engine({**DEFAULTS, "motion": False})
        scene.draw(1, 1, 50, 16)
        self.assertFalse(scene.draw(1, 1, 50, 16, now=scene.react.last + 2))
        scene.react.set("STREAMING")
        self.assertFalse(scene.draw(1, 1, 80, 24, force=True))
        react = Reaction()
        for state, color in [
            ("THINKING", "gold"),
            ("EXECUTING", "blue"),
            ("WAITING FOR APPROVAL", "gold"),
            ("ERROR", "red"),
        ]:
            react.set(state)
            self.assertEqual(react.step(react.since + 0.1, DEFAULTS)[2], color)
        for state in ("CANCELLED", "SUCCESS", "ERROR"):
            react.set(state)
            react.step(react.since + 1, DEFAULTS)
            if state == "ERROR":
                self.assertEqual(react.state, "ERROR")
                react.step(react.since + 2.5, DEFAULTS)
                self.assertEqual(react.state, "ERROR")
                react.step(react.since + 2.7, DEFAULTS)
            self.assertEqual(react.state, "IDLE")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        # Never read the preferences of whoever runs the tests.
        folder = self.enterContext(tempfile.TemporaryDirectory())
        values = {"TERM": "xterm-256color", "CONTINUUM_HOME": folder}
        self.enterContext(patch.dict(os.environ, values, clear=True))

    def test_terminals_and_low_bandwidth(self):
        for program, level in [
            ("Apple_Terminal", "256"),
            ("iTerm.app", "truecolor"),
            ("vscode", "truecolor"),
            ("ghostty", "truecolor"),
        ]:
            with patch.dict(os.environ, TERM_PROGRAM=program):
                self.assertEqual(depth(), level)
        for key, value in [("TERM", "xterm-kitty"), ("WT_SESSION", "test")]:
            with patch.dict(os.environ, {key: value}):
                self.assertEqual(depth(), "truecolor")
        with patch.dict(os.environ, SSH_TTY="tty"):
            engine = Engine(DEFAULTS)
            engine.draw(1, 1, 100, 30)
            self.assertLessEqual(engine.hz, 6)
        with patch.dict(os.environ, CONTINUUM_REDUCE_MOTION="1"):
            self.assertFalse(Engine(DEFAULTS).motion)

    def test_menu_colors_and_picker_obey_preferences(self):
        from continuum_code.terminal import console_view as view

        for level in ("mono", "16"):
            ui = view.Composer({**DEFAULTS, "color": level, "ambient": False})
            with patch.object(view, "_active", ui), patch.object(view, "emit") as emit:
                view.stage(view.Stage.PROJECT_SELECTION)
                self.assertIsNone(ui._engine)
                self.assertEqual(ui.stage, view.Stage.PROJECT_SELECTION)
                emit.assert_not_called()
                self.assertNotIn(";5;", view.paint("text", view.PURPLE))
                if level == "mono":
                    self.assertEqual(view.paint("text", view.PURPLE), "text")
                self.assertIn("text", view.paint("text", view.BLUE))

    def test_timing_cap_and_buffer_reuse(self):
        engine = Engine({**DEFAULTS, "fps": 15, "particles": 80, "low_power": True})
        engine.draw(1, 1, 240, 86)
        a, b = engine.front, engine.back
        self.assertEqual(len(engine.scene.dust), 180)
        self.assertLessEqual(engine.hz, 6)
        self.assertFalse(engine.draw(1, 1, 240, 86, now=engine.due - 0.001))
        engine.draw(1, 1, 240, 86, now=engine.due)
        self.assertIn(engine.hz, range(1, 7))
        self.assertIs(engine.front, b)
        self.assertIs(engine.back, a)

    def test_idle_resize_and_ascii(self):
        from types import SimpleNamespace

        from continuum_code.terminal import console_view as view

        ui = view.Composer({**DEFAULTS, "ascii": True})
        model = SimpleNamespace(provider="LM Studio")
        ui.session = SimpleNamespace(history=[], model=model, mode="isolated")
        with patch.object(view, "_active", ui), patch.object(view, "emit") as emit:
            for w, h in [(39, 19), (165, 49), (78, 24)]:
                with patch(
                    "shutil.get_terminal_size", return_value=os.terminal_size((w, h))
                ):
                    view.welcome(ui.session, {})
                    self.assertTrue(emit.call_args.args[0].isascii())
                    ui.scene()
                    top, left, width, height = ui.engine.region
                    self.assertLessEqual(top + height, h - 4)
                    self.assertEqual(left + width - 1, w)
                    view.welcome(ui.session, {}, False)
                    self.assertFalse(ui.full)
                    ui.conversation()
                    self.assertEqual(ui.engine.region, (1, 1, w, h - 5))

    def test_transition_progresses_without_waiting_for_input(self):
        from types import SimpleNamespace

        from continuum_code.terminal import console_view as view

        ui = view.Composer()
        session = SimpleNamespace(
            history=[], mode="isolated", model=SimpleNamespace(provider="LM Studio")
        )
        with (
            patch.object(view, "_active", ui),
            patch("shutil.get_terminal_size", return_value=os.terminal_size((165, 49))),
            patch.object(view, "emit"),
            patch("select.select", side_effect=AssertionError("blocked transition")),
        ):
            view.welcome(session, {})
            ui.scene()
            scene = ui.engine.scene
            previous = ui.engine.react.phase
            view.welcome(session, {}, False)
            for secs in (0.0, 0.3, 0.7):
                with patch("time.monotonic", return_value=ui.transition_start + secs):
                    ui.conversation(force=True)
                    self.assertIs(scene, ui.engine.scene)
                    self.assertGreaterEqual(scene.projection[0], 0.69)
            self.assertGreater(ui.engine.react.phase, previous)
            self.assertAlmostEqual(scene.projection[0], 0.7)
            self.assertGreater(scene.projection[1], ui.width / 2)

    def test_response_excludes_background_updates(self):
        from threading import Event, Thread

        from continuum_code.terminal import console_view as view

        ui = view.Composer()
        ui.full = True
        ui.bottom, ui.width, ui.header = 35, 99, 7
        pending = Event()
        done = Event()

        def redraw():
            pending.set()
            with view._output:
                ui.tick()
            done.set()

        with patch.object(view, "_active", ui), patch.object(view, "emit") as emit:
            with view.output_stream():
                worker = Thread(target=redraw)
                worker.start()
                self.assertTrue(pending.wait(1))
                self.assertEqual(ui.engine.react.state, "STREAMING")
                for part in ("reply", " ", "line"):
                    view.emit(part)
                    ui.tick()
                self.assertFalse(done.is_set())
                self.assertEqual(
                    "".join(c.args[0] for c in emit.call_args_list), "reply line"
                )
            worker.join(timeout=1)
            self.assertTrue(done.is_set())
            self.assertEqual(ui.engine.react.state, "IDLE")
            self.assertIn("\x1b[", emit.call_args.args[0])

    def test_restore_after_interrupt_and_redirect(self):
        import io
        from contextlib import redirect_stdout

        from continuum_code.terminal import console_view as view

        with redirect_stdout(io.StringIO()) as out:
            with view.interactive():
                self.assertFalse(view.active())
            self.assertEqual(out.getvalue(), "")
            with (
                patch("sys.stdin.isatty", return_value=True),
                patch.object(out, "isatty", return_value=True),
                patch("continuum_code.memory.storage.home", side_effect=ValueError),
                patch(
                    "shutil.get_terminal_size", return_value=os.terminal_size((80, 24))
                ),
            ):
                with self.assertRaises(KeyboardInterrupt), view.interactive():
                    raise KeyboardInterrupt
                self.assertFalse(view.active())
                self.assertTrue(
                    out.getvalue().endswith("\x1b[r\x1b[?7h\x1b[?25h\x1b[?1049l")
                )
