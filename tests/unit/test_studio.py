"""Desktop entry and local model selection without requiring a window server."""

import io
import sys
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

from continuum_code.core import studio
from continuum_code.terminal import language


class Desktop(unittest.TestCase):
    def test_missing_tk_explains_both_languages_without_traceback(self):
        with (
            patch.dict(sys.modules, {"tkinter": None}),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(studio.main([]), 1)
        message = err.getvalue()
        for part in ("necesita Tk", "requires Tk", "python.org", "python3 -m tkinter"):
            self.assertIn(part, message)
        self.assertNotIn("Traceback", message)
        self.assertNotIn("ModuleNotFoundError", message)

    def test_no_window_server(self):
        tk = Mock()
        tk.TclError = RuntimeError
        tk.Tk.side_effect = RuntimeError("private detail")
        with (
            patch.dict(sys.modules, {"tkinter": tk}),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(studio.main([]), 1)
        self.assertIn("sesión gráfica", err.getvalue())
        self.assertIn("graphical session", err.getvalue())
        self.assertNotIn("private detail", err.getvalue())

    def test_provider_switch_clears_previous_model_on_failure(self):
        ui = studio.Studio.__new__(studio.Studio)
        ui.provider = Mock()
        ui.provider.get.return_value = "LM Studio"
        ui.model = Mock()
        ui.models = Mock()
        ui.status = Mock()
        ui.alert = Mock()
        ui.chat = Mock()
        ui.busy = False
        with (
            patch.object(
                studio.providers, "models", side_effect=OSError("private detail")
            ),
            patch.object(language, "current", return_value="es"),
        ):
            ui.switch_provider()
        ui.model.set.assert_called_with("")
        ui.models.configure.assert_called_with(values=())
        message = ui.alert.showerror.call_args.args[1]
        self.assertIn("LM Studio", message)
        self.assertIn("Actualizar", message)
        self.assertNotIn("private detail", message)

    def test_discovery_and_worker_use_same_local_provider(self):
        for provider in ("LM Studio", "Ollama"):
            with (
                self.subTest(provider=provider),
                patch.object(
                    studio.providers, "models", return_value=["selected"]
                ) as models,
                patch.object(studio.threading, "Thread") as worker,
            ):
                ui = studio.Studio.__new__(studio.Studio)
                ui.provider = Mock()
                ui.provider.get.return_value = provider
                ui.model = Mock()
                ui.model.get.side_effect = ["", "selected", "selected"]
                ui.servers = Mock()
                ui.models = Mock()
                ui.prompt = Mock()
                ui.prompt.get.return_value = "Hello"
                ui.status = Mock()
                ui.session = Mock()
                ui.session.pending.return_value = {}
                ui.out = Mock()
                ui.send()
                models.assert_called_once_with(provider)
                ui.model.set.assert_called_with("selected")
                self.assertEqual(
                    worker.call_args.kwargs["args"][1],
                    studio.providers.Model(provider, "selected"),
                )
                worker.return_value.start.assert_called_once()
