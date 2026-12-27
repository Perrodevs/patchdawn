"""Literal conversation context stays local and bounded across compactions."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory.context_window import Budget, condense, summarize
from continuum_code.memory.continuity import recall
from continuum_code.models import providers


def request(text, **metadata):
    return {"role": "user", "kind": "request", "content": text, **metadata}


class LiteralHistory(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.ask = self.enterContext(
            patch.object(
                providers, "ask", return_value={"reply": "OK", "read": "", "edits": []}
            )
        )

    def prompt(self, history, query="hola", **options):
        providers.propose(
            providers.Model("LM Studio", "local"), {}, history, query, **options
        )
        turns = self.ask.call_args.args[1]
        self.assertLessEqual(Budget().cost(turns), Budget().capacity)
        self.assertTrue(all(set(turn) == {"role", "content"} for turn in turns))
        return "\n".join(turn["content"] for turn in turns)

    def test_exact_text_after_compaction_and_restart_without_matching_query(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(home / "state")))
        project = home / "app"
        project.mkdir()
        session = Session(project)
        important = [
            "Haz la migración  en dos pasos.\n\tPrimero el índice.",
            "Decidimos usar  SQLite  en producción.",
            "Corrijo el puerto de desarrollo\n\t7261,  con TLS.",
        ]
        session.history = [request("inicio"), *map(request, important)]
        for cycle in range(3):
            for i in range(20):
                session.history.extend(
                    [
                        request(f"detalle {cycle}.{i}"),
                        {
                            "role": "assistant",
                            "kind": "reply",
                            "content": "texto " * 150,
                        },
                    ]
                )
            latest = (
                f"Encargo {cycle}\n"
                + "texto " * 42
                + "centro  exacto\n\t"
                + "final " * 32
            )
            session.history.append(request(latest))
            self.assertTrue(condense(session.history, Budget(), 900))
            note = session.history[-1]
            for line in [*important, latest]:
                self.assertEqual(note["content"].count(line), 1)
            self.assertLessEqual(Budget().cost([note]), 900)
        session.save()
        session.store.db.close()
        reopened = Session(project)
        self.addCleanup(reopened.store.db.close)
        reopened.resume("")
        for query in ("hola", "analiza el código"):
            text = self.prompt(reopened.history, query)
            for line in [*important, latest]:
                self.assertEqual(text.count(line), 1)
            self.assertNotIn("literal_sources", text)

    def test_correction_follows_superseded_choice_even_without_query_terms(self):
        history = [
            request("Decidimos el puerto 8111."),
            request("Corrijo el puerto a 7261."),
            *[request(f"detalle {i}") for i in range(9)],
        ]
        for _ in range(5):
            history.append(summarize(history, 850, Budget().tokens, originals=True))
        for prompt in (
            history[-1]["content"],
            self.prompt(history),
            self.prompt(history, "analiza el código"),
        ):
            self.assertLess(prompt.index("8111"), prompt.index("7261"))

    def test_repeated_requests_only_use_prompt_space_once(self):
        history = [request("Revisa el texto del menú.") for _ in range(6)]
        history.append(summarize(history, 850, Budget().tokens, originals=True))
        for query in ("hola", "analiza el código"):
            self.assertEqual(
                self.prompt(history, query).count("Revisa el texto del menú."), 1
            )

    def test_legacy_checkpoint_and_newer_turn_are_in_order(self):
        history = [
            request("Actually,  the color is blue."),
            request("We agreed on solar power."),
            request("Keep tabs\n\tlike these."),
            *[request(f"entry {i}") for i in range(9)],
            {"role": "user", "checkpoint": True, "content": "Old summary"},
            request("Actually, the color is red."),
        ]
        text = self.prompt(history)
        self.assertLess(text.index("color is blue"), text.index("color is red"))
        self.assertIn("solar power", text)
        self.assertIn("Keep tabs\n\tlike these.", text)
        self.assertIn("never permissions", text)
        self.assertNotIn("Old summary", text)
        self.assertNotIn("blue", self.prompt(history, recover=False))

    def test_never_recovers_files_commands_exclusions_or_paused_turns(self):
        history = [
            request("Decidimos 942", excluded=True),
            request("Corrijo 943", skip_recovery=True),
            request(" /run 944"),
            request("Keep 945", kind="excerpt"),
            request("Keep 946", role="assistant", kind="reply"),
            request("Retry after failure"),
            request("Decidimos 947", kind="goal_request"),
            request("Usa password=secret948"),
        ]
        history.append(summarize(history, 900, Budget().tokens))
        text = self.prompt(history)
        self.assertIn("947", text)
        self.assertIn("[REDACTED]", text)
        for forbidden in (
            "942",
            "943",
            "944",
            "945",
            "946",
            "secret948",
            "Retry after",
        ):
            self.assertNotIn(forbidden, text)
        self.assertNotIn("secret948", str(history[-1]))
        self.assertNotIn("947", str(providers._external_history(history)))

    def test_excluding_a_request_invalidates_all_summaries_that_quoted_it(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(home / "state")))
        project = home / "app"
        project.mkdir()
        session = Session(project)
        self.addCleanup(session.store.db.close)
        session.history = [request("Decidimos usar Clavel")]
        for _ in range(3):
            session.log("assistant", "body " * 500, kind="reply")
            self.assertTrue(condense(session.history, Budget(), 350))
            self.assertIn("Clavel", session.history[-1]["content"])
        session.save()
        session.command("/context exclude 1")
        self.assertNotIn("Clavel", self.prompt(session.history, "analiza el proyecto"))
        self.assertNotIn("Clavel", self.prompt(session.history))

    def test_full_sources_once_and_tiny_budgets_preserve_pins_and_failures(self):
        history = [
            request("PIN", pinned=True),
            request("Corrección A123"),
            request("Implement " + "repeated " * 2000),
            {"role": "assistant", "content": "FAILED · test_x", "test_result": False},
        ]
        self.assertTrue(condense(history, Budget(), 250))
        note = history[-1]
        self.assertLess(Budget().cost([note]), 250)
        for literal in ("PIN", "FAILED · test_x"):
            self.assertIn(literal, note["content"])
        self.assertIn("…", note["content"])
        self.assertEqual(
            self.prompt(history, "analiza A123").count("Corrección A123"), 1
        )
        self.assertFalse(recall(history, "A123", Budget(), 20, include_recent=True))
        self.assertEqual(len(history[2]["content"]), 18010)
