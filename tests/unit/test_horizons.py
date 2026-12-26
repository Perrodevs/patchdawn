import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.core.studio import diff_rows
from continuum_code.memory.context_window import Budget, condense, summarize
from continuum_code.memory.continuity import recall
from continuum_code.models import providers
from continuum_code.worlds.engine.singularity import DEFAULTS, Engine
from continuum_code.worlds.gallery.catalog import HORIZONS


def request(text, **kw):
    return dict(role="user", kind="request", content=text, **kw)


class Continuity(unittest.TestCase):
    def setUp(self):
        self.h = [
            request("Galatea consume fruta"),
            request("Galatea oculta", excluded=True),
            {"role": "assistant", "kind": "reply", "content": "Galatea herramienta"},
            request("/run Galatea secreto"),
            {"role": "user", "kind": "excerpt", "content": "Galatea fichero"},
            {"role": "user", "content": "Resumen", "checkpoint": True, "sources": []},
        ]

    def test_exclusions(self):
        text = recall(self.h, "Galatea", Budget(), 512)
        self.assertIn("consume fruta", text)
        self.assertEqual(text.count("Galatea"), 1)
        self.assertNotIn("fruta", recall(self.h, "Otra", Budget(), 512))
        self.assertEqual("", recall(self.h, "Galatea", Budget(), 40))

    def test_chat_without_checkpoint_text(self):
        self.h[-1].update(sources=[(1, "user", True)], content="Galatea consume fruta")
        self.assertFalse(recall(self.h, "Galatea", Budget(), 512))
        turns = providers.messages_for(
            "Galatea", [], "", "", chat_only=True, recall_history=self.h
        )
        self.assertIn("fruta", str(turns))

    def test_recover_command_and_opt_out(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, CONTINUUM_HOME=tmp + "/data"),
            redirect_stdout(io.StringIO()) as output,
        ):
            project = Path(tmp) / "project"
            project.mkdir()
            s = Session(project)
            self.addCleanup(s.store.db.close)
            s.history = self.h
            s.command("/memory recover Galatea")
            self.assertIn("consume fruta", output.getvalue())
            s.command("/memory off")
            self.assertFalse(s.recovery_options()["recover"])
            with self.assertRaises(ValueError):
                s.command("/memory recover Galatea")
            s.log("user", "Galatea privada", kind="request")
            s.history.append(self.h[5].copy())
            s.command("/memory on")
            self.assertNotIn("privada", recall(s.history, "Galatea", Budget(), 512))

    def test_request_tail(self):
        history = [request("long " * 160 + "URSA")]
        self.assertIn("URSA", summarize(history, 1000, Budget().tokens)["content"])

    def test_no_cloud_history(self):
        self.assertNotIn("fruta", str(providers._external_history(self.h)))
        self.assertNotIn(
            "fruta", str(providers.messages_for("Galatea", self.h, "", ""))
        )

    def test_local_prompt(self):
        turns = providers.messages_for("Galatea", self.h, "", "", recall_history=self.h)
        self.assertIn("fruta", str(turns))
        self.assertLessEqual(Budget().cost(turns), Budget().capacity)
        self.assertEqual(len(self.h), 6)

    def test_after_save_and_reload(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, CONTINUUM_HOME=tmp + "/data"),
            redirect_stdout(io.StringIO()),
        ):
            project = Path(tmp) / "project"
            project.mkdir()
            s = Session(project)
            s.history = [request("Inicio"), request("Galatea asignada al puerto 7261")]
            for cycle in range(5):
                s.history.extend(
                    request(f"Item {cycle}.{n} " + "contenido " * 22) for n in range(40)
                )
                self.assertTrue(condense(s.history, Budget(), 900))
            s.save()
            s.store.db.close()
            restored = Session(project)
            self.addCleanup(restored.store.db.close)
            restored.resume("")
            self.assertIn("7261", recall(restored.history, "Galatea", Budget(), 512))
            self.assertEqual(len(restored.history), 207)

    def test_most_recent_correction_first(self):
        self.h.insert(1, request("Galatea consume nueces"))
        text = recall(self.h, "Galatea", Budget(), 512)
        self.assertLess(text.index("nueces"), text.index("fruta"))


class Visuals(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                TERM="xterm",
                NO_COLOR="",
                CONTINUUM_REDUCE_MOTION="",
                SSH_CONNECTION="",
                SSH_TTY="",
            )
        )

    def test_rotation_and_still(self):
        for enabled in [True, False]:
            e = Engine(
                DEFAULTS | {"theme": "Eclipse", "rotation": 30, "motion": enabled}
            )
            e.draw(1, 1, 55, 20, now=10)
            e.draw(1, 1, 55, 20, now=41)
            self.assertEqual(e.world != "Eclipse", enabled)
            self.assertEqual(bool(e.fade_length), enabled)

    def test_opening(self):
        e = Engine(DEFAULTS | {"theme": "Sakura", "color": "truecolor"})
        now = e.react.last
        e.reveal(now, opening=True)
        e.draw(1, 1, 60, 24, now=now + 0.1)
        self.assertFalse(any(e.front[:60]))
        e.draw(1, 1, 60, 24, now=now + 2)
        self.assertTrue(any(e.front[:60]))
        self.assertFalse(e.fade_length)

    def test_cpu_pressure_reduces_detail_then_recovers(self):
        e = Engine(DEFAULTS | {"theme": "Supernova", "adaptive": True})
        now = e.react.last
        e.cpu_sample = (now, 0)
        with patch("time.process_time", return_value=1):
            e.draw(1, 1, 50, 15, now=now + 1.5)
            reduced = e.detail
            self.assertLess(reduced, 1)
            e.draw(1, 1, 50, 15, now=now + 3)
            self.assertGreater(e.detail, reduced)

    def test_battery(self):
        e = Engine(DEFAULTS | {"theme": "Wormhole", "low_power": True, "rotation": 30})
        e.draw(1, 1, 55, 20, now=10)
        e.draw(1, 1, 55, 20, now=41)
        self.assertLessEqual(e.hz, 6)
        self.assertEqual(e.world, "Wormhole")

    def test_braille_and_plain(self):
        for plain in [False, True]:
            e = Engine(
                DEFAULTS | {"theme": "Wormhole", "color": "truecolor", "ascii": plain}
            )
            text = e.draw(1, 1, 100, 30)
            self.assertEqual(any(0x2800 <= ord(c) < 0x2900 for c in text), not plain)

    def test_project_preferences(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, CONTINUUM_HOME=tmp + "/state"),
        ):
            for name in ("one", "two", "one"):
                project = Path(tmp) / name
                project.mkdir(exist_ok=True)
                s = Session(project)
                if name == "one" and s.preferences.options["theme"] != "Quantum Core":
                    s.command("/theme project Quantum Core")
                self.assertEqual(
                    s.preferences.options["theme"] == "Quantum Core", name == "one"
                )
                self.assertNotIn("theme", s.preferences.layers["global"])
                s.store.db.close()

    def test_color_and_weather(self):
        values = []
        for weather, strength in (("rain", 0), ("clear", 0), ("clear", 32)):
            e = Engine(
                DEFAULTS
                | {"theme": "Ancient Ruins", "weather": weather, "color_mix": strength}
            )
            e.draw(1, 1, 80, 30, now=e.react.last)
            values.append(tuple(e.front))
        self.assertEqual(len(set(values)), 3)
        self.assertEqual(len(HORIZONS), 12)

    def test_legacy_preferences_remain_readable(self):
        from continuum_code.terminal import preferences

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            values = {"theme": "Supernova", "rotation": 30, "fps": 5}
            preferences.write_layer(path, values)
            self.assertEqual(preferences.read(path), {"fps": 5})
            self.assertEqual(preferences.read_layer(path), values)
            preferences.write(path, {"theme": "Saturn"})
            self.assertEqual(preferences.read_layer(path)["theme"], "Saturn")
            preferences.write_layer(path, {})
            self.assertFalse(preferences.read_layer(path))

    def test_diff(self):
        lines = list(diff_rows("f", "a\nb\n", "a\nc\n"))
        self.assertTrue(any(tag == "add" and "2  +c" in line for tag, line in lines))
        self.assertTrue(any(tag == "del" and "-b" in line for tag, line in lines))
