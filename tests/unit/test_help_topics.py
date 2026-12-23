"""Offline guides must be readable in a narrow, colorless terminal."""

import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from continuum_code.terminal import console_view, help_topics


class OfflineHelp(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(console_view, "_active", None))

    def render(self, topic):
        output = io.StringIO()
        with redirect_stdout(output):
            help_topics.show(topic)
        return output.getvalue()

    def test_index_and_all_guides(self):
        expected = {
            "start": "/setup",
            "goals": "/goal next 1",
            "workspaces": "/workspace apply-verified 1",
            "recovery": "/rollback 7",
            "privacy": "/memory off",
            "extensions": "/mcp disconnect",
            "accessibility": "NO_COLOR=1 patchdawn",
        }
        index = self.render("topics")
        self.assertEqual(self.render(""), index)
        for topic, command in expected.items():
            self.assertIn("/help " + topic, index.splitlines())
            self.assertIn(command, self.render(topic).splitlines())
        self.assertEqual(self.render("  GoALs "), self.render("goals"))

    def test_plain_text_fits_with_two_columns_to_spare(self):
        for topic in ("topics", "bad", *help_topics.TOPICS):
            for flag in ("NO_COLOR", "CONTINUUM_SIMPLE"):
                with (
                    self.subTest(topic=topic, flag=flag),
                    patch.dict(os.environ, {flag: "1"}),
                ):
                    text = self.render(topic)
                    self.assertTrue(text.isascii())
                    for line in text.split("\n"):
                        self.assertTrue(not line or line.isprintable())
                        self.assertLessEqual(len(line), 38)

    def test_unknown_topic_never_echoes_control_sequences_or_paths(self):
        output = self.render("\x1b[2J /private/data")
        self.assertNotIn("\x1b", output)
        self.assertNotIn("private", output)
        self.assertIn("Unknown help topic", output)
        self.assertIn("/help start", output)

    def test_guides_do_not_read_files_or_run_example_commands(self):
        with (
            patch("socket.socket.connect", side_effect=AssertionError("network")),
            patch("subprocess.Popen", side_effect=AssertionError("process")),
            patch("sqlite3.connect", side_effect=AssertionError("storage")),
            patch("builtins.open", side_effect=AssertionError("file")),
            patch("builtins.input", side_effect=AssertionError("input")),
        ):
            for topic in help_topics.TOPICS:
                self.assertTrue(self.render(topic))

    def test_command_list_fits_the_terminal(self):
        from continuum_code.core.app import COMMANDS, command_lines

        for width in (40, 60, 80, 120):
            lines = list(command_lines(COMMANDS.items(), width))
            self.assertLessEqual(max(map(len, lines)), width)
            joined = " ".join(" ".join(lines).split()).replace("| ", "|")
            for name, text in COMMANDS.items():
                self.assertIn(name, joined)
                self.assertIn(" ".join(text.split()), joined)
        # Redirected output keeps one line per command.
        self.assertEqual(len(list(command_lines(COMMANDS.items(), 0))), len(COMMANDS))

    def test_existing_pager_can_cancel(self):
        with patch.object(
            console_view, "details", side_effect=KeyboardInterrupt
        ) as pager:
            with self.assertRaises(KeyboardInterrupt):
                help_topics.show("workspaces")
            pager.assert_called_once()
            self.assertEqual(
                pager.call_args.args[0], help_topics.TOPICS["workspaces"].splitlines()
            )
