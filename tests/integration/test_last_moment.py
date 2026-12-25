"""Somebody saves a file in the very moment that PatchDawn is changing it.

Each case saves just before one step on the disk, in the two ways that editors use,
with and without a disk that can swap two files. Whatever happens, that text exists.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import rewind
from continuum_code.workspace import placing
from tests.integration.test_timeline import Interrupted
from tests.integration.test_together import MINE, Case
from tests.integration.test_trust import SHOP


def in_place(path, text):
    path.write_text(text)


def by_rename(path, text):
    other = path.with_name("editor.tmp")
    other.write_text(text)
    os.replace(other, path)


class Meanwhile:
    """Save a file just before one numbered step, and count the steps."""

    def __init__(self, test, step, save, swaps):
        self.step, self.save, self.count = step, save, 0
        real = placing.exchange if swaps else lambda *args: False
        self.patches = [patch.object(placing, "exchange", self.before(real))]
        for name in ("link", "unlink", "rename"):
            call = self.before(getattr(os, name))
            self.patches.append(patch.object(placing.os, name, call))
        for one in self.patches:
            test.enterContext(one)

    def before(self, real):
        def call(*args, **options):
            self.count += 1
            if self.count == self.step:
                self.save()
            return real(*args, **options)

        return call

    def stop(self):
        self.step = 0


class Saved:
    """The checks for both commands."""

    def everything(self):
        return [p.read_text() for p in self.root.rglob("*") if p.is_file()]

    def every_step(self, names, command):
        for swaps in (True, False):
            for save in (in_place, by_rename):
                for name in names:
                    step = 1
                    while self.one(swaps, save, name, step, command):
                        step += 1
                    self.assertGreater(step, 2)

    def one(self, swaps, save, name, step, command):
        case = type(self)("runTest")
        with self.subTest(swaps=swaps, save=save.__name__, name=name, step=step):
            try:
                case.setUp()
                path = case.root / name
                editor = Meanwhile(case, step, lambda: save(path, MINE), swaps)
                said = command(case)
                editor.stop()
                if editor.count < step:
                    return False
                self.assertIn(MINE, case.everything(), said)
                self.assertEqual(list(case.root.rglob(".continuum-*")), [])
                self.assertEqual(
                    case.s.store.db.execute("SELECT * FROM write_traces").fetchall(), []
                )
            finally:
                case.doCleanups()
        return True

    def runTest(self):
        """Only to build a case by hand."""


class MoveMeanwhile(Saved, Case):
    def move(case):
        try:
            return case.type("/move shop.py item.py")
        except (ValueError, OSError) as exc:
            return str(exc)

    def test_the_old_and_the_new_file(self):
        self.every_step(["shop.py", "item.py"], MoveMeanwhile.move)

    def test_one_file_through_the_journal(self):
        def commit(new, **options):
            def write(case):
                try:
                    return str(case.s.store.commit("shop.py", SHOP, new, **options))
                except (ValueError, OSError) as exc:
                    return str(exc)

            return write

        self.every_step(["shop.py"], commit("x = 1\n"))
        self.every_step(["shop.py"], commit(None, remove=True))

    def test_a_late_save_of_the_old_file_stops_the_move(self):
        real, hits = os.rename, []

        def rename(source, *args, **options):
            if source == "shop.py" and not hits:
                hits.append(1)
                self.shop.write_text(MINE)
            return real(source, *args, **options)

        with patch.object(placing.os, "rename", rename):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {"shop.py": MINE})
        self.assertFalse(self.s.store.active())

    def test_a_foreign_file_with_the_same_text_is_not_deleted(self):
        item = self.root / "item.py"
        with self.meanwhile(("before", 1), lambda: item.write_text(SHOP)):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {"shop.py": SHOP, "item.py": SHOP})

    def test_nothing_is_brought_back_that_the_person_deleted(self):
        with self.meanwhile(("before", 2), self.shop.unlink):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {})

    def test_a_hidden_file_of_somebody_else_is_kept(self):
        other = self.root / (".continuum-" + "d" * 24)
        other.write_text(SHOP[:5])

        def fail(*args, **options):
            raise OSError("disk")

        with patch.object(rewind, "write", fail):
            self.refused("/move shop.py item.py")
        self.assertEqual(other.read_text(), SHOP[:5])

    def test_a_group_of_an_older_version_goes_back(self):
        """12.4 left the plan without traces. Only a new file stays."""
        edits = [
            {"name": "item.py", "old": None, "new": SHOP},
            {"name": "shop.py", "old": SHOP, "new": None},
        ]
        self.shop.rename(self.root / "item.py")
        store = self.s.store
        with store.db:
            store.db.execute(
                "INSERT INTO rewind_intents VALUES(?,?,2)",
                (store.key, rewind.json.dumps(edits)),
            )
        with store.exclusive():
            store.recover()
        self.assertEqual(self.disk(), {"item.py": SHOP, "shop.py": SHOP})


CLOSE = """
import os, sys
from pathlib import Path
from continuum_code.core import app
from continuum_code.workspace import placing

app.yes = lambda question: True
root, line, step, swaps = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
session = app.Session(Path(root))
count = 0

def ending(real):
    def call(*args, **options):
        global count
        if options or real is swap:
            count += 1
            if count == step:
                os._exit(7)
        return real(*args, **options)
    return call

swap = placing.exchange if swaps == "True" else lambda *args: False
placing.exchange = ending(swap)
for name in ("link", "unlink", "rename"):
    setattr(os, name, ending(getattr(os, name)))
session.command(line)
"""


class Closed(Case):
    """The program closes at each step on the disk, and then it opens again."""

    def close(self, line, step, swaps):
        self.s.store.db.close()
        done = subprocess.run(
            [sys.executable, "-B", "-c", CLOSE, self.root, line, str(step), str(swaps)],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertIn(done.returncode, (0, 7), done.stderr[-600:])
        return done.returncode == 7

    def each_step(self, check, meanwhile=lambda case: None):
        for swaps in (True, False):
            step, closed = 1, True
            while closed:
                case = Closed("runTest")
                with self.subTest(swaps=swaps, step=step):
                    try:
                        case.setUp()
                        closed = case.close("/move shop.py item.py", step, swaps)
                        if closed:
                            meanwhile(case)
                            case.open()
                            check(case)
                    finally:
                        case.doCleanups()
                step += 1
            self.assertGreater(step, 5)

    def runTest(self):
        """Only to build a case by hand."""

    def open(self):
        store = app.Session(self.root).store
        self.addCleanup(store.db.close)
        with store.exclusive():
            store.recover()
        left = store.db.execute("SELECT * FROM write_traces").fetchall()
        self.assertEqual(left, [])

    def test_everything_is_as_before(self):
        self.each_step(
            lambda case: self.assertEqual(case.disk(), {"shop.py": SHOP}),
        )

    def test_a_save_in_between_is_kept(self):
        for name in ("shop.py", "item.py"):
            self.each_step(
                lambda case, name=name: self.assertEqual(case.text(name), MINE),
                lambda case, name=name: by_rename(case.root / name, MINE),
            )


class RestoreMeanwhile(Saved, Interrupted):
    def restore(case):
        case.answers = [True]
        try:
            return case.run_line("/restore 1")
        except (ValueError, OSError) as exc:
            return str(exc)

    def test_a_replaced_and_a_removed_file(self):
        self.every_step(["a.txt", "d.txt"], RestoreMeanwhile.restore)


# The cases of the parent belong to its own file.
for name in dir(Interrupted):
    if name.startswith("test_"):
        setattr(RestoreMeanwhile, name, None)


if __name__ == "__main__":
    unittest.main()
