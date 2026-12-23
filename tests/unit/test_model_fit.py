"""The model advisor sorts by real memory limits and never downloads anything."""

import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.models import model_fit
from continuum_code.models.model_fit import CATALOG, Machine
from continuum_code.models.providers import Model

MAC = Machine("Apple M5 Pro", 24576, 18186, 16, 600 * 1024**3)


class Fit(unittest.TestCase):
    def run_fit(self, arg="", names=(), rows=(), answer=False, model=None):
        session = SimpleNamespace(
            model=model or Model("LM Studio", "other"), store=None, prompt_tokens=5
        )
        out = io.StringIO()
        with (
            redirect_stdout(out),
            patch.object(model_fit, "detect", return_value=MAC),
            patch.object(model_fit.evaluation, "latest", return_value=rows),
            patch("continuum_code.models.providers.models", return_value=list(names)),
            patch("continuum_code.core.app.remember_model") as remember,
            patch("subprocess.run", side_effect=AssertionError("no commands")),
        ):
            model_fit.command(session, arg, lambda _: answer)
        return out.getvalue(), session, remember

    @staticmethod
    def row(name, good, total=30):
        results = {f"t{i}": ["pass" if i < good else "check", 1] for i in range(total)}
        return {
            "provider": "LM Studio",
            "model": name,
            "results": model_fit.json.dumps(results),
        }

    def test_verdicts_use_the_metal_limit(self):
        self.assertEqual(model_fit.verdict(80, 100), "fits")
        self.assertEqual(model_fit.verdict(81, 100), "tight")
        self.assertEqual(model_fit.verdict(101, 100), "too large")

    def test_larger_macs_never_lose_options(self):
        before = set()
        for gb in (8, 16, 24, 32, 48, 64, 128):
            limit = model_fit.share(gb * 1024)
            fits = {
                r[0].name
                for r in model_fit.plan(Machine("", 0, limit, None, None), [], {})
                if r[2] != "too large"
            }
            self.assertLessEqual(before, fits)
            before = fits
        self.assertEqual(len(before), len(CATALOG))

    def test_names_from_both_servers_match_one_entry(self):
        entry = next(e for e in CATALOG if e.name == "Qwen3.5 9B")
        for name in ("qwen/qwen3.5-9b", "qwen3.5:9b", "Qwen3.5-9B-MLX-4bit"):
            self.assertEqual(model_fit.installed(entry, [name]), name)
        for name in ("qwen3.5-90b", "qwen3.5-4b", "qwen2.5-coder-7b-instruct"):
            self.assertIsNone(model_fit.installed(entry, [name]))

    def test_measured_model_wins_over_estimates(self):
        name = "qwen/qwen3.5-9b"
        text, session, remember = self.run_fit(
            names=[name], rows=[self.row(name, 27)], answer=True
        )
        self.assertIn("Best measured here · Qwen3.5 9B", text)
        self.assertIn("27/30 in /eval", text)
        self.assertIn("Worth trying next", text)
        self.assertEqual(session.model.name, name)
        remember.assert_called_once()

    def test_suggests_a_command_but_never_runs_it(self):
        text, session, remember = self.run_fit()
        self.assertIn("Download it yourself · lms get https://", text)
        self.assertEqual(session.model.name, "other")
        remember.assert_not_called()

    def test_preview_never_offers_to_change_the_model(self):
        text, _, remember = self.run_fit("16", answer=True)
        self.assertIn("16 GB memory", text)
        remember.assert_not_called()
        for bad in ("7", "513", "x", "-8", "16 GB"):
            with self.assertRaisesRegex(ValueError, "/fit"):
                self.run_fit(bad)

    def test_tiny_mac_and_stopped_server(self):
        text, _, _ = self.run_fit("8")
        self.assertIn("4B", text)
        with patch("continuum_code.models.providers.models", side_effect=ValueError):
            session = SimpleNamespace(model=Model("LM Studio", "x"), store=None)
            out = io.StringIO()
            with (
                redirect_stdout(out),
                patch.object(model_fit, "detect", return_value=MAC),
                patch.object(model_fit.evaluation, "latest", return_value=()),
            ):
                model_fit.command(session, "", lambda _: True)
        self.assertIn("is not running", out.getvalue())

    def test_unknown_chip_shows_no_speed(self):
        self.assertIsNone(
            model_fit.speed(CATALOG[0], Machine("Apple M9", 1, 1, None, None))
        )


if __name__ == "__main__":
    unittest.main()
