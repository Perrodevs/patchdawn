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

    def test_held_out_controls(self):
        from tests.acceptance.verified_cases import cases

        tasks = cases()
        self.assertEqual(len({task.name for task in tasks}), 6)
        self.assertTrue({t.name for t in tasks}.isdisjoint(t.name for t in TASKS))
        for task in tasks:
            with self.subTest(name=task.name), redirect_stdout(io.StringIO()):
                self.assertFalse(run(task, False)[0])
                solved, log = run(task, True)
                self.assertTrue(solved, log)

    def test_other_correct_answers(self):
        by_name = {task.name: task for task in TASKS}
        two = by_name["two-files"]
        direct = {
            "config.py": "TAX = 21\nCURRENCY = 'EUR'\n",
            "app.py": "from config import CURRENCY\n\n\ndef receipt(amount):\n"
            "    return f'{amount} {CURRENCY}'\n",
        }
        cases = [(two, direct)]
        for name, note in (
            ("calculator", "# Works without eval() or exec().\n"),
            ("quoted-fields", "# No need to import csv here.\n"),
        ):
            task = by_name[name]
            edits = [
                dict(zip(("file", "before", "after"), e, strict=True))
                for e in task.answer
            ]
            solved = changes(task.files, edits)
            cases.append((task, {**solved, "app.py": note + solved["app.py"]}))
        for task, files in cases:
            with self.subTest(task=task.name), redirect_stdout(io.StringIO()):
                passed, log = runner.test({**files, CHECK: task.test()}, Path.cwd())
                self.assertTrue(passed, log)

    def test_suite_shape(self):
        self.assertEqual(len(TASKS), 30)
        self.assertEqual(len({task.name for task in TASKS}), 30)
        for task in TASKS:
            self.assertNotIn(CHECK, task.files)


if __name__ == "__main__":
    unittest.main()
