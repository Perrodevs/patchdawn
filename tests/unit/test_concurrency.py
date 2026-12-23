import io
import multiprocessing
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import parallel_edits as pe
from continuum_code.core import task_resources as resources
from continuum_code.core.app import Session
from continuum_code.models.providers import Model


def trace_worker(pipe, model, name, path):
    with pipe:
        for event in ("start", "end"):
            with path.open("a") as log:
                print(name, event, file=log)
            if event == "start":
                time.sleep(0.1)
        pipe.send_bytes(b'{"_latencies":[0.1]}')


def stop_first(pipe, model, name, path):
    with pipe:
        if name == "B":
            path.touch()
        pipe.send_bytes(b'{"error":"failed"}')


class Scheduling(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(folder / "home")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.root = folder / "project"
        self.root.mkdir()
        self.app = Session(self.root)
        self.addCleanup(self.app.store.db.close)
        self.path = folder / "trace"
        self.tasks = [("A", self.path), ("B", self.path)]

    def test_auto_adapts(self):
        opts = self.app.preferences.options
        for machine in [
            (8192, 8, 1),
            (24576, 2, 1),
            (24576, 8, 2),
            (24576, 8, 4),
            (None, 8, None),
        ]:
            self.assertEqual(resources.plan_workers(opts, machine)[0], 1)
        fast = (24576, 8, 1)
        self.assertEqual(resources.plan_workers(opts, fast)[0], 2)
        self.assertEqual(
            resources.plan_workers({**opts, "low_power": True}, fast)[0], 1
        )
        self.app.preferences.update({"workers": "single"})
        other = Session(self.root)
        self.addCleanup(other.store.db.close)
        self.assertEqual(resources.plan_workers(other.preferences.options, fast)[0], 1)
        with self.assertRaises(ValueError):
            self.app.preferences.update({"workers": "unlimited"})

    def test_one_at_a_time_and_latency(self):
        before = set(multiprocessing.active_children())
        with (
            resources.measure(self.app) as meter,
            patch.object(pe, "worker", trace_worker),
        ):
            meter.workers = 1
            meter.reserve(2, 512)
            self.assertEqual(pe.run_pair(Model(), self.tasks), [{}, {}])
        self.assertEqual(
            self.path.read_text().splitlines(), ["A start", "A end", "B start", "B end"]
        )
        self.assertEqual(set(multiprocessing.active_children()), before)
        self.assertEqual(meter.latencies, [0.1, 0.1])
        self.assertGreater(meter.duration, 0)
        with (
            patch("continuum_code.core.telemetry.gpu_percent", return_value=None),
            patch("continuum_code.core.telemetry.hardware", return_value=(24576, 8, 1)),
        ):
            self.app.command("/resources")
        self.assertIn("GPU now unavailable", self.out.getvalue())
        self.assertIn("mean 0.10 s", self.out.getvalue())
        self.assertFalse(self.app.history)

    def test_failure_does_not_start_queued_worker(self):
        with (
            resources.measure(self.app) as meter,
            patch.object(pe, "worker", stop_first),
        ):
            meter.workers = 1
            with self.assertRaisesRegex(ValueError, "Agent A"):
                pe.run_pair(Model(), self.tasks)
        self.assertFalse(self.path.exists())
