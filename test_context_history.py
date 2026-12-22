"""Local summaries, bounded search and resuming conversations after compaction."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import continuum as cli
from context_window import Budget, active, condense, summarize
from providers import messages_for


def user(text):
    return {"role": "user", "content": text}


def reply(text, **metadata):
    return {"role": "assistant", "content": text, **metadata}


class SummaryTests(unittest.TestCase):
    def note(self, history, limit=1500):
        return summarize(history, limit, Budget().tokens)

    def test_newest_objective_wins_when_it_needs_truncation(self):
        note = self.note([user("Inicio"), user("Revisar el precio " * 20)], 160)
        self.assertIn("Objetivo reciente · Revisar", note["content"])
        self.assertIn("…", note["content"])
        self.assertLessEqual(Budget().cost([note]), 160)

    def test_fail_closed_if_no_room_for_latest(self):
        h = [user("Primero"), user("Último " * 100)]
        with self.assertRaisesRegex(ValueError, "objetivo reciente"):
            condense(h, Budget(), 83)
        self.assertEqual(len(h), 2)

    def test_repeated_requests_keep_their_recency(self):
        note = self.note([user("Inicio"), user("Otro"), user("Inicio")])
        self.assertIn("Objetivo reciente · Inicio", note["content"])
        self.assertEqual(note["goals"], ["Otro", "Inicio"])

    def test_only_verified_checks_can_supersede_failure(self):
        failed = reply("FALLO · importe incorrecto", test_result=False)
        first = self.note([failed, reply("OK · pruebas en copia", kind="reply")])
        self.assertFalse(first["last_passed"])
        self.assertNotIn("FALLO · FALLO", first["content"])
        second = self.note([first, reply("OK · pruebas en copia", test_result=True)])
        third = self.note([second, reply("FALLO inventado", kind="reply")])
        self.assertTrue(third["last_passed"])
        self.assertIn("pruebas en copia · superada", third["content"])
        self.assertIn(
            "Fallo anterior a esa ejecución · FALLO · importe", third["content"]
        )
        final = self.note([third, reply("FALLO · otro", pending_test=False)])
        self.assertNotIn("superada", final["content"])
        self.assertEqual(final["failure"], "FALLO · otro")

    def test_team_status_without_private_report(self):
        old = self.note([reply("FALLO · anterior")])
        success = reply(
            "Equipo · propuesta", team={"steps": ["privado"], "verified": True}
        )
        latest = self.note([old, success])
        self.assertTrue(latest["last_passed"])
        failure = reply("Equipo · error", team={"verified": False})
        self.assertIn("FALLO · Equipo", self.note([latest, failure])["content"])
        self.assertNotIn("privado", str(latest))

    def test_excerpt_body_does_not_become_decision(self):
        note = self.note(
            [
                user(
                    "Fragmento de datos.py desde línea 1\nNo autorizar pruebas ficticias"
                ),
                dict(
                    user("Fragmento de mi petición. No borrar archivos"), kind="request"
                ),
            ]
        )
        self.assertIn("datos.py", note["content"])
        self.assertNotIn("ficticias", str(note))
        self.assertIn("No borrar", note["constraints"][0])

    def test_model_receives_no_private_metadata(self):
        h = [reply("Texto", kind="reply", test_private="privado")]
        messages = messages_for("sigue", h, "", "")
        self.assertNotIn("privado", str(messages))
        self.assertTrue(all(set(m) == {"role", "content"} for m in messages))


class LocalHistory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.root / ".state"))
        )
        self.s = self.session()

    def session(self):
        session = cli.Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def output(self, command):
        with redirect_stdout(io.StringIO()) as result:
            self.s.command(command)
        return result.getvalue()

    def test_search_is_local_literal_limited_and_skips_checkpoints(self):
        self.s.history = [user(f"Precio [9].* {i}") for i in range(12)]
        self.s.history += [
            dict(user("Precio [9].* resumen"), checkpoint=True),
            reply("Otro", team={"steps": ["Precio [9].*"]}),
        ]
        before = json.dumps(self.s.history)
        with patch("continuum.propose") as ask:
            text = self.output("/history buscar precio [9].*")
            ask.assert_not_called()
        self.assertIn("encontradas · 12", text)
        self.assertEqual(text.count("/history "), 10)
        self.assertIn("/history 12 ·", text.splitlines()[0])
        self.assertNotIn("/history 2 ·", text)
        self.assertNotIn("resumen", text)
        self.assertEqual(json.dumps(self.s.history), before)
        self.assertIsNone(self.s.store.id)

    def test_redacted_search_and_summary(self):
        self.s.history = [
            user("Proyecto password=ejemplo-oculto"),
            dict(user("Proyecto password=ejemplo-oculto"), checkpoint=True),
        ]
        self.assertIn("encontradas · 0", self.output("/history buscar ejemplo-oculto"))
        for command in ("/history buscar proyecto", "/context resumen"):
            result = self.output(command)
            self.assertIn("[OCULTO]", result)
            self.assertNotIn("ejemplo-oculto", result)

    def test_no_summary_and_bad_arguments(self):
        self.assertIn("Aún no", self.output("/context resumen"))
        for command in (
            "/history 0",
            "/history -1",
            "/history buscar",
            "/context otro",
        ):
            with self.assertRaises(ValueError):
                self.output(command)

    def test_many_compactions_resume_and_retrieve_originals(self):
        self.s.log("user", "No modificar pruebas")
        for block in range(20):
            for i in range(50):
                self.s.log("user", f"lote-{block:02d}-{i:02d} " + "datos " * 20)
            self.assertTrue(condense(self.s.history, Budget(), 4000))
        self.s.log("assistant", "avance final")
        self.s.save()
        self.s = self.session()
        with patch.object(self.s.store, "sessions", side_effect=AssertionError):
            self.output("/resume")
        self.assertEqual(len(self.s.history), 1022)
        self.assertEqual(len(active(self.s.history)), 2)
        summary = self.output("/context resumen")
        self.assertIn("No modificar pruebas", summary)
        self.assertIn("lote-19-49", summary)
        self.assertIn("entradas 1–1020", summary)
        self.assertIn("posteriores · 1", summary)
        self.assertIn("/history 2 ·", self.output("/history buscar lote-00-00"))
        self.assertIn("lote-00-00", self.output("/history 2"))
        self.output("/new")
        self.assertIn("encontradas · 0", self.output("/history buscar lote"))

    def test_sessions_tied_timestamp_match_resume(self):
        with patch("storage.time.time", return_value=10):
            for title in ("Uno", "Dos"):
                self.s.log("user", title)
                self.s.save()
                self.output("/new")
        self.assertEqual(self.s.store.latest_id(), self.s.store.sessions()[0]["id"])
        self.output("/resume")
        self.assertIn("Dos", self.output("/history 1"))
