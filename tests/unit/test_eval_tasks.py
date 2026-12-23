"""Every /eval task must be solvable, start unsolved and be judged by its check."""

import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path

from continuum_code.core.app import changes
from continuum_code.execution import runner
from continuum_code.models.eval_tasks import CHECK, TASKS


def run(task, solved):
    files = task.files
    if solved:
        edits = [
            dict(zip(("file", "before", "after"), e, strict=True)) for e in task.answer
        ]
        files = changes(files, edits)
    return runner.test({**files, CHECK: task.test()}, Path.cwd())


class EvalTasks(unittest.TestCase):
    def test_controls(self):
        with redirect_stdout(io.StringIO()), ThreadPoolExecutor(6) as pool:
            before = list(pool.map(lambda t: run(t, False), TASKS))
            after = list(pool.map(lambda t: run(t, True), TASKS))
        for task, (early, _), (late, log) in zip(TASKS, before, after, strict=True):
            with self.subTest(task=task.name):
                self.assertFalse(early)
                self.assertTrue(late, log)

    def test_suite_shape(self):
        self.assertEqual(len(TASKS), 30)
        self.assertEqual(len({task.name for task in TASKS}), 30)
        for task in TASKS:
            self.assertNotIn(CHECK, task.files)


if __name__ == "__main__":
    unittest.main()
