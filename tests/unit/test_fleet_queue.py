"""Private SQLite fixtures, without a live model or network."""

import json
import os
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import fleet_queue as queue
from continuum_code.integrations.nodes import node_registry
from continuum_code.memory.storage import Store
from continuum_code.models.providers import Model

DIGEST = "c" * 64
DEFAULT_MODEL = Model()


class FleetQueue(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.folder / "home"))
        )
        self.store = self.open_store("a")

    def open_store(self, name):
        path = self.folder / name
        path.mkdir(exist_ok=True)
        store = Store(path)
        self.addCleanup(store.db.close)
        return store

    def add(
        self,
        role="planner",
        path="app.py",
        deps=(),
        model=DEFAULT_MODEL,
        goal="Review",
        digest=DIGEST,
    ):
        return queue.add(self.store, role, model, path, goal, digest, deps)

    def test_lease_restart_and_project_boundary(self):
        a = self.store
        b = self.open_store("b")
        other = self.open_store("a")
        with queue.lock(a):
            done = self.add()
            queue.start(a, done.id)
            queue.finish(a, done.id, "Plan")
            pending = self.add(deps=[done.id])
            queue.start(a, pending.id)
            waiting = self.add(deps=[pending.id])
            with (
                self.assertRaisesRegex(ValueError, "another terminal"),
                queue.lock(other),
            ):
                self.fail("Double lock")
            with queue.lock(b):
                self.assertEqual(queue.jobs(b), [])
                for action in (queue.start, queue.cancel, queue.fail):
                    with self.assertRaises(ValueError):
                        action(b, pending.id)
                with self.assertRaises(ValueError):
                    queue.add(
                        b, "reviewer", Model(), "app.py", "Check", DIGEST, [done.id]
                    )
            self.assertEqual(queue.jobs(a)[1].state, "running")
        a.db.close()
        with queue.lock(other):
            self.assertEqual(
                [j.state for j in queue.jobs(other)], ["done", "failed", "queued"]
            )
            with self.assertRaises(ValueError):
                queue.start(other, waiting.id)
            queue.start(other, pending.id)
            queue.finish(other, pending.id, "Ready")
            self.assertEqual(queue.start(other, waiting.id).state, "running")

    def test_writer_conflicts_and_atomic_stage(self):
        s = self.store
        with queue.lock(s):
            dev = self.add("developer", "Café.md")
            reader = self.add("reviewer", dev.path, [dev.id])
            with self.assertRaises(ValueError):
                queue.start(s, reader.id)
            for step in [None, queue.start, queue.fail, queue.start, queue.finish]:
                if step == queue.finish:
                    step(s, dev.id, "Done", "Text")
                elif step:
                    step(s, dev.id)
                with self.assertRaisesRegex(ValueError, "writer"):
                    self.add("documentation", "CAFE\u0301.md")
            with self.assertRaises(ValueError):
                queue.staged(s, [dev.id, reader.id])
            self.assertEqual(queue.jobs(s)[0].state, "done")
            queue.staged(s, [dev.id])
            self.add("documentation", dev.path)
            queue.start(s, reader.id)
            with self.assertRaises(ValueError):
                queue.cancel(s, dev.id)

    def test_stage_joins_the_chat_transaction(self):
        s = self.store
        with queue.lock(s):
            dev = self.add("developer")
            queue.start(s, dev.id)
            done = queue.finish(s, dev.id, "Ready", "Change")
            self.assertEqual(queue.fail(s, dev.id), done)
            with self.assertRaises(RuntimeError), s.db:
                s.db.execute("BEGIN IMMEDIATE")
                queue.staged(s, [dev.id], in_transaction=True)
                self.assertEqual(queue.jobs(s)[0].state, "staged")
                raise RuntimeError("Simulated chat save failure")
            self.assertEqual(queue.jobs(s), [done])

    def test_cancel_propagates_only_downstream(self):
        s = self.store
        with queue.lock(s):
            dev = self.add("developer")
            queue.start(s, dev.id)
            queue.finish(s, dev.id, "Done", "Change")
            reader = self.add(deps=(dev.id,))
            keep = self.add()
            last = self.add(deps=(reader.id, keep.id))
            self.assertEqual(queue.cancel(s, dev.id), (dev.id, reader.id, last.id))
            jobs = queue.jobs(s)
            self.assertEqual(jobs[2], keep)
            self.assertIsNone(jobs[0].proposed)
            self.add("developer")
            for deps in ([last.id], [keep.id, keep.id], [True], [100]):
                with self.assertRaises(ValueError):
                    self.add(deps=deps)

    def test_model_snapshot_and_private_data(self):
        s = self.store
        value = "private-value-1234"
        with queue.lock(s), patch.dict(os.environ, CONTINUUM_NODE_X=value):
            node = node_registry.parse(
                "desk https://desk.example key=CONTINUUM_NODE_X timeout=42 stream=off"
            )
            model = Model("node:desk", "example", node)
            job = self.add(model=model)
            with self.assertRaises(FrozenInstanceError):
                job.role = "developer"
            self.assertEqual(queue.jobs(s), [job])
            for options in (
                {"model": replace(model, node=replace(node, key=value))},
                {"model": Model("node:desk", "example")},
                {"model": Model("OpenAI", value)},
                {"goal": value},
                {"role": "root"},
                {"path": "../app.py"},
                {"role": "developer", "path": "tests/main.py"},
                {"digest": "x" * 64},
            ):
                with self.assertRaises(ValueError):
                    self.add(**options)
            queue.start(s, job.id)
            with self.assertRaises(ValueError):
                queue.finish(s, job.id, value)
            with self.assertRaises(ValueError):
                queue.finish(s, job.id, "reply", "forbidden edit")
            self.assertNotIn(value, "\n".join(s.db.iterdump()))
            config = json.loads(
                s.db.execute("SELECT model FROM fleet_jobs").fetchone()[0]
            )
            config["node"].pop("key")
            with s.db:
                s.db.execute("UPDATE fleet_jobs SET model=?", (json.dumps(config),))
            with self.assertRaises(ValueError):
                queue.jobs(s)

    def test_limit_and_completed_reader(self):
        s = self.store
        with queue.lock(s):
            jobs = [self.add() for _ in range(24)]
            with self.assertRaisesRegex(ValueError, "full"):
                self.add()
            queue.start(s, jobs[0].id)
            queue.finish(s, jobs[0].id, "Done")
            self.add()
            with self.assertRaises(ValueError):
                queue.start(s, jobs[0].id)
