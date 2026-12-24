"""Speed from real replies, honest advice, and cases made from proven fixes."""

import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import observations
from continuum_code.models import eval_tasks, evaluation, performance, providers
from continuum_code.models.model_fit import Machine
from continuum_code.models.providers import Model

MAC = Machine("Apple M5 Pro", 24576, 18186, 16, 600 * 1024**3)
SLOW, FAST = "qwen/qwen3.5-9b", "qwen2.5-coder-7b-instruct"


class Base(unittest.TestCase):
    names = (SLOW, FAST)

    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        self.files()
        observations.take()
        self.s = app.Session(self.root)
        self.s.model = Model("LM Studio", SLOW)
        self.addCleanup(self.s.store.db.close)
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.enterContext(
            patch(
                "continuum_code.models.providers.models",
                side_effect=lambda provider: list(self.names),
            )
        )
        self.enterContext(
            patch.object(performance.model_fit, "detect", return_value=MAC)
        )
        self.enterContext(
            patch("socket.socket.connect", side_effect=AssertionError("network"))
        )

    def files(self):
        pass

    def run_line(self, line):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def measure(self, model, good, seconds, window=8192):
        results = {
            t.name: ["pass" if i < good else "check", 1]
            for i, t in enumerate(eval_tasks.TASKS)
        }
        evaluation.save(
            self.s.store,
            Model("LM Studio", model),
            results,
            seconds,
            30,
            900,
            {"window": window, "attempts": 3},
        )

    def replies(self, model, count, wait, rate):
        for _ in range(count):
            observations.timing(
                "LM Studio",
                model,
                {"usage": {"completion_tokens": 100}},
                wait,
                wait + 100 / rate,
            )
        performance.save(self.s.store)


class Advice(Base):
    def test_every_value_says_where_it_comes_from(self):
        text = self.run_line("/tune")
        self.assertIn("models can use about 18 GB", text)
        self.assertIn("Estimate  writes about", text)
        self.assertIn("No data   results · /eval run", text)
        self.assertIn("Write or change code · no data", text)
        self.assertNotIn("Measured", text)
        self.replies(SLOW, 6, 1.5, 40)
        self.measure(SLOW, 30, 200)
        text = self.run_line("/tune")
        self.assertIn("Measured  writes 40 tokens/s · first word in 1.5 s", text)
        self.assertIn("Measured  30/30 in /eval · 200 s · today", text)
        self.assertIn("only model measured", text)
        self.assertIn("Talk and study · " + SLOW, text)

    def test_best_result_wins_unless_speed_matters_and_little_is_lost(self):
        store = self.s.store
        self.measure(SLOW, 30, 400)
        self.measure(FAST, 29, 90)
        found = performance.ranking(store, "LM Studio", self.names, "hard")
        self.assertEqual(found[0][0], SLOW)
        found = performance.ranking(store, "LM Studio", self.names, "hard", "speed")
        self.assertEqual(found[0][0], FAST)
        self.assertIn("can be chance", self.run_line("/tune best"))
        self.measure(FAST, 3, 10)
        found = performance.ranking(store, "LM Studio", self.names, "hard", "speed")
        self.assertEqual(found[0][0], SLOW)

    def test_comparison_says_when_conditions_differ(self):
        self.measure(SLOW, 30, 400)
        text = self.run_line("/tune compare 3.5 coder")
        self.assertIn("cannot be compared until both", text)
        self.measure(FAST, 10, 90, window=4096)
        text = self.run_line("/tune compare 3.5 coder")
        self.assertIn("Not equal conditions", text)
        self.assertIn("Only A solves", text)
        self.assertIn("unlikely to be chance", text)
        for bad in ("/tune compare qwen coder", "/tune compare x y", "/tune fast"):
            with self.assertRaises(ValueError):
                self.s.command(bad)

    def test_setup_changes_nothing_without_a_yes(self):
        self.measure(SLOW, 12, 400)
        self.measure(FAST, 30, 90)
        with (
            patch("continuum_code.core.app.remember_model") as remember,
            patch.object(performance.view, "ask", side_effect=["2", "3"] * 2),
        ):
            self.yes.return_value = False
            text = self.run_line("/tune setup")
            self.assertIn("Suggested · " + FAST, text)
            self.assertEqual(self.s.model.name, SLOW)
            self.assertFalse(self.s.preferences.options["low_power"])
            remember.assert_not_called()
            self.yes.return_value = True
            self.run_line("/tune setup")
            self.assertEqual(self.s.model.name, FAST)
            self.assertTrue(self.s.preferences.options["low_power"])
            remember.assert_called_once()

    def test_setup_without_data_recommends_nothing(self):
        self.yes.return_value = False
        with patch.object(performance.view, "ask", side_effect=["3", "1", "1", "1"]):
            self.assertIn("nothing honest to recommend", self.run_line("/tune setup"))
            self.assertIn("No replies measured yet", self.run_line("/tune setup"))


class Speed(unittest.TestCase):
    def test_a_real_stream_is_timed_without_keeping_text(self):
        class Server(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for event in (
                    {"choices": [{"delta": {"content": "hello"}}]},
                    {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                    {
                        "choices": [],
                        "usage": {
                            "prompt_tokens": 5,
                            "completion_tokens": 90,
                            "completion_tokens_details": {"reasoning_tokens": 40},
                        },
                    },
                ):
                    self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
                    self.wfile.flush()
                    threading.Event().wait(0.08)
                self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        observations.take()
        with (
            patch.dict(providers.LOCAL, {"LM Studio": server.server_port}),
            patch.object(providers, "models", return_value=["m"]),
        ):
            providers.request("LM Studio", "/v1/chat/completions", {"model": "m"})
        [(_, provider, model, wait, writing, tokens)] = observations.take()
        self.assertEqual((provider, model, tokens), ("LM Studio", "m", 50))
        self.assertGreater(writing, 0.1)
        self.assertGreaterEqual(wait, 0)
        self.assertEqual(observations.take(), [])


class Cases(Base):
    def files(self):
        (self.root / "shop").mkdir()
        (self.root / "shop/__init__.py").write_text("")
        (self.root / "shop/tax.py").write_text("RATE = 2\n")
        (self.root / "shop/cart.py").write_text(
            "from shop.tax import RATE\n\n\ndef total(x):\n    return x + RATE\n"
        )
        (self.root / "unrelated.py").write_text("DIARY = 'nothing'\n")
        (self.root / "test_cart.py").write_text(
            "import unittest\nfrom shop.cart import total\n\n\n"
            "class T(unittest.TestCase):\n    def test_total(self):\n"
            "        self.assertEqual(total(3), 6)\n"
        )

    def fix(self, new="    return x * RATE"):
        self.s.log("user", "Fix total in the cart, it must multiply", kind="request")
        old = (self.root / "shop/cart.py").read_text()
        self.s.files["shop/cart.py"] = old.replace("    return x + RATE", new)
        self.s.save()

    def test_a_proven_fix_becomes_a_case_and_measures_other_models(self):
        self.fix()
        with patch.object(app.view, "approval", return_value="y"):
            self.s.apply()
        text = self.run_line("/eval case add cart-total")
        self.assertIn("Proven", text)
        self.assertNotIn("unrelated", text)
        [case] = performance.eval_cases.cases(self.s.store)
        self.assertEqual(
            sorted(case.files),
            ["shop/__init__.py", "shop/cart.py", "shop/tax.py", "test_cart.py"],
        )
        self.assertIn("x + RATE", case.files["shop/cart.py"])
        good = {"file": "shop/cart.py", "before": "x + RATE", "after": "x * RATE"}

        def reply(model, messages, **options):
            self.assertNotIn("DIARY", json.dumps(messages))
            return {"reply": "ok", "edits": [good] if model.name == FAST else []}

        with (
            patch.object(providers, "ask", side_effect=reply),
            patch(
                "continuum_code.memory.context_window.loaded_limit",
                return_value=(8192, True),
            ),
        ):
            self.assertIn("0/1 of your cases", self.run_line("/eval case run"))
            self.assertIn("1/1 of your", self.run_line("/eval case run " + FAST))
        listed = self.run_line("/eval case")
        self.assertIn(FAST + " · solved", listed)
        self.assertIn("no changes proposed", listed)
        self.assertIn(
            "Your own cases · A 0/1 · B 1/1", self.run_line("/tune compare 3.5 coder")
        )
        # The fixed score never mixes with your cases.
        self.assertIn("No measurements yet", self.run_line("/eval"))
        self.assertIn("x * RATE", (self.root / "shop/cart.py").read_text())
        self.assertIn("x + RATE", self.run_line(f"/eval case show {case.id}"))
        self.run_line(f"/eval case forget {case.id}")
        db = self.s.store.db
        for table in ("eval_cases", "eval_case_runs"):
            self.assertEqual(
                db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0
            )

    def test_a_change_that_proves_nothing_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Nothing to learn"):
            self.s.command("/eval case add")
        self.fix("    return RATE + x")
        with self.assertRaisesRegex(ValueError, "No case saved"):
            self.s.command("/eval case add")
        self.assertEqual(performance.eval_cases.cases(self.s.store), [])

    def test_a_new_test_stays_hidden_and_secrets_are_refused(self):
        self.fix("    return x * RATE\n\n\ndef half(x):\n    return x / RATE")
        extra = "\n    def test_half(self):\n        from shop.cart import half\n        self.assertEqual(half(4), 2)\n"
        self.s.files["test_cart.py"] += extra
        self.s.save()
        prompt, files, checks = performance.eval_cases.build(self.s)
        self.assertNotIn("test_cart.py", files)
        self.assertIn("test_half", checks["test_cart.py"])
        self.assertIn("multiply", prompt)
        self.s.base["shop/tax.py"] = (
            'RATE = 2\napi_key = "sk-proj-' + "a1B2" * 12 + '"\n'
        )
        self.s.files["shop/tax.py"] = self.s.base["shop/tax.py"]
        with self.assertRaisesRegex(ValueError, "password or key"):
            performance.eval_cases.build(self.s)


if __name__ == "__main__":
    unittest.main()
