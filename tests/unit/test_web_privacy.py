"""Exercise the browser boundary without starting Chrome or a model."""

import json
import os
import unittest
from unittest.mock import patch

from continuum_code.execution.web_check import (
    bounded_repair,
    inspect_web,
    repair_context,
)

PAGE = "index.html"
JS = "main.js"
FILES = {PAGE: "<p>Page</p>", JS: "start();\nrender();"}


class WebPrivacy(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch("continuum_code.execution.web_check.web_ready", return_value=True)
        )
        self.enterContext(
            patch("continuum_code.models.providers.vision_available", return_value=True)
        )
        self.review = self.enterContext(
            patch("continuum_code.models.providers.vision_review")
        )
        start = self.enterContext(
            patch("continuum_code.execution.web_check.subprocess.Popen")
        )
        self.proc = start.return_value.__enter__.return_value
        self.proc.returncode = 0

    def inspect(self, **fields):
        payload = {"ok": True, "report": "keyboard", **fields}
        self.proc.communicate.return_value = json.dumps(payload).encode(), b""
        return inspect_web(FILES, PAGE, None)

    def test_errors_are_masked_before_each_limit(self):
        marker = "fake-provider-credential"
        with patch.dict(os.environ, CONTINUUM_API_KEY=marker):
            result = self.inspect(
                ok=False,
                report="click 2/2\n\x1bpassword='private-value'",
                errors=["x" * 150 + marker, "\tbroken handler"]
                + ["error"] * 8
                + ["extra"],
                location=[JS, 2],
                probe="grid",
            )
        self.assertIs(result.ok, False)
        self.assertEqual(result.location, (JS, 2))
        self.assertEqual(result.probe, "grid")
        self.assertIn("click 2/2 [REDACTED]", result.report)
        self.assertIn("broken handler", result.report)
        self.assertTrue(result.report.isprintable())
        for part in ("private-value", "fake-", "extra"):
            self.assertNotIn(part, result.report)

    def test_stderr_is_redacted_before_taking_the_tail(self):
        self.proc.returncode = 1
        error = b"Chrome \x1bpassword='" + b"hidden" * 100 + b"' stopped"
        self.proc.communicate.return_value = b"", error
        with self.assertRaises(ValueError) as caught:
            inspect_web(FILES, PAGE, None)
        self.assertIn("Chrome [REDACTED] stopped", str(caught.exception))
        self.assertNotIn("hidden", str(caught.exception))

    def test_only_measured_geometry_reaches_vision(self):
        self.review.return_value = {
            "reply": "Title\x1b\ntoken='private-value' " + "x" * 500,
            "issue": "heading_top",
            "problem": True,
        }
        heading = ["H1", 10, 35, True]
        result = self.inspect(
            image="jpeg",
            report="r" * 1500,
            geometry=[
                heading,
                ["password='private-value'", 10, 30, True],
                ["H1", "not a number", 50, True],
                ["BUTTON", 40, 60, "yes"],
                None,
            ],
            location=[JS, True],
            probe="bad probe",
        )
        self.review.assert_called_once_with(None, "jpeg", [heading])
        self.assertIs(result.ok, True)
        self.assertIsNone(result.probe)
        self.assertIsNone(result.location)
        self.assertIn("Local vision · Title [REDACTED]", result.report)
        self.assertIn("Title inside viewport", result.report)
        self.assertNotIn("private-value", result.report)
        self.assertTrue(result.report.isprintable())
        self.assertNotIn("r" * 1401, result.report)
        self.assertNotIn("x" * 321, result.report)

    def test_repair_masks_before_slicing_source(self):
        source = (
            "function update() { \x1bpassword='" + "hidden" * 100 + "'; }\nrender();"
        )
        for report, location in (
            ("broken", None),
            ("broken", (JS, 1)),
            ("blocked passage", None),
        ):
            with self.subTest(report=report, location=location):
                text = repair_context({JS: source}, {JS}, report, location)
                self.assertIn("[REDACTED]", text)
                self.assertNotIn("hidden", text)
                self.assertNotIn("\x1b", text)
                self.assertLessEqual(len(text), 1300)

    def test_exact_repairs_reject_unsafe_lines_in_both_directions(self):
        before = "const pipeBottomY = pipe.y;"
        after = "const pipeBottomY = pipe.y + pipeGap;"
        with patch("continuum_code.models.providers.ask") as ask:
            for value in ("password='hidden'", "pipe.\x1by", "x" * 300):
                unsafe = f"const pipeBottomY = {value};"
                with self.subTest(value=value):
                    ask.reset_mock()
                    with self.assertRaises(ValueError):
                        bounded_repair(None, {JS: unsafe}, {JS}, "blocked passage")
                    ask.assert_not_called()
                    ask.return_value = {"line0": unsafe}
                    with self.assertRaises(ValueError):
                        bounded_repair(None, {JS: before}, {JS}, "blocked passage")
                    ask.assert_called_once()
            ask.return_value = {"line0": after}
            result = bounded_repair(None, {JS: before}, {JS}, "blocked passage")
            self.assertEqual(
                result["edits"], [{"file": JS, "before": before, "after": after}]
            )
