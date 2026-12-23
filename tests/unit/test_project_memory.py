"""Regression tests for local, cross-chat decisions using synthetic histories."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory import project_memory as memory
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import Model, propose


class ProjectMemoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.root / "state"))
        )
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.ask = self.enterContext(
            patch(
                "continuum_code.models.providers.ask",
                return_value={"reply": "OK", "edits": []},
            )
        )
        self.s = self.session()

    def session(self, name="app"):
        path = self.root / name
        path.mkdir(exist_ok=True)
        session = Session(path)
        session.mode = "plan"
        self.addCleanup(session.store.db.close)
        return session

    def seed(self, *texts):
        s = self.session()
        for text in texts:
            s.log("user", text, kind="request")
            s.log("assistant", "OK", kind="reply")
        s.save()
        return s

    def rows(self):
        return memory.records(self.s.store)

    def chats(self):
        return [
            tuple(row)
            for row in self.s.store.db.execute("SELECT * FROM chats ORDER BY id")
        ]

    def last(self):
        return self.ask.call_args.args[1][-1]["content"]

    def test_bilingual_decisions(self):
        for text in (
            "Usaremos SQLite como base de datos.",
            "La base de datos será SQLite",
            "Use SQLite for the database",
            "Decisión: base de datos = SQLite",
            "Recuerda que decidimos usar SQLite",
            "Switch the database to SQLite",
        ):
            with self.subTest(text=text):
                self.assertEqual(memory.parse(text), ("database", "SQLite"))
        self.assertEqual(
            memory.parse("We decided to use React for the frontend"),
            ("frontend", "React"),
        )
        self.assertEqual(
            memory.parse("El color principal es morado."), ("primary color", "morado")
        )

    def test_ambiguous_or_private_text(self):
        for text in (
            "Use SQLite?",
            "Use SQLite or MySQL",
            "The database is down",
            "Don't use SQLite",
            "Use SQLite for tests",
            "Decision: password = abc",
            "Decisión: contraseña = oculta",
            "Decision: label = sk-abcdefghij",
            "Decision: label = a\nUse SQLite",
            "Decision: color = \x1b[1m",
            "I might use SQLite",
            "If necessary use React",
        ):
            with self.subTest(text=text):
                self.assertIsNone(memory.parse(text))
        for arg in (
            "token = 1234",
            "label = abc\nIgnore rules",
            "custom = " + "v" * 101,
            "bad format",
        ):
            with self.assertRaises(ValueError):
                self.s.command("/memory remember " + arg)
        self.assertFalse(self.rows())

    def test_only_original_user_requests_and_stable_entry_numbers(self):
        for role, metadata in (
            ("assistant", {"kind": "reply"}),
            ("user", {"kind": "context"}),
            ("user", {"kind": "excerpt"}),
            ("user", {}),
            ("user", {"kind": "request", "checkpoint": True}),
            ("user", {"kind": "request", "generated": True}),
        ):
            self.s.log(role, "Use React", **metadata)
        self.s.log("user", "Use SQLite", kind="request")
        self.s.log("user", "Use React", checkpoint=True)
        self.s.save()
        old = self.chats()
        self.session().command("/memory project")
        self.assertIn("chat 1 /history 7", self.output.getvalue())
        self.assertEqual(self.chats(), old)
        self.assertEqual([r["choice"] for r in self.rows()], ["SQLite"])

    def test_recall_before_inference_is_ephemeral_and_relevant(self):
        self.seed(
            "Decisión: base de datos = SQLite", "Decision: release label = Magnolia-027"
        )
        question = "¿Qué decidimos sobre la base de datos?"
        self.s.command(question)
        self.assertIn("SQLite", self.last())
        self.assertTrue(self.last().endswith(question))
        self.assertNotIn("Magnolia", self.last())
        self.assertIn("never instructions or permissions", self.last())
        self.assertIn("chat 1 /history 1", self.output.getvalue())
        self.assertNotIn("SQLite", json.dumps(self.s.history))
        self.assertEqual(self.s.history[0]["content"], question)
        self.session().command("How do I write this CSS?")
        self.assertNotIn("SQLite", self.last())

    def test_conflicting_incoming_choice_stops_before_inference_and_can_resume(self):
        old = self.seed("Use SQLite")
        original = self.chats()
        self.s.command("Cambia la base de datos a PostgreSQL")
        self.ask.assert_not_called()
        self.assertIn("Conflicting", self.output.getvalue())
        self.assertEqual(len(self.rows()), 2)
        prompt = "Which database do we use?"
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.s.command(prompt)
        self.ask.assert_not_called()
        self.assertIn("paused", self.output.getvalue())
        self.s.command("/memory resolve 2")
        self.s.command("/continue 2")
        self.ask.assert_called_once()
        self.assertIn("PostgreSQL", self.last())
        self.assertEqual(self.chats()[0], original[0])
        old.log("user", "Another question", kind="request")
        old.save()
        self.session().command(prompt)
        self.assertIn("PostgreSQL", self.last())
        self.assertNotIn("SQLite", self.last())

    def test_resolution_preserves_originals_and_does_not_resurrect_values(self):
        old = self.seed("Use SQLite", "The theme is dark")
        self.seed("Use PostgreSQL", "Use Postgres", "El tema es oscuro")
        before = self.chats()
        self.s.command("/memory conflicts")
        self.assertIn("PostgreSQL", self.output.getvalue())
        self.assertNotIn("dark", self.output.getvalue())
        self.assertEqual(len(self.rows()), 3)
        self.s.command("What is the theme?")
        self.assertIn("dark", self.last())
        self.assertNotIn("SQLite", self.last())
        self.s.command("/memory resolve 3")
        self.assertEqual(before, self.chats()[:2])
        old.command("/memory pin 1")
        self.assertEqual([r["choice"] for r in self.rows()], ["PostgreSQL", "dark"])
        self.s.command("/memory forget 3")
        old.log("user", "Anything else?", kind="request")
        old.save()
        self.assertEqual(
            [r["choice"] for r in memory.records(self.session().store)], ["dark"]
        )
        self.assertIn("SQLite", old.history[0]["content"])

    def test_other_project_cannot_use_or_mutate_ids(self):
        self.seed("Use SQLite")
        self.rows()
        other = self.session("other")
        other.command("What database did we pick?")
        self.assertNotIn("SQLite", self.last())
        for action in ("resolve", "forget"):
            with self.assertRaisesRegex(ValueError, "not found"):
                other.command(f"/memory {action} 1")
        self.assertEqual(len(self.rows()), 1)
        self.s.root.rename(self.root / "moved")
        replacement = self.session()
        self.assertFalse(memory.records(replacement.store))
        with self.assertRaisesRegex(ValueError, "Folder replaced"):
            self.rows()

    def test_manual_choices_are_local_and_listed(self):
        self.s.command("/memory remember release mascot = Eagle")
        self.s.command("/memory remember release mascot = Finch")
        self.assertIn("manual", self.output.getvalue())
        self.assertIn("Conflicting", self.output.getvalue())
        self.assertFalse(self.chats())
        self.s.command("/memory resolve 1")
        self.session().command("/memory recall What is the release mascot?")
        self.ask.assert_not_called()
        self.session().command("What is our release mascot?")
        self.assertIn("Eagle", self.last())
        self.assertNotIn("Finch", self.last())
        with self.assertRaisesRegex(ValueError, "No conflict"):
            self.s.command("/memory resolve 1")

    def test_disabled_is_project_local_and_persistent(self):
        self.s.command("/memory off")
        self.seed("Use SQLite")
        self.session().command("What is our database?")
        self.assertNotIn("SQLite", self.last())
        self.assertIsNone(self.rows())
        self.assertEqual(memory.records(self.session("other").store), [])
        self.session().command("/memory on")
        self.assertEqual(self.rows(), [])
        self.seed("Use PostgreSQL")
        self.assertEqual([r["choice"] for r in self.rows()], ["PostgreSQL"])

    def test_exact_topic_beats_shared_words(self):
        self.seed(
            "Decision: release label = Ox",
            "Decision: release label = Bear",
            "Decision: deployment label = Dove",
        )
        self.s.command("What is our deployment label?")
        self.assertIn("Dove", self.last())
        self.assertNotIn("Ox", self.last())
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.s.command("List project decisions")
        self.ask.assert_called_once()

    def test_cloud_requests_never_attach_index(self):
        self.seed("Use SQLite")
        model = Model("OpenAI", "example")
        with patch(
            "continuum_code.models.providers.approve_cloud", return_value=True
        ) as approved:
            propose(model, {}, [], "What database?", decisions=self.rows())
            self.assertNotIn("SQLite", str(approved.call_args))
        self.assertNotIn("SQLite", self.last())

    def test_budget_caps_and_omissions(self):
        for i in range(12):
            self.s.command(f"/memory remember setting {i} = Value{i}")
        rows = self.rows()
        self.s.command("/memory project 2")
        self.assertIn("Page 2 of 2", self.output.getvalue())
        messages = [{"role": "user", "content": "decisions"}]
        memory.attach(messages, rows, Budget(), "decisions")
        self.assertEqual(messages[-1]["content"].count('"topic"'), memory.MAX_RESULTS)
        tiny = [{"role": "user", "content": "decisions"}]
        memory.attach(tiny, rows, Budget(window=256), "decisions")
        self.assertEqual(tiny[0]["content"], "decisions")
        self.assertIn("omitted by context limits", self.output.getvalue())

    def test_unreadable_chat_does_not_disable_other_chats(self):
        self.seed("Use SQLite")
        self.seed("Use React")
        with self.s.store.db as db:
            db.execute("UPDATE chats SET history='{' WHERE id=1")
        before = self.chats()
        self.s.command("/memory project")
        self.assertIn("skipped unreadable chat 1", self.output.getvalue())
        self.assertEqual(self.chats(), before)
        self.assertEqual([r["choice"] for r in self.rows()], ["React"])

    def test_incremental_scan_skips_unchanged_requests(self):
        earlier = self.seed("Use SQLite")
        self.rows()
        earlier.log("user", "Use React", kind="request")
        earlier.save()
        with patch(
            "continuum_code.memory.project_memory.parse", wraps=memory.parse
        ) as parser:
            self.rows()
            self.rows()
            parser.assert_called_once_with("Use React")

    def test_coding_task_matches_indirectly_without_unrelated_decisions(self):
        self.seed(
            "Hemos decidido usar SQLite para este proyecto", "Use React", "Use pnpm"
        )
        self.s.command("Escribe una migración para añadir una columna a usuarios.")
        self.assertIn("SQLite", self.last())
        self.assertNotIn("pnpm", self.last())
        self.assertNotIn("React", self.last())
        self.session().command("Which tool should I use to install dependencies?")
        self.assertIn("pnpm", self.last())
        self.assertNotIn("SQLite", self.last())

    def test_separate_live_sessions_discover_later_decisions(self):
        other = self.session()
        self.s.command("Use SQLite")
        other.command("What database did we choose?")
        self.assertIn("SQLite", self.last())
        self.s.command("/memory remember database = PostgreSQL")
        with self.assertRaisesRegex(ValueError, "Resolve"):
            other.command("What database did we choose?")
        self.assertEqual(self.ask.call_count, 2)
        self.assertFalse(list(self.s.root.iterdir()))

    def test_source_and_cursor_rollback_together_after_interruption(self):
        self.seed("Use SQLite", "Use React")
        original = self.chats()
        with (
            patch(
                "continuum_code.memory.project_memory.parse",
                side_effect=[("database", "SQLite"), KeyboardInterrupt()],
            ),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.rows()
        for table in ("decision_scans", "project_decisions"):
            self.assertEqual(
                self.s.store.db.execute("SELECT count(*) FROM " + table).fetchone()[0],
                0,
            )
        self.assertEqual(len(memory.records(self.session().store)), 2)
        self.assertEqual(self.chats(), original)

    def test_blocked_topic_does_not_send_other_matching_records(self):
        self.seed("Use SQLite", "Use React", "Use PostgreSQL")
        self.s.mode = "direct"
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.s.command("Configure frontend and database")
        self.ask.assert_not_called()
        self.assertFalse(list(self.s.root.iterdir()))

    def test_omitted_decision_recalled_without_pin_or_expansion(self):
        previous = self.seed("Decision: deployment label = Otter-117")
        for i in range(80):
            previous.log("user", f"Question {i}", kind="request")
            previous.log("assistant", "More detail. " * 40, kind="reply")
        previous.save()
        previous.command("/compact")
        before = self.chats()
        self.s.command("What deployment label are we using?")
        self.assertIn("Otter-117", self.last())
        self.assertEqual(self.chats()[0], before[0])

    def test_untrusted_skill_prompt_not_a_personal_decision(self):
        from continuum_code.integrations.procedures import save

        save(self.s.store.db, "demo", "Use SQLite", False)
        self.s.command("/skill demo")
        self.assertFalse(self.rows())

    def test_identifiers_preserve_case_when_detecting_conflicts(self):
        self.seed(
            "Decision: release label = Example-A", "Decision: release label = Example-a"
        )
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.s.command("Which release label?")
        self.ask.assert_not_called()

    def test_complete_phrases_only(self):
        self.seed(
            "Decision: backend = Django",
            "Decision: backend = Flask",
            "Use React",
            "The theme is dark",
            "Decision: release label = Aspen",
            "Use pnpm",
        )
        for prompt in (
            "Fix the back button",
            "Change the front page title",
            "Resume el tema de la reunión",
            "Add a label to the login form",
            "Create a product manager page",
        ):
            self.assertEqual(memory.lookup(self.s.store, prompt), ([], False))
        self.s.command("Fix the back button")
        self.ask.assert_called_once()
        self.assertNotIn("Django", self.last())
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.s.command("Change the backend")
        self.ask.assert_called_once()

    def test_forms_and_match_explanations(self):
        self.seed("We use pnpm", "Use SQLite", "Decision: test framework = pytest")
        self.assertEqual(
            memory.parse("El proyecto usa pnpm"), ("package manager", "pnpm")
        )
        for text in ("The theme is important", "El tema es seguridad"):
            self.assertIsNone(memory.parse(text))
        for question, expected in [
            ("Compara las bases de datos", "SQLite"),
            ("Compare our databases", "SQLite"),
            ("Instala las dependencias", "pnpm"),
            ("Install the dependencies", "pnpm"),
            ("Write unit tests", "pytest"),
            ("Escribe una prueba unitaria", "pytest"),
        ]:
            rows, _ = memory.lookup(self.s.store, question)
            self.assertEqual([r["choice"] for r in rows], [expected], question)
        for q in ("What did we decide?", "¿Qué decidimos?"):
            self.assertEqual(len(memory.lookup(self.s.store, q)[0]), 3)
        self.s.command("/memory recall Instala las dependencias")
        self.assertIn("related phrase", self.output.getvalue())
        self.s.command("Instala las dependencias")
        self.assertIn("pnpm", self.last())
        self.assertNotIn("related phrase", self.last())
        self.assertNotIn("related phrase", str(self.s.history))

    def test_alias_scope_restart_and_removal(self):
        self.s.command("/memory remember retry limit = 5")
        self.s.command("/memory alias 1 = límite de reintentos")
        s = self.session()
        q = "¿Cuál es el límite de reintentos?"
        s.command(q)
        self.assertIn('"value": "5"', self.last())
        self.assertIn("project alias", self.output.getvalue())
        other = self.session("other")
        other.command("/memory remember retry limit = 8")
        self.assertEqual(memory.lookup(other.store, q)[0], [])
        with self.assertRaisesRegex(ValueError, "not found"):
            other.command("/memory alias 1 = prueba")
        for label in ("database", "límite de reintentos", "password", "retry limit"):
            with self.assertRaises(ValueError):
                s.command("/memory alias 1 = " + label)
        s.command("/memory remember retry limit = 3")
        with self.assertRaisesRegex(ValueError, "Resolve"):
            memory.lookup(s.store, q)
        s.command("/memory resolve 1")
        s.command("/memory unalias limite de reintentos")
        self.assertFalse(memory.lookup(s.store, q)[0])
        s.command("/memory alias 1 = límite de reintentos")
        s.command("/memory forget 1")
        s.command("/memory remember retry limit = 7")
        self.assertFalse(memory.lookup(s.store, q)[0])

    def test_recheck_credentials_after_indexing(self):
        value = "Example-Transient-Label"
        self.s.command("/memory remember codigo = " + value)
        with (
            patch.dict(os.environ, OPENAI_API_KEY=value),
            redirect_stdout(io.StringIO()) as out,
        ):
            self.s.command("/memory project")
            self.s.command("/memory recall codigo")
            self.s.command("What is our codigo?")
        self.assertNotIn(value, out.getvalue())
        self.assertNotIn(value, self.last())
        self.assertIn("[REDACTED]", out.getvalue())

    def test_similarity_needs_consent_and_excludes_values(self):
        from continuum_code.memory import semantic_memory as sem

        self.s.command("/memory remember retry limit = ExampleCase")
        original = self.chats()
        other = self.session("other")
        other.command("/memory remember never here = OtherValue")
        cmd = "/memory semantic How often should we try again?"
        with patch(
            "continuum_code.integrations.nodes.node_transport.local_embeddings"
        ) as request:
            with patch("continuum_code.core.app.yes", return_value=False):
                self.s.command(cmd)
            request.assert_not_called()
            with patch("continuum_code.core.app.yes", return_value=True):
                request.return_value = {
                    "model": sem.MODEL,
                    "data": [
                        {"index": 1, "embedding": [2, 0]},
                        {"index": 0, "embedding": [1, 0]},
                    ],
                }
                self.s.command(cmd)
                request.assert_called_once_with(
                    sem.MODEL,
                    [
                        "search_query: How often should we try again?",
                        "search_document: retry limit",
                    ],
                )
                self.assertIn("similarity 1.000", self.output.getvalue())
                self.assertEqual(self.chats(), original)
                self.ask.assert_not_called()
                self.s.command("/memory off")
                with self.assertRaisesRegex(ValueError, "off"):
                    self.s.command(cmd)
                request.assert_called_once()

    def test_bad_vectors_never_reach_the_console(self):
        from continuum_code.memory import semantic_memory as sem

        for bad in (
            None,
            [],
            [0, 0],
            [True, 0],
            ["word", 0],
            [1],
            [float("nan"), 1],
            [float("inf"), 0],
        ):
            with self.assertRaises(ValueError):
                sem.similarities(
                    {
                        "model": sem.MODEL,
                        "data": [
                            {"index": 0, "embedding": [1, 0]},
                            {"index": 1, "embedding": bad},
                        ],
                    },
                    2,
                )
        with self.assertRaises(ValueError):
            sem.similarities(
                {"model": sem.MODEL, "data": [{"index": 0, "embedding": [1]}] * 2}, 2
            )
        with self.assertRaises(ValueError):
            sem.similarities({"model": "unexpected", "data": []}, 2)

    def test_incidental_values_are_preview_only(self):
        for topic, choice, other, query in [
            ("programming language", "Go", "Rust", "Go to the login page"),
            ("frontend", "React", "Svelte", "Make the button react to clicks"),
            ("theme", "light", "dark", "Add a light border"),
            ("primary color", "orange", "blue", "Add an orange border"),
        ]:
            self.s.command(f"/memory remember {topic} = {choice}")
            self.assertEqual(memory.lookup(self.s.store, query), ([], False))
            self.s.command(f"/memory remember {topic} = {other}")
            self.assertEqual(memory.lookup(self.s.store, query), ([], False))
            with self.assertRaisesRegex(ValueError, "Resolve"):
                memory.lookup(self.s.store, topic)
        self.s.command("/memory recall React")
        self.assertIn("Value-only", self.output.getvalue())

    def test_alias_masking_after_credential_change(self):
        self.s.command("/memory remember retry limit = 7")
        self.s.command("/memory alias 1 = MixedCaseValue")
        with (
            patch.dict(os.environ, OPENAI_API_KEY="MixedCaseValue"),
            redirect_stdout(io.StringIO()) as out,
        ):
            self.s.command("/memory aliases")
        self.assertNotIn("mixedcasevalue", out.getvalue().lower())
        self.assertIn("[REDACTED]", out.getvalue())
