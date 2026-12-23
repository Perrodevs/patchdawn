"""Browser and provider responses are simulated. Use a real disposable session."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.execution.web_check import WebResult, wrapper_repair
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model, propose

PAGE = "site/index.html"
JS = "site/main.js"
HTML = '<script src="main.js"></script>'
TAIL = "'}]}" + chr(96) * 3 + "{"
ERROR = "Invalid or unexpected token"
GRID = "idle, arrow key and restart"


def reply(path, before, after):
    return {
        "reply": "proposal",
        "edits": [{"file": path, "before": before, "after": after}],
    }


class WebRetry(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(tmp / "state")))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch("continuum_code.core.app.web_ready", return_value=True))
        self.web = self.enterContext(patch("continuum_code.core.app.inspect_web"))
        self.test_runner = self.enterContext(
            patch("continuum_code.core.app.test", return_value=(False, "fallo Python"))
        )
        self.ask = self.enterContext(patch("builtins.input", return_value="s"))
        self.root = tmp / "local"
        self.root.mkdir()
        (self.root / "test_other.py").write_text("assert False")
        self.s = self.session()
        self.s.mode = "direct"

    def session(self):
        s = Session(self.root)
        self.addCleanup(s.store.db.close)
        return s

    def stage(self):
        self.s.files.update({PAGE: HTML, JS: "start();" + TAIL})

    def test_create_then_fill_missing_then_repair(self):
        self.web.side_effect = [WebResult(False, ERROR), WebResult(True, "ok")]
        with patch(
            "continuum_code.core.app.propose",
            side_effect=[reply(PAGE, "", HTML), reply(JS, "", "start();" + TAIL)],
        ) as model:
            self.s.command("Crea un juego web")
        self.assertEqual(model.call_count, 2)
        self.assertEqual(self.web.call_count, 2)
        self.ask.assert_called_once()
        self.assertNotIn("test_other.py", self.web.call_args.args[0])
        self.test_runner.assert_not_called()
        self.assertEqual((self.root / JS).read_text(), "start();")
        self.assertEqual((self.root / PAGE).read_text(), HTML)

    def test_resume_verifies_three_times_then_decline_integration(self):
        self.stage()
        self.s.files[JS] = (
            "function update() {\n    const head = { x: snake[0].x + velocity.x, y: snake[0].y + velocity.y };\n}\n"
            + self.s.files[JS]
        )
        self.s.save()
        session = self.session()
        session.resume(str(self.s.store.id))
        self.web.side_effect = [
            WebResult(False, ERROR),
            WebResult(False, GRID + " · collision while idle", "grid"),
            WebResult(True, GRID, "grid"),
        ]
        self.ask.side_effect = ["s", "n"]
        with patch("continuum_code.core.app.propose", side_effect=AssertionError):
            session.command("/web " + PAGE)
        self.assertEqual(self.ask.call_count, 2)
        self.assertEqual(self.web.call_count, 3)
        self.assertFalse((self.root / PAGE).exists())
        self.assertIn("draw(); return;", session.pending()[JS][1])
        self.assertTrue(session.pending()[JS][1].endswith("start();"))
        self.assertEqual(
            [i["test_result"] for i in session.history if "test_result" in i],
            [False, False, True],
        )

    def test_web_retry_is_an_edit_even_after_empty_response(self):
        self.web.side_effect = [WebResult(False, ERROR), WebResult(True, "ok")]
        new = reply(PAGE, "", HTML)
        new["edits"].extend(reply(JS, "", "wrong();")["edits"])
        with patch(
            "continuum_code.core.app.propose",
            side_effect=[
                new,
                {"edits": [], "reply": "ok"},
                reply(JS, "wrong", "right"),
            ],
        ) as ask:
            self.s.run("Crea una web")
        for call in ask.call_args_list[1:]:
            self.assertEqual(set(call.args[1]), {PAGE, JS})
            self.assertNotIn("Crea una web", call.args[3])
            self.assertIn("wrong();", call.args[3])
        self.assertEqual((self.root / JS).read_text(), "right();")

    def test_never_force_creation_when_repairing(self):
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch(
                "continuum_code.models.providers.ask",
                return_value={"reply": "ok", "edits": []},
            ) as ask,
        ):
            propose(Model(), {JS: "wrong();"}, [], "Crea una web", ERROR)
        ask.assert_called_once()

    def test_unrelated_edit_is_blocked(self):
        self.stage()
        self.web.return_value = WebResult(False, "bad")
        with (
            patch(
                "continuum_code.core.app.propose",
                return_value=reply("test_other.py", "False", "True"),
            ),
            self.assertRaisesRegex(ValueError, "outside"),
        ):
            self.s.command("/web " + PAGE)
        self.assertEqual(self.s.files["test_other.py"], "assert False")
        self.assertEqual(self.s.pending()[JS][1], "start();" + TAIL)
        self.assertFalse((self.root / PAGE).exists())

    def test_denial_keeps_pending(self):
        self.stage()
        self.ask.return_value = "n"
        self.s.command("/web " + PAGE)
        self.web.assert_not_called()
        self.assertEqual(self.s.pending()[JS][1], "start();" + TAIL)

    def test_full_test_still_runs_python(self):
        self.stage()
        self.web.return_value = WebResult(True, "ok")
        self.s.command("/test")
        self.test_runner.assert_called_once()
        self.assertFalse(self.s.history[-1]["test_result"])

    def test_existing_folder_and_mixed_batch_keep_suites(self):
        self.stage()
        self.s.files["another.py"] = "x=2"
        self.assertFalse(self.s.standalone_site(PAGE))
        del self.s.files["another.py"]
        (self.root / "site").mkdir()
        self.assertFalse(self.s.standalone_site(PAGE))

    def test_no_ambiguous_cleanup(self):
        files = {JS: "start();" + TAIL}
        self.assertIsNone(wrapper_repair(files, files, ERROR))
        self.assertIsNone(wrapper_repair(files, {}, "network error"))
        self.assertIsNone(wrapper_repair({JS: files[JS] + "more();"}, {}, ERROR))
        self.assertIsNone(wrapper_repair({**files, "b.js": files[JS]}, {}, ERROR))

    def test_probe_loss_blocks_integration(self):
        self.stage()
        self.web.side_effect = [
            WebResult(False, GRID + " · error", "grid"),
            WebResult(True, "gameplay unverified"),
        ]
        with patch(
            "continuum_code.core.app.propose", return_value=reply(JS, "start", "run")
        ):
            self.s.authorize(PAGE, runs=2, web_task=True)
            self.s.check()
            self.s.run("repara", repair=self.s.verified["repair"])
        self.assertFalse((self.root / JS).exists())
        self.assertFalse(self.s.history[-1]["test_result"])

    def test_unsupported_canvas_stays_pending_in_direct(self):
        self.web.return_value = WebResult(None, "gameplay unverified")
        with patch(
            "continuum_code.core.app.propose",
            return_value=reply(PAGE, "", "<canvas></canvas>"),
        ) as model:
            self.s.run("Crea una página")
        model.assert_called_once()
        self.web.assert_called_once()
        self.ask.assert_called_once()
        self.assertFalse((self.root / PAGE).exists())
        self.assertFalse(self.s.history[-1]["pending_test"])
        self.ask.return_value = "n"
        self.s.command("/apply")
        self.assertIn("incomplete", self.ask.call_args.args[0])
        self.assertIn(PAGE, self.s.pending())

    def test_report_text_cannot_fake_probe(self):
        self.stage()
        self.web.side_effect = [
            WebResult(False, GRID + " · collision while idle", "grid"),
            WebResult(True, GRID),
        ]
        self.s.authorize(PAGE, runs=2, web_task=True)
        self.assertFalse(self.s.check()[0])
        passed, report = self.s.check()
        self.assertFalse(passed)
        self.assertIn("Gameplay check lost", report)

    def test_runtime_location_targets_middle_of_script(self):
        self.stage()
        self.s.files[JS] = "// old\n" * 800 + "badCall();\n" + "// last\n" * 800
        self.web.side_effect = [
            WebResult(False, "not defined", location=(JS, 801)),
            WebResult(True, "ok"),
        ]
        self.ask.side_effect = ["s", "n"]
        with patch(
            "continuum_code.core.app.propose",
            return_value=reply(JS, "badCall", "render"),
        ) as model:
            self.s.command("/web " + PAGE)
        prompt = model.call_args.args[3]
        self.assertIn("line 801", prompt)
        self.assertIn("badCall();", prompt)
        self.assertLess(len(prompt), 2000)
        self.assertIn("render();", self.s.files[JS])

    def test_location_cannot_request_an_unrelated_file(self):
        from continuum_code.execution.web_check import repair_context

        context = repair_context(
            {JS: "hello();", "other.js": "PRIVATE"}, {JS}, "broken", ("other.js", 1)
        )
        self.assertNotIn("PRIVATE", context)

    def test_counter_checks_the_change_not_the_label(self):
        from continuum_code.execution.web_check import stalled_counter

        self.assertTrue(stalled_counter("+1", "Contador 0 +1", "Contador 0 +1"))
        self.assertTrue(stalled_counter("Add", "Counter 0", "Counter 10"))
        self.assertFalse(stalled_counter("+1", "Contador 0 +1", "Contador 1 +1"))
        self.assertFalse(stalled_counter("Reiniciar", "Contador 0", "Contador 0"))
        self.assertFalse(stalled_counter("Sumar", "Total 0", "Total 0"))
