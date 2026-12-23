"""Decision history, retirement and scope for 3.15.0. All data is synthetic."""

import io
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory import project_memory as memory
from continuum_code.memory.context_window import Budget

ROOT = Path(__file__).resolve().parents[2]


class Case(unittest.TestCase):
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

    def seed(self, *texts, name="app"):
        s = self.session(name)
        for text in texts:
            s.log("user", text, kind="request")
            s.log("assistant", "OK", kind="reply")
        s.save()
        return s

    def run_memory(self, line, session=None):
        """Return only what this command printed."""
        start = len(self.output.getvalue())
        (session or self.s).command("/memory " + line)
        return self.output.getvalue()[start:]

    def values(self, session=None):
        return [
            (r["id"], r["choice"])
            for r in memory.records((session or self.s).store)
        ]

    def trail(self, session=None):
        return [
            (r["id"], r["choice"], r["state"], r["replaced_by"])
            for r in memory.earlier((session or self.s).store)
        ]

    def table(self, name):
        return [tuple(r) for r in self.s.store.db.execute(f"SELECT * FROM {name}")]

    def last(self):
        return self.ask.call_args.args[1][-1]["content"]

    def replaced(self):
        """SQLite (1) replaced by PostgreSQL (2)."""
        self.seed("Use SQLite", "Use PostgreSQL")
        self.run_memory("resolve 2")


class History(Case):
    def test_replaced_value_keeps_its_source_and_stays_out_of_requests(self):
        self.replaced()
        self.assertEqual(self.trail(), [(1, "SQLite", "superseded", 2)])
        for line in ("recall what did we use before", "history"):
            shown = self.run_memory(line)
            self.assertIn("database = SQLite · chat 1 /history 1", shown)
            self.assertIn("replaced by #2", shown)
        self.assertIn("1 earlier", self.run_memory("project"))
        self.s.command("Which database do we use?")
        self.assertIn("PostgreSQL", self.last())
        self.assertNotIn("SQLite", self.last())

    def test_past_search_filters_by_topic(self):
        self.replaced()
        self.run_memory("remember frontend = React")
        self.run_memory("remember frontend = Vue")
        self.run_memory("resolve 4")
        shown = self.run_memory("recall qué base de datos usábamos antes")
        self.assertIn("SQLite", shown)
        self.assertNotIn("React", shown)

    def test_repetition_updates_the_last_mention_only(self):
        self.seed("Use SQLite", "Use PostgreSQL", "Use SQLite")
        shown = self.run_memory("conflicts")
        self.assertRegex(
            shown,
            r"#1 .*chat 1 /history 1 · last confirmed chat 1 /history 5 · latest mention",
        )
        self.assertEqual(shown.count("latest mention"), 1)
        self.assertEqual(len(self.values()), 2)
        self.assertFalse(self.trail())

    def test_forget_erases_the_whole_trail_and_stays_forgotten(self):
        s = self.seed("Use SQLite", "Use PostgreSQL")
        self.run_memory("resolve 2")
        self.run_memory("remember database = MySQL")
        self.run_memory("resolve 3")
        self.assertEqual(len(self.trail()), 2)
        chats = self.table("chats")
        self.assertIn("2 earlier entries erased", self.run_memory("forget 3"))
        self.assertEqual(self.table("chats"), chats)
        s.log("user", "Anything else?", kind="request")
        s.save()
        self.assertEqual(self.values(self.session()), [])
        for table in (
            "project_decisions",
            "decision_history",
            "decision_mentions",
        ):
            self.assertEqual(self.table(table), [], table)

    def test_forgotten_value_is_not_left_under_another_decision(self):
        # MySQL (1) and SQLite (2) were replaced in turn by PostgreSQL (3).
        for value in ("MySQL", "SQLite", "PostgreSQL"):
            self.run_memory("remember database = " + value)
            if value != "MySQL":
                self.run_memory(f"resolve {self.values()[0][0]}")
        self.run_memory("remember database = SQLite")
        self.run_memory("forget 4")
        self.assertEqual(self.values(), [(3, "PostgreSQL")])
        self.assertEqual(self.trail(), [(1, "MySQL", "superseded", 3)])

    def test_forget_one_earlier_value(self):
        self.replaced()
        self.run_memory("forget 1")
        self.assertEqual((self.values(), self.trail()), ([(2, "PostgreSQL")], []))

    def test_second_resolution_gets_a_clear_error(self):
        self.seed("Use SQLite", "Use PostgreSQL")
        other = self.session()
        self.assertEqual(len(self.values(other)), 2)
        self.run_memory("resolve 1")
        with self.assertRaisesRegex(ValueError, "no longer current"):
            other.command("/memory resolve 2")
        self.assertEqual(self.values(other), [(1, "SQLite")])

    def test_returning_to_a_replaced_value_is_a_new_conflict(self):
        self.replaced()
        self.s.command("Cambia la base de datos a SQLite")
        self.ask.assert_not_called()
        self.assertEqual(self.values(), [(3, "SQLite"), (2, "PostgreSQL")])
        self.assertEqual(len(self.trail()), 1)

    def test_many_replaced_values_use_no_request_budget(self):
        self.run_memory("remember database = Final")
        self.s.store.db.executemany(
            """INSERT INTO decision_history(id,project,name,value_key,topic,choice,
                                            state,replaced_by)
               VALUES(?,?,'database',?,'database',?,'superseded',1)""",
            [(i, self.s.store.key, f"old{i}", f"Old{i}") for i in range(2, 202)],
        )
        self.s.store.db.commit()
        self.assertIn("Page 20 of 20", self.run_memory("history 20"))
        self.s.command("What did we decide?")
        self.assertIn("Final", self.last())
        self.assertNotIn("Old", self.last())
        self.assertNotIn("omitted by", self.output.getvalue())

    def test_unknown_or_foreign_ids_look_the_same(self):
        self.replaced()
        other = self.session("other")
        for action in ("resolve", "forget"):
            errors = []
            for number in (1, 2, 999):
                with self.assertRaises(ValueError) as caught:
                    other.command(f"/memory {action} {number}")
                errors.append(str(caught.exception))
            self.assertEqual(set(errors), {"Decision not found in this project."})
        self.assertEqual(memory.earlier(other.store), [])
        self.assertEqual(len(self.trail()), 1)


class Retirement(Case):
    def test_command_keeps_the_source(self):
        self.seed("Use SQLite")
        chats = self.table("chats")
        self.assertIn("source kept", self.run_memory("retract 1"))
        self.assertEqual(self.values(), [])
        self.assertEqual(self.trail(), [(1, "SQLite", "retracted", None)])
        self.assertIn("chat 1 /history 1 · retracted", self.run_memory("history"))
        self.assertEqual(self.table("chats"), chats)
        self.s.command("Which database do we use?")
        self.assertNotIn("SQLite", self.last())
        with self.assertRaisesRegex(ValueError, "no longer current"):
            self.s.command("/memory retract 1")
        # Reopening the store must not mistake a retired value for a leftover.
        self.assertEqual(len(self.trail(self.session())), 1)
        self.assertIn("Forgot #1", self.run_memory("forget 1"))
        self.assertFalse(self.trail())

    def test_retired_value_can_be_decided_again(self):
        self.seed("Use SQLite")
        self.run_memory("alias 1 = almacén de datos")
        self.run_memory("retract 1")
        self.run_memory("remember database = SQLite")
        self.assertEqual(self.values(), [(2, "SQLite")])
        found, _ = memory.lookup(self.s.store, "¿Cuál es el almacén de datos?")
        self.assertEqual([r["id"] for r in found], [2])
        self.run_memory("forget 2")
        self.assertEqual((self.values(), self.trail()), ([], []))
        self.assertFalse(self.table("decision_aliases"))

    def test_statement_asks_first(self):
        for text in (
            "Ya no usamos SQLite.",
            "We no longer use SQLite",
            "Do not use SQLite",
            "Hemos dejado de usar SQLite",
            "We don't use SQLite anymore",
            "We no longer use SQLite for the database",
        ):
            with self.subTest(text=text):
                self.run_memory("remember database = SQLite")
                number = self.values()[0][0]
                asked = []

                def answer(value, asked=asked):
                    return lambda question: asked.append(question) or value

                memory.lookup(self.s.store, text, answer(False))
                self.assertEqual(self.values(), [(number, "SQLite")])
                memory.lookup(self.s.store, text, answer(True))
                self.assertEqual(self.values(), [])
                self.assertEqual(len(asked), 2)
                self.assertIn(f"#{number}", asked[0])

    def test_statement_without_a_prompt_only_suggests(self):
        self.seed("Use SQLite")
        self.s.command("Ya no usamos SQLite")
        self.assertIn("/memory retract ID", self.output.getvalue())
        self.assertEqual(self.values(), [(1, "SQLite")])
        self.ask.assert_called_once()

    def test_unrelated_negatives_never_ask(self):
        self.seed("Use SQLite")
        for text in (
            "We no longer use tabs",
            "Do not use SQLite in the login page tests yet",
            "Why do we no longer use SQLite?",
            "Do not use colors\nor SQLite",
        ):
            memory.lookup(self.s.store, text, lambda q: self.fail(q))
        self.assertEqual(len(self.values()), 1)

    def test_change_from_another_terminal_while_asking(self):
        self.seed("Use SQLite")
        other = self.session()

        def answer(_):
            other.command("/memory forget 1")
            return True

        memory.lookup(self.s.store, "Ya no usamos SQLite", answer)
        self.assertIn("Decision not found", self.output.getvalue())
        self.assertFalse(self.trail())

    def test_missing_value_is_not_a_decision(self):
        self.seed("Use SQLite", "Decision: database = none")
        self.assertEqual(self.values(), [(1, "SQLite")])
        with self.assertRaisesRegex(ValueError, "retract"):
            self.s.command("/memory remember database = ninguna")
        self.s.command("Decisión: base de datos = ninguna")
        self.assertIn("Not saved as a value", self.output.getvalue())
        self.assertEqual(self.values(), [(1, "SQLite")])


class Scope(Case):
    def scoped(self):
        self.run_memory("remember database [tests] = SQLite")
        self.run_memory("remember database = PostgreSQL")

    def test_task_naming_a_scope_uses_it(self):
        self.scoped()
        for text in (
            "Write tests for the store",
            "¿Qué base de datos usamos en las pruebas?",
        ):
            self.s.command(text)
            self.assertIn('"scope": "tests"', self.last())
            self.assertIn("SQLite", self.last())
            self.assertNotIn("PostgreSQL", self.last())
        self.assertIn("· [tests]", self.output.getvalue())

    def test_general_question_shows_both_without_conflict(self):
        self.scoped()
        self.s.command("Which database do we use?")
        self.assertIn('{"topic": "database", "value": "PostgreSQL"}', self.last())
        self.assertIn(
            '{"topic": "database", "scope": "tests", "value": "SQLite"}', self.last()
        )
        self.assertNotIn("Conflicting", self.output.getvalue())

    def test_unscoped_requests_are_unchanged(self):
        self.run_memory("remember database = SQLite")
        self.s.command("Which database do we use?")
        self.assertNotIn("scope", self.last())

    def test_same_scope_conflicts_and_names_are_unified(self):
        self.run_memory("remember database [tests] = SQLite")
        shown = self.run_memory("remember base de datos [pruebas] = MySQL")
        self.assertIn("Conflicting", shown)
        with self.assertRaisesRegex(ValueError, "Resolve"):
            memory.lookup(self.s.store, "Which database do we use for tests?")
        # A shared word is not enough to stop unrelated work.
        self.assertEqual(memory.lookup(self.s.store, "Run the tests"), ([], False))
        self.assertIn("left out", self.output.getvalue())
        self.run_memory("resolve 2")
        self.assertEqual(self.trail(), [(1, "SQLite", "superseded", 2)])

    def test_operations_stay_inside_their_scope(self):
        self.scoped()
        with self.assertRaisesRegex(ValueError, "No conflict"):
            self.s.command("/memory resolve 1")
        self.run_memory("forget 1")
        self.assertEqual(self.values(), [(2, "PostgreSQL")])
        self.assertEqual(
            memory.lookup(self.s.store, "Use SQLite for the database"), ([], True)
        )

    def test_scope_is_explicit_and_validated(self):
        self.assertIsNone(memory.parse("Usaremos SQLite para los tests"))
        self.assertEqual(
            memory.parse("Decision: database [tests] = SQLite"),
            ("database [tests]", "SQLite"),
        )
        for label in (
            "database []",
            "database [a] [b]",
            "[tests]",
            "database [password]",
            "database [sk-abcdefghij]",
            "database [" + "x" * 31 + "]",
        ):
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.s.command(f"/memory remember {label} = SQLite")
        self.run_memory("remember database = SQLite")
        with self.assertRaises(ValueError):
            self.s.command("/memory alias 1 = store [tests]")
        self.assertEqual(len(self.values()), 1)

    def test_topic_named_like_a_scope(self):
        self.scoped()
        self.run_memory("remember test framework = pytest")
        self.s.command("Which test framework do we use?")
        self.assertIn("pytest", self.last())
        self.assertNotIn("SQLite", self.last())


class Contradiction(Case):
    def test_migration_warns_and_continues(self):
        self.seed("Use SQLite")
        for text in (
            "Migrate the storage layer to PostgreSQL",
            "Migra el almacenamiento a PostgreSQL.",
            "Replace SQLite with Postgres",
        ):
            start = len(self.output.getvalue())
            self.s.command(text)
            self.assertIn(
                "differs from a recorded decision", self.output.getvalue()[start:]
            )
        self.assertEqual(self.ask.call_count, 3)
        self.assertEqual(self.values(), [(1, "SQLite")])

    def test_discussion_does_not_warn(self):
        self.seed("Use SQLite")
        for text in (
            "Compare SQLite and PostgreSQL",
            "Why not PostgreSQL?",
            "Can we migrate to PostgreSQL?",
            "Migrate the storage layer to SQLite",
            "Move the button to the left",
        ):
            memory.lookup(self.s.store, text)
        self.assertNotIn("differs", self.output.getvalue())
        self.assertEqual(self.values(), [(1, "SQLite")])


class Paused(Case):
    def test_statements_written_while_off_are_never_saved(self):
        self.seed("Use SQLite")
        self.run_memory("off")
        self.seed("Use React")
        self.assertIsNone(memory.records(self.s.store))
        shown = self.run_memory("on")
        self.assertIn("1 statements written while off were not saved", shown)
        self.assertIn("chat 2 /history 1", shown)
        self.assertNotIn("React", shown)
        self.seed("Use pnpm")
        self.assertEqual(
            [choice for _, choice in self.values(self.session())], ["pnpm", "SQLite"]
        )

    def test_repeated_switches_are_harmless(self):
        self.seed("Use SQLite")
        for action in ("off", "off", "on", "on"):
            self.run_memory(action)
        self.assertEqual(self.values(), [(1, "SQLite")])


class Migration(Case):
    """3.13.3 tables, exactly as that version creates and reads them."""

    def old_store(self):
        self.run_memory("remember database = SQLite")
        self.run_memory("remember frontend = React")
        self.run_memory("alias 1 = almacén de datos")
        with self.s.store.db as db:
            db.execute("DROP TABLE decision_history")
            db.execute("DROP TABLE decision_mentions")

    def test_existing_rows_stay_current(self):
        self.old_store()
        before = {
            t: self.table(t) for t in ("project_decisions", "decision_aliases", "chats")
        }
        s = self.session()
        self.assertEqual(self.values(s), [(2, "React"), (1, "SQLite")])
        self.assertEqual({t: self.table(t) for t in before}, before)
        self.assertFalse(self.trail(s))
        self.run_memory("project", s)
        self.assertEqual(
            memory.lookup(s.store, "¿Cuál es el almacén de datos?")[0][0]["choice"],
            "SQLite",
        )

    def test_opt_out_survives(self):
        self.old_store()
        with self.s.store.db as db:
            db.execute("INSERT INTO decision_opt_out VALUES(?)", (self.s.store.key,))
        self.assertIsNone(memory.records(self.session().store))

    def test_earlier_client_never_sees_replaced_values(self):
        self.replaced()
        # This is the complete query used by 3.13.3.
        rows = self.s.store.db.execute(
            "SELECT * FROM project_decisions WHERE project=? ORDER BY id DESC",
            (self.s.store.key,),
        ).fetchall()
        self.assertEqual([r["choice"] for r in rows], ["PostgreSQL"])
        self.assertEqual(
            rows[0].keys(),
            "id project name value_key topic choice chat entry".split(),
        )

    def test_deletion_by_an_earlier_client_is_honored(self):
        self.replaced()
        with self.s.store.db as db:
            db.execute("DELETE FROM project_decisions WHERE id=2")
        s = self.session()
        self.assertEqual((self.values(s), self.trail(s)), ([], []))
        self.assertEqual(self.table("decision_mentions"), [])


class Interruption(Case):
    def test_kill_between_archiving_and_deleting_changes_nothing(self):
        self.seed("Use SQLite", "Use PostgreSQL")
        self.values()
        # SIGKILL from inside the transaction, right after the trail is written.
        code = """if True:
            import os, signal, sys
            from pathlib import Path
            from continuum_code.memory import project_memory as memory
            from continuum_code.memory.storage import Store
            store = Store(Path(sys.argv[1]))
            def stop(sql):
                if sql.lstrip().startswith("DELETE FROM project_decisions"):
                    count = "SELECT count(*) FROM decision_history"
                    store.db.set_trace_callback(None)
                    assert store.db.execute(count).fetchone()[0] == 1
                    os.kill(os.getpid(), signal.SIGKILL)
            store.db.set_trace_callback(stop)
            memory.records(store, "resolve", "2")
        """
        done = subprocess.run(
            [sys.executable, "-B", "-c", code, str(self.root / "app")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(done.returncode, -signal.SIGKILL, done.stderr)
        s = self.session()
        self.assertEqual(self.values(s), [(2, "PostgreSQL"), (1, "SQLite")])
        self.assertFalse(self.trail(s))
        self.run_memory("resolve 2", s)
        self.assertEqual(self.values(s), [(2, "PostgreSQL")])
        self.assertEqual(len(self.trail(s)), 1)


if __name__ == "__main__":
    unittest.main()
