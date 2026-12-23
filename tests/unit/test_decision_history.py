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
