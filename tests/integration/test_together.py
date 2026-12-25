"""Moving, deleting, undoing and redoing: every file or none, whatever happens meanwhile."""

import os
import stat
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import rewind
from tests.integration.test_trust import SHOP, Project, new, reply

ROOT = Path(__file__).resolve().parents[2]
MINE = "# written by hand\n"


class Case(Project):
    def disk(self):
        return {
            p.relative_to(self.root).as_posix(): p.read_text()
            for p in sorted(self.root.rglob("*"))
            if p.is_file()
        }

    def mode(self, name):
        return stat.S_IMODE((self.root / name).stat().st_mode)

    def two(self):
        self.replies = [reply("Hecho.", new("a.py", "a = 1\n"), new("b.py", "b = 1\n"))]
        self.type("crea a.py y b.py")
        return self.disk()

    def meanwhile(self, moment, action):
        """Do something from outside just before or after one of the writes."""
        real, count = rewind.write, []

        def write(*args, **options):
            count.append(args)
            if moment == ("before", len(count)):
                action()
            real(*args, **options)
            if moment == ("after", len(count)):
                action()

        return patch.object(rewind, "write", write)

    def refused(self, line):
        with self.assertRaises((ValueError, OSError)):
            self.type(line)


class Move(Case):
    def test_a_move_keeps_text_and_permissions(self):
        self.shop.chmod(0o755)
        self.assertIn("✓ Moved to", self.type("/move shop.py src/item.py"))
        self.assertEqual(self.disk(), {"src/item.py": SHOP})
        self.assertEqual(self.mode("src/item.py"), 0o755)
        self.type("/undo")
        self.assertEqual(self.disk(), {"shop.py": SHOP})
        self.assertEqual(self.mode("shop.py"), 0o755)
        self.type("/redo")
        self.assertEqual(self.mode("src/item.py"), 0o755)

    def test_the_permissions_are_there_before_the_name(self):
        """Nobody can open the new file while it has other permissions."""
        self.shop.chmod(0o640)
        seen, link = [], os.link

        def noted(source, target, **where):
            seen.append(os.stat(source, dir_fd=where["src_dir_fd"]).st_mode & 0o777)
            return link(source, target, **where)

        with (
            patch.object(os, "link", noted),
            patch.object(os, "chmod", side_effect=AssertionError("by name")),
        ):
            self.type("/move shop.py item.py")
        self.assertEqual(seen, [0o640])

    def test_an_edit_of_the_new_file_keeps_the_old_one(self):
        with self.meanwhile(
            ("after", 1), lambda: (self.root / "item.py").write_text(MINE)
        ):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {"shop.py": SHOP, "item.py": MINE})
        self.assertFalse(self.s.store.active())

    def test_an_edit_of_the_new_file_at_the_end_brings_the_old_one_back(self):
        with self.meanwhile(
            ("after", 2), lambda: (self.root / "item.py").write_text(MINE)
        ):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {"shop.py": SHOP, "item.py": MINE})

    def test_an_edit_of_the_old_file_is_kept(self):
        with self.meanwhile(("before", 2), lambda: self.shop.write_text(MINE)):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.disk(), {"shop.py": MINE})

    def test_a_file_outside_keeps_its_permissions_and_text(self):
        """The new file is changed for another name of a private file elsewhere."""
        private = self.root.parent / "private.txt"
        for same in (False, True):
            private.write_text(SHOP if same else "keep\n")
            private.chmod(0o600)

            def swap():
                (self.root / "item.py").unlink()
                os.link(private, self.root / "item.py")

            with self.subTest(same=same), self.meanwhile(("after", 1), swap):
                self.refused("/move shop.py item.py")
            self.assertEqual(self.text("shop.py"), SHOP)
            self.assertEqual(stat.S_IMODE(private.stat().st_mode), 0o600)
            self.assertEqual(private.read_text(), SHOP if same else "keep\n")
            (self.root / "item.py").unlink(missing_ok=True)

    def test_a_link_in_place_of_the_new_file(self):
        private = self.root.parent / "private.txt"
        private.write_text("keep\n")

        def swap():
            (self.root / "item.py").unlink()
            (self.root / "item.py").symlink_to(private)

        with self.meanwhile(("after", 1), swap):
            self.refused("/move shop.py item.py")
        self.assertEqual(self.text("shop.py"), SHOP)
        self.assertEqual(private.read_text(), "keep\n")


class Together(Case):
    def test_undo_stops_before_the_first_file(self):
        """An edit made while the question waits. Neither of the two files goes."""
        for name in ("a.py", "b.py"):
            with self.subTest(name=name):
                before = self.two()

                def edit(question, name=name):
                    (self.root / name).write_text(MINE)
                    return True

                self.answer = edit
                self.refused("/undo")
                self.answer = True
                self.assertEqual(self.disk(), before | {name: MINE})
                self.assertEqual(len(self.s.store.active()), 2)
                (self.root / name).write_text(before[name])
                self.type("/undo")
                self.assertEqual(self.disk(), {"shop.py": SHOP})

    def test_undo_and_redo_with_an_edit_between_two_writes(self):
        before = self.two()
        for line in ("/undo", "/redo"):
            for moment in (("before", 2), ("after", 2)):
                with self.subTest(line=line, moment=moment):
                    start, sent = self.disk(), []

                    def edit(sent=sent):
                        sent.append(self.disk())
                        self.shop.write_text(MINE)

                    # The edit is to a file that has no part in the operation.
                    with self.meanwhile(moment, edit):
                        self.type(line)
                    self.assertTrue(sent)
                    self.assertEqual(self.text("shop.py"), MINE)
                    self.shop.write_text(SHOP)
                    self.type("/redo" if line == "/undo" else "/undo")
                    self.assertEqual(self.disk(), start)
            self.type("/undo") if line == "/undo" else None
        self.type("/redo")
        self.assertEqual(self.disk(), before)

    def test_undo_puts_the_first_file_back_when_the_second_changes(self):
        before = self.two()
        names = []

        def edit():
            left = [n for n in ("a.py", "b.py") if (self.root / n).exists()]
            names.extend(left)
            (self.root / left[0]).write_text(MINE)

        with self.meanwhile(("before", 2), edit):
            self.refused("/undo")
        self.assertEqual(len(names), 1)
        self.assertEqual(self.disk(), before | {names[0]: MINE})
        self.assertEqual(len(self.s.store.active()), 2)

    def test_redo_takes_the_first_file_away_when_the_second_changes(self):
        self.two()
        self.type("/undo")

        def edit():
            missing = [n for n in ("a.py", "b.py") if not (self.root / n).exists()]
            (self.root / missing[0]).write_text(MINE)

        with self.meanwhile(("before", 2), edit):
            self.refused("/redo")
        self.assertEqual(len(self.disk()), 2)
        self.assertIn(MINE, self.disk().values())
        self.assertFalse(self.s.store.active())

    def test_delete_is_all_or_nothing_and_keeps_permissions(self):
        self.two()
        (self.root / "a.py").chmod(0o755)
        before = self.disk()

        def edit():
            left = [n for n in ("a.py", "b.py") if (self.root / n).exists()]
            (self.root / left[0]).write_text(MINE)

        with self.meanwhile(("before", 2), edit):
            self.refused("/delete a.py b.py")
        self.assertEqual(len(self.disk()), 3)
        for name, text in before.items():
            (self.root / name).write_text(text)
        self.assertEqual(self.mode("a.py"), 0o755)
        self.assertIn("✓ Deleted", self.type("/delete a.py b.py"))
        self.type("/undo")
        self.assertEqual(self.disk(), before)
        self.assertEqual(self.mode("a.py"), 0o755)

    def test_another_change_of_the_program_while_the_question_waits(self):
        self.two()

        def another(question):
            other = app.Session(self.root)
            try:
                other.store.commit("a.py", "a = 1\n", "a = 2\n")
            finally:
                other.store.db.close()
            return True

        self.answer = another
        self.refused("/undo")
        self.assertEqual(self.text("a.py"), "a = 2\n")
        self.assertEqual(self.text("b.py"), "b = 1\n")

    def test_a_batch_undo_is_one_step_too(self):
        before = self.two()

        def edit():
            left = [n for n in ("a.py", "b.py") if (self.root / n).exists()]
            (self.root / left[0]).write_text(MINE)

        with self.meanwhile(("before", 2), edit):
            self.refused("/batch undo")
        kept = self.disk()
        self.assertEqual(kept.keys(), before.keys())
        self.assertEqual(sum(kept[n] != before[n] for n in before), 1)


class Interrupted(Case):
    """The program closes at every point of each command. Then it opens again."""

    def die(self, line, place):
        code = f"""
            import os
            from pathlib import Path
            from continuum_code.core import app
            from continuum_code.memory import rewind
            app.yes = lambda question: True
            session = app.Session(Path({str(self.root)!r}))
            real, count = rewind.write, [0]
            def write(*args, **options):
                count[0] += 1
                if {place!r} == ("before", count[0]):
                    os._exit(7)
                real(*args, **options)
                if {place!r} == ("after", count[0]):
                    os._exit(7)
            rewind.write = write
            session.command({line!r})
        """
        done = subprocess.run(
            [sys.executable, "-B", "-c", textwrap.dedent(code)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(done.returncode, 7, done.stderr[-600:])

    def test_everything_is_as_before(self):
        self.two()
        (self.root / "a.py").chmod(0o755)
        for line in ("/move a.py c.py", "/delete a.py b.py", "/undo"):
            before = self.disk()
            for place in [(w, n) for n in (1, 2) for w in ("before", "after")]:
                with self.subTest(line=line, place=place):
                    self.die(line, place)
                    self.s.store.db.close()
                    self.s = app.Session(self.root)
                    self.assertEqual(self.disk(), before)
                    self.assertEqual(self.mode("a.py"), 0o755)
                    self.assertEqual(len(self.s.store.active()), 2)
        self.type("/undo")
        self.assertEqual(self.disk(), {"shop.py": SHOP})
        self.s.store.db.close()


if __name__ == "__main__":
    unittest.main()
