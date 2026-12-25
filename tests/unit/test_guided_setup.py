"""A simulated greeting must finish before PatchDawn offers to remember a model."""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from continuum_code.core import onboarding
from continuum_code.models import model_fit
from continuum_code.models.providers import Model


class Guided(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                clear=True,
                HOME=root,
                CONTINUUM_HOME=root + "/data",
                LC_ALL="C",
            )
        )
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.names = self.enterContext(patch.object(onboarding, "models"))
        self.names.side_effect = lambda provider: {
            "LM Studio": ["qwen3.5-9b", "unusable:cloud", "embed"],
            "Ollama": ["qwen3-coder-next"],
        }[provider]
        self.request = self.enterContext(patch.object(onboarding, "request"))
        self.save = self.enterContext(patch.object(onboarding, "remember_model"))
        self.hardware = self.enterContext(
            patch.object(model_fit.telemetry, "hardware", return_value=(16384, 8, None))
        )
        self.request.return_value = {
            "choices": [{"finish_reason": "stop", "message": {"content": "My answer."}}]
        }

    def test_no_catalog_until_yes(self):
        onboarding.guided_setup(lambda _: "")
        self.names.assert_not_called()
        self.request.assert_not_called()
        self.save.assert_not_called()

    def test_no_probe_on_noninteractive_install(self):
        with patch.object(sys.stdin, "isatty", return_value=False):
            onboarding.offer_setup()
        self.names.assert_not_called()

    def test_healthy_lm_studio_model_is_suggested_and_saved(self):
        model = onboarding.guided_setup(Mock(side_effect=["yes", "1", "sí", "y"]))
        self.assertEqual(model, Model("LM Studio", "qwen3.5-9b"))
        self.save.assert_called_once_with(model)
        self.assertEqual(self.names.call_count, 2)
        provider, endpoint, body = self.request.call_args.args
        self.assertEqual((provider, endpoint), ("LM Studio", "/v1/chat/completions"))
        self.assertEqual(
            set(body), {"model", "messages", "max_tokens", "reasoning_effort"}
        )
        # Otherwise a model that reasons spends its whole reply before a word.
        self.assertEqual(body["reasoning_effort"], "none")
        self.assertEqual(len(body["messages"]), 1)
        self.assertIn("My answer.", self.output.getvalue())
        self.assertIn("qwen3.5-9b · suggested", self.output.getvalue())
        self.assertNotIn("unusable", self.output.getvalue())

    def test_ollama_reply_does_not_force_save(self):
        self.request.return_value = {
            "done": True,
            "message": {"content": "I can\nhelp."},
        }
        onboarding.guided_setup(Mock(side_effect=["y", "2", "y", ""]))
        self.assertEqual(self.request.call_args.args[:2], ("Ollama", "/api/chat"))
        self.assertIs(self.request.call_args.args[2]["think"], False)
        self.assertIn("I can help.", self.output.getvalue())
        self.save.assert_not_called()

    def test_no_model_or_refused_probe_leaves_settings(self):
        onboarding.guided_setup(Mock(side_effect=["y", "1", "n"]))
        onboarding.guided_setup(Mock(side_effect=["y", ""]))
        self.names.side_effect = [ValueError(), []]
        onboarding.guided_setup(Mock(side_effect=["y"]))
        self.request.assert_not_called()
        self.save.assert_not_called()

    def test_partial_or_invalid_replies_cannot_succeed(self):
        reply = {"content": "half"}
        for choice, response in [
            ("1", {"choices": [{"finish_reason": "length", "message": reply}]}),
            (
                "1",
                {"choices": [{"finish_reason": "stop", "message": {"content": " "}}]},
            ),
            (
                "1",
                {
                    "choices": [
                        {"finish_reason": "stop", "message": reply | {"role": "user"}}
                    ]
                },
            ),
            ("1", {"error": "stream"}),
            ("2", {"done": False, "message": reply}),
            ("2", {"done": True, "done_reason": "length", "message": reply}),
            ("2", {"done": True, "message": reply | {"tool_calls": [{}]}}),
        ]:
            self.request.return_value = response
            with self.subTest(response=response):
                self.assertIsNone(
                    onboarding.guided_setup(Mock(side_effect=["y", choice, "y"]))
                )
                self.save.assert_not_called()
        self.assertNotIn("half", self.output.getvalue())

    def test_unavailable_server_does_not_save(self):
        self.request.side_effect = ValueError("unavailable")
        onboarding.guided_setup(Mock(side_effect=["y", "1", "y"]))
        self.save.assert_not_called()

    def test_memory_estimate_is_conservative(self):
        options = [
            Model("Ollama", "qwen3-coder-next"),
            Model("LM Studio", "qwen3.5-9b"),
        ]
        self.assertEqual(model_fit.local_choice(options), options[1])
        for memory in (1024, None):
            self.hardware.return_value = (memory, 8, None)
            self.assertIsNone(model_fit.local_choice(options))
