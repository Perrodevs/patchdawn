"""Doctor mode finds real problems, changes nothing and explains itself plainly."""

import errno
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, checkup, profiles, selftest
from continuum_code.core.checkup import BAD, INFO, LOOK, OK, Finding
from continuum_code.execution import owned
from continuum_code.models.providers import Model
from continuum_code.security import network
from continuum_code.terminal import settings

ROOT = Path(__file__).resolve().parents[2]


class Doctor(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = base / "data"
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.home)))
        self.yes = self.enterContext(patch.object(app, "yes", return_value=False))
        self.models = self.enterContext(
            patch.object(checkup.providers, "models", return_value=["m"])
        )
        self.ask = self.enterContext(
            patch.object(checkup.providers, "ask", return_value={"answer": "ready"})
        )
        self.enterContext(
            patch.object(checkup.assistant, "listeners", return_value="none")
        )
        self.trial = self.enterContext(
            patch.object(selftest, "run", return_value=[("Chats", 3, [])])
        )
        self.s = app.Session(None, profile=profiles.Profile("Companion", "Companion"))
        self.addCleanup(self.s.store.db.close)
        self.s.model = Model("LM Studio", "m")

    def say(self, line="/doctor"):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def test_all_well(self):
        text = self.say()
        self.assertIn("✓ Everything works.", text)
        self.assertIn("✓ Chats · 3 checked, all fine.", text)
        self.assertEqual(self.s.history, [])
        # A script is not asked, so the internet stays out.
        self.yes.assert_not_called()
        self.assertIn("Internet · Not checked", text)

    def test_the_internet_waits_for_a_yes(self):
        self.s.interactive = True
        with patch("continuum_code.knowledge.web.fetch") as fetch:
            self.say()
            fetch.assert_not_called()
            self.yes.return_value = True
            self.assertIn("Wikipedia and GitHub answer", self.say())
            self.assertEqual(
                [c.args[0] for c in fetch.call_args_list], [u for _, u in checkup.SITES]
            )
            fetch.side_effect = OSError
            self.assertIn("No answer from Wikipedia", self.say())

    def test_a_missing_ai_offers_to_choose_one(self):
        self.models.side_effect = ValueError("down")
        self.s.interactive = True
        with (
            patch.object(checkup.view, "ask", return_value="1") as asked,
            # What /setup finds on this computer is not part of this test.
            patch.object(app, "pick_model", return_value=None),
            patch.object(self.s, "command", wraps=self.s.command) as run,
            patch.object(self.s, "_command", wraps=self.s._command) as inner,
        ):
            text = self.say()
        self.assertIn("LM Studio does not answer", text)
        self.assertIn("start its server", text)
        self.assertIn("Fix one now? 1", str(asked.call_args_list[0]))
        self.assertIn("/setup", str(run.call_args_list + inner.call_args_list))
        self.ask.assert_not_called()

    def test_findings_about_the_ai(self):
        self.models.return_value = ["other"]
        self.assertEqual(checkup.server(self.s).fix, "/setup")
        self.models.return_value = []
        self.assertEqual(checkup.server(self.s).fix, "/fit")
        self.ask.side_effect = ValueError("The model stopped.")
        self.assertIn("did not answer", checkup.answer(self.s).text)
        self.ask.side_effect = None
        self.ask.return_value = {"answer": " "}
        self.assertEqual(checkup.answer(self.s).mark, BAD)
        self.models.reset_mock()
        self.s.model = Model("OpenAI", "x")
        self.assertEqual(checkup.server(self.s).mark, INFO)
        self.models.assert_not_called()

    def test_data_isolation_and_privacy(self):
        self.assertEqual(checkup.data(self.s).mark, OK)
        with patch.object(
            checkup.session_schema, "integrity", side_effect=ValueError("bad")
        ):
            found = checkup.data(self.s)
        self.assertEqual(found.mark, BAD)
        self.assertIn(str(self.home), found.advice)
        with patch.object(checkup.shutil, "disk_usage") as disk:
            disk.return_value.free = 2**30
            self.assertIn("1.0 GB", checkup.data(self.s).text)
        with patch.object(checkup.sandbox, "problem", return_value="No tool."):
            self.assertEqual(checkup.isolation(self.s).mark, LOOK)
        with patch.object(
            checkup.assistant, "listeners", return_value="Warning · open"
        ):
            self.assertIn("Other computers", checkup.exposed(self.s).text)

    def test_a_failed_function_is_named(self):
        self.trial.return_value = [("Chats", 3, [["/rename", "KeyError: x"]])]
        text = self.say()
        self.assertIn("1 of 3 failed · /rename", text)
        self.assertIn("KeyError: x", text)
        self.assertNotIn("Everything works", text)

    def test_a_broken_check_never_closes_the_program(self):
        with (
            patch.object(checkup, "extras", side_effect=KeyError("x")),
            patch.object(selftest, "run", side_effect=OSError("no space")),
        ):
            text = self.say()
        self.assertIn("Extras · This could not be checked", text)
        self.assertIn("Functions · They could not be tried", text)

    def test_the_check_when_opening(self):
        self.assertEqual(checkup.opening(self.s), "")
        menu = settings.Menu(self.s, "General")
        self.assertEqual(menu.rows()[0][0], "/doctor")
        menu.row = 1
        self.assertEqual(menu.value("doctor"), "off")
        self.say(menu.handle("\r"))
        self.assertEqual(menu.value("doctor"), "on")
        self.assertEqual((self.home / checkup.NAME).stat().st_mode & 0o777, 0o600)
        self.assertEqual(checkup.opening(self.s), "Doctor · all well")
        self.models.side_effect = ValueError
        self.assertIn("does not answer", checkup.opening(self.s))
        self.ask.assert_not_called()
        self.trial.assert_not_called()
        self.say(menu.handle("\r"))
        self.assertEqual(checkup.opening(self.s), "")
        with self.assertRaisesRegex(ValueError, "Use /doctor"):
            self.say("/doctor maybe")

    def test_a_chat_hides_settings_that_need_a_project(self):
        keys = {key for t in settings.TABS for key, *_ in settings.PAGES[t]}
        shown = set()
        for tab in settings.TABS:
            shown |= {row[0] for row in settings.Menu(self.s, tab).rows()}
        self.assertIn("/workspace", keys)
        self.assertNotIn("/workspace", shown)
        self.assertIn("/remember", shown)
        self.assertEqual(settings.tab("Models & Providers"), "AI")
        self.assertEqual(settings.tab("nothing"), "General")


class Trial(unittest.TestCase):
    """The real trial, in its own process."""

    def test_every_function_answers_in_a_disposable_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve() / "data"
            with patch.dict(os.environ, CONTINUUM_HOME=str(home)):
                rows = list(selftest.run())
            self.assertFalse(home.exists())
        self.assertEqual([r for r in rows if r[2]], [])
        self.assertEqual(len(rows), len(selftest.CHAT) + len(selftest.PROJECT))

    def test_no_command_is_forgotten(self):
        tried = {
            line.split()[0]
            for areas in (selftest.CHAT, selftest.PROJECT)
            for steps in areas.values()
            for line, _ in steps
        }
        self.assertEqual(set(app.COMMANDS) - tried, set(selftest.LEFT_OUT))

    def test_a_broken_function_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            code = selftest.CODE.replace(
                "; main()",
                "; from continuum_code.core import app; "
                "app.Session.show_commands = lambda *a, **k: 1 / 0; main()",
            )
            with patch.object(selftest, "CODE", code):
                rows = {r[0]: r[2] for r in selftest.run()}
            self.assertIn("ZeroDivisionError", str(rows["Look and settings"]))
            self.assertEqual(os.listdir(folder), [])

    def test_a_trial_that_stops_is_reported(self):
        with patch.object(selftest, "CODE", "raise SystemExit('gone')"):
            self.assertEqual(
                list(selftest.run()), [("The trial itself", 1, [["start", "gone"]])]
            )

    def test_a_trial_that_closes_while_it_is_stopped_is_reported(self):
        for error in (errno.EPERM, errno.ESRCH):
            with (
                self.subTest(error=errno.errorcode[error]),
                patch.object(selftest, "CODE", "raise SystemExit('gone')"),
                patch.object(selftest.subprocess.Popen, "poll", return_value=None),
                patch.object(owned, "_signal", return_value=error),
            ):
                self.assertEqual(
                    list(selftest.run()),
                    [("The trial itself", 1, [["start", "gone"]])],
                )

    def test_offline_mode_lets_only_the_exact_trial_start(self):
        run = selftest.arguments()
        env = selftest.environment("/tmp")
        accept = lambda args, env: network._trial(
            "subprocess.Popen", (args[0], args, None, env)
        )
        self.assertTrue(accept(run, env))
        self.assertFalse(accept(run, None))
        self.assertFalse(accept(run, env | {"CONTINUUM_OFFLINE": "0"}))
        self.assertFalse(accept([*run[:4], "print(1)", *run[5:]], env))
        self.assertFalse(accept([*run, "more"], env))
        self.assertFalse(network._trial("os.posix_spawn", (run[0], run, env)))
        code = (
            "from continuum_code.core import selftest; "
            "from continuum_code.security import network; network.active(); "
            "print(all(not r[2] for r in selftest.run()))"
        )
        out = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=ROOT,
            env=os.environ | {"CONTINUUM_OFFLINE": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(out.stdout.strip(), "True", out.stderr)


class Summary(unittest.TestCase):
    def test_every_problem_says_what_to_do(self):
        with redirect_stdout(io.StringIO()) as out:
            checkup.finish(
                None, [Finding(BAD, "AI", "Off.", "Open it.", "/setup")], False
            )
        for text in ("1 thing to look at", "Open it.", "/setup"):
            self.assertIn(text, out.getvalue())
