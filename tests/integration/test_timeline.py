"""Time Machine reads the journal of writes and goes back only after checking."""

import hashlib
import io
import os
import random
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import rewind, timeline
from continuum_code.workspace import time_machine

ROOT = Path(__file__).resolve().parents[2]


class Case(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "site"
        self.root.mkdir()
        self.page = self.root / "index.html"
        self.page.write_text("<h1>Start</h1>\n<p>text</p>\n<footer>end</footer>\n")
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.base),
                CONTINUUM_HOME=str(self.base / "data"),
                NO_COLOR="1",
                CONTINUUM_SIMPLE="1",
            )
        )
        self.answers, self.questions = [], []
        self.enterContext(patch.object(app, "yes", side_effect=self.answer))
        self.s = self.open()

    def answer(self, question):
        self.questions.append(question)
        reply = self.answers.pop(0) if self.answers else True
        return reply() if callable(reply) else reply

    def open(self):
        with redirect_stdout(io.StringIO()) as out:
            session = app.Session(self.root)
        self.opening = out.getvalue()
        self.addCleanup(session.store.db.close)
        return session

    def reopen(self):
        self.s.store.db.close()
        self.s = self.open()

    def edit(self, text, **files):
        """One request that writes several files. None deletes one."""
        self.s.log("user", text, kind="request")
        self.s.log("assistant", "Edited", kind="reply", implementation=None)
        for name, content in files.items():
            self.s.files[name.replace("_", ".")] = content
        with redirect_stdout(io.StringIO()):
            self.s.save(step="proposal")
            self.s.apply()

    def run_line(self, line):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def disk(self):
        return {
            str(p.relative_to(self.root)): p.read_text()
            for p in self.root.rglob("*")
            if p.is_file()
        }


class Restore(Case):
    def setUp(self):
        super().setUp()
        self.original = self.page.read_text()
        self.edit("Call it Shop", index_html=self.original.replace("Start", "Shop"))
        self.edit(
            "Add a style and a script",
            index_html=self.original.replace("Start", "Shop 2"),
            style_css="p{color:red}\n",
        )
        self.second = self.disk()
        self.edit("Make it blue", style_css="p{color:blue}\n")

    def test_the_list_survives_closing_the_program(self):
        self.reopen()
        text = self.run_line("/timeline")
        for words in ("3 · ", "Make it blue", "Call it Shop", "0 · Before PatchDawn"):
            self.assertIn(words, text)
        self.assertLess(text.index("Make it blue"), text.index("Call it Shop"))
        shown = self.run_line("/timeline 2")
        self.assertIn("+p{color:red}", shown)
        self.assertIn("-<h1>Shop</h1>", shown)
        with self.assertRaisesRegex(ValueError, "no moment 9"):
            self.run_line("/timeline 9")

    def test_back_to_a_moment_and_undo_and_redo(self):
        third = self.disk()
        text = self.run_line("/restore 1")
        self.assertIn("✓ Restored and checked on disk", text)
        self.assertEqual(
            self.disk(), {"index.html": self.original.replace("Start", "Shop")}
        )
        self.assertIn("Undone", self.run_line("/undo"))
        self.assertEqual(self.disk(), third)
        self.assertIn("Redone", self.run_line("/redo"))
        self.assertEqual(list(self.disk()), ["index.html"])
        self.reopen()
        self.run_line("/restore 2")
        self.assertEqual(self.disk(), self.second)
        self.run_line("/restore 0")
        self.assertEqual(self.disk(), {"index.html": self.original})
        self.assertIn("Restored", self.run_line("/timeline"))

    def test_one_file_leaves_the_others_alone(self):
        self.run_line("/restore 0 index.html")
        self.assertEqual(self.page.read_text(), self.original)
        self.assertEqual((self.root / "style.css").read_text(), "p{color:blue}\n")

    def test_one_file_without_a_number(self):
        # The style has one other version, so there is nothing to choose.
        self.run_line("/restore style.css")
        self.assertEqual((self.root / "style.css").read_text(), "p{color:red}\n")
        with (
            redirect_stdout(io.StringIO()) as out,
            self.assertRaisesRegex(ValueError, "Say which moment"),
        ):
            self.s.command("/restore index.html")
        self.assertIn("2 saved versions", out.getvalue())
        self.s.interactive = True
        with patch.object(time_machine.view, "ask", return_value="2"):
            self.run_line("/restore index.html")
        self.assertEqual(self.page.read_text(), self.original)

    def test_no_means_nothing_changes(self):
        before = self.disk()
        self.answers = [False]
        self.assertIn("Nothing was restored", self.run_line("/restore 0"))
        self.assertEqual(self.disk(), before)
        self.assertEqual(len(timeline.moments(self.s.store)), 3)

    def test_a_missing_file_comes_back(self):
        self.run_line("/delete style.css")
        self.run_line("/restore 3")
        self.assertTrue((self.root / "style.css").exists())
        (self.root / "style.css").unlink()
        # The person removed it, so a whole return asks. Naming it is enough.
        self.answers = [False]
        self.assertIn("You removed style.css yourself", self.run_line("/restore 3"))
        self.assertFalse((self.root / "style.css").exists())
        self.run_line("/restore 3 style.css")
        self.assertEqual((self.root / "style.css").read_text(), "p{color:blue}\n")

    def test_separate_lines_of_the_person_stay(self):
        now = self.page.read_text()
        self.page.write_text(now.replace("end", "my own footer"))
        text = self.run_line("/restore 0 index.html")
        self.assertIn("keeps the lines you changed yourself", text)
        self.assertEqual(
            self.page.read_text(), self.original.replace("end", "my own footer")
        )

    def test_exact_replaces_them_and_undo_returns_them(self):
        mine = self.page.read_text().replace("end", "my own footer")
        self.page.write_text(mine)
        self.answers = [False]
        text = self.run_line("/restore 0 exact")
        self.assertIn("▲ This also replaces your own changes · index.html\n", text)
        self.assertEqual(self.page.read_text(), mine)
        self.run_line("/restore 0 index.html exact")
        self.assertEqual(self.page.read_text(), self.original)
        self.run_line("/undo")
        self.assertEqual(self.page.read_text(), mine)

    def test_exact_without_changes_of_the_person_has_no_warning(self):
        self.assertNotIn("your own changes", self.run_line("/restore 0 exact"))

    def test_an_overlapping_change_is_never_replaced_silently(self):
        mine = self.page.read_text().replace("Shop 2", "Mine")
        self.page.write_text(mine)
        self.answers = [False]
        text = self.run_line("/restore 0 index.html")
        self.assertIn("You changed index.html yourself, in the same place", text)
        self.assertEqual(self.page.read_text(), mine)
        self.answers = [True, True]
        self.run_line("/restore 0 index.html")
        self.assertEqual(self.page.read_text(), self.original)
        self.run_line("/undo")
        self.assertEqual(self.page.read_text(), mine)

    def test_a_part_of_a_moment_is_not_called_the_whole(self):
        mine = self.page.read_text().replace("Shop 2", "Mine")
        self.page.write_text(mine)
        self.answers = [False, True]
        text = self.run_line("/restore 0")
        self.assertIn("✓ Restored and checked on disk · style.css", text)
        self.assertIn("▲ Not everything went back · index.html", text)
        self.assertEqual(self.disk(), {"index.html": mine})
        self.answers = [False]
        text = self.run_line("/restore 0")
        self.assertIn("Nothing was restored.", text)
        self.assertNotIn("✓", text)

    def test_a_file_of_the_person_is_never_removed(self):
        (self.root / "mine.txt").write_text("mine\n")
        self.run_line("/restore 0 exact")
        self.assertEqual(
            self.disk(), {"index.html": self.original, "mine.txt": "mine\n"}
        )

    def test_a_change_during_the_question_stops_everything(self):
        before = self.disk()

        def meddle():
            (self.root / "style.css").write_text("changed now\n")
            return True

        self.answers = [meddle]
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.run_line("/restore 0")
        self.assertEqual(self.disk(), {**before, "style.css": "changed now\n"})
        self.assertEqual(len(timeline.moments(self.s.store)), 3)

    def test_success_is_only_said_after_reading_the_disk(self):
        real = rewind.write_group

        def spoiled(*args):
            result = real(*args)
            self.page.write_text("something else\n")
            return result

        with patch.object(rewind, "write_group", spoiled):
            text = self.run_line("/restore 0 index.html")
        self.assertNotIn("✓", text)
        self.assertIn("▲ Not as expected on disk · index.html", text)

    def test_parts_of_a_file(self):
        lines = [f"line {n}\n" for n in range(12)]
        self.edit("Long", long_txt="".join(lines))
        self.edit("Two changes", long_txt="".join(["top\n", *lines[1:11], "bottom\n"]))
        with patch.object(
            time_machine.partial.console_view, "ask", side_effect=["y", "n"]
        ):
            self.run_line("/restore 4 long.txt parts")
        text = (self.root / "long.txt").read_text()
        self.assertEqual(text, "".join([*lines[:11], "bottom\n"]))

    def test_waiting_proposals_and_read_only_mode(self):
        self.s.files["index.html"] = "waiting\n"
        with self.assertRaisesRegex(ValueError, "waiting changes"):
            self.run_line("/restore 0")
        self.s.files = self.s.base.copy()
        self.s.mode = "plan"
        with self.assertRaisesRegex(ValueError, "only reads"):
            self.run_line("/restore 0")

    def test_a_rewind_is_part_of_the_history(self):
        self.run_line("/rewind 3 files")
        self.assertEqual(self.disk(), self.second)
        self.edit("Add notes", notes_txt="hello\n")
        text = self.run_line("/timeline")
        self.assertIn("4 · ", text)
        self.assertIn("Went back with /rewind", text)
        fourth = timeline.moments(self.s.store)[3]
        self.assertEqual(
            timeline.at(self.s.store, fourth).files["style.css"], "p{color:red}\n"
        )
        self.run_line("/restore 3")
        self.assertEqual((self.root / "style.css").read_text(), "p{color:blue}\n")
        self.assertFalse((self.root / "notes.txt").exists())

    def test_compare(self):
        text = self.run_line("/timeline compare 1 3")
        self.assertIn("+ style.css", text)
        self.assertIn("~ index.html · 1 line changed", text)
        self.assertIn("+<h1>Shop 2</h1>", text)
        self.assertIn("No differences", self.run_line("/timeline compare 3"))
        self.page.write_text(self.original)
        text = self.run_line("/timeline compare 3 now index.html")
        self.assertIn("+<h1>Start</h1>", text)
        self.assertIn("you changed index.html", self.run_line("/timeline"))

    def test_nothing_known(self):
        with self.assertRaisesRegex(ValueError, "no saved version of other.html"):
            self.run_line("/restore other.html")
        self.run_line("/restore 3")
        self.assertIn("Nothing to restore", self.run_line("/restore 3"))


class Interrupted(Case):
    """A closed program leaves every file as it was before the return."""

    def setUp(self):
        super().setUp()
        self.edit("One", a_txt="a1\n", b_txt="b1\n", c_txt="c1\n")
        self.edit("Two", a_txt="a2\n", b_txt="b2\n", d_txt="d2\n")
        self.before = self.disk()

    def die(self, place):
        """Run the real command in a program that ends by itself at one place."""
        self.s.store.db.close()
        code = f"""
            import os, sys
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
            if {place!r} == ("record", 0):
                session.store.record_group = lambda *a: os._exit(7)
            session.command("/restore 1")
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

    def test_every_place_where_it_can_close(self):
        places = [(when, n) for n in (1, 2, 3) for when in ("before", "after")]
        for place in [*places, ("record", 0)]:
            with self.subTest(place=place):
                self.die(place)
                self.s = self.open()
                self.assertEqual(self.disk(), self.before)
                self.assertIn("as they were before it", self.opening)
                self.assertEqual(len(timeline.moments(self.s.store)), 2)
        self.run_line("/restore 1")
        self.assertNotIn("d.txt", self.disk())
        self.assertEqual((self.root / "a.txt").read_text(), "a1\n")

    def test_an_error_halfway_returns_the_first_files(self):
        real, count = rewind.write, []

        def fail(*args, **options):
            count.append(args)
            if len(count) == 2:
                raise OSError("disk full")
            return real(*args, **options)

        with patch.object(rewind, "write", fail), self.assertRaises(OSError):
            self.run_line("/restore 1")
        self.assertEqual(self.disk(), self.before)
        self.assertEqual(len(timeline.moments(self.s.store)), 2)

    def test_a_file_touched_meanwhile_is_kept(self):
        self.die(("after", 2))
        (self.root / "a.txt").write_text("mine\n")
        self.s = self.open()
        self.assertIn("external change preserved", self.opening)
        self.assertEqual(self.disk(), {**self.before, "a.txt": "mine\n"})

    def test_a_file_that_is_not_text_any_more_does_not_block_the_program(self):
        self.die(("after", 2))
        (self.root / "a.txt").write_bytes(b"\xff\xfe\x00")
        self.s = self.open()
        self.assertIn("external change preserved", self.opening)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"\xff\xfe\x00")
        self.assertEqual((self.root / "b.txt").read_text(), "b2\n")

    @unittest.skipIf(os.geteuid() == 0, "The administrator can always write.")
    def test_without_access_the_plan_waits(self):
        self.die(("after", 2))
        self.root.chmod(0o555)
        try:
            self.s = self.open()
            self.assertIn("Not back yet", self.opening)
        finally:
            self.root.chmod(0o755)
        self.reopen()
        self.assertEqual(self.disk(), self.before)


class Points(Case):
    def test_a_point_covers_files_that_patchdawn_never_wrote(self):
        (self.root / "mine.txt").write_text("first\n")
        self.assertIn("✓ Saved", self.run_line("/timeline save before the redesign"))
        saved = self.disk()
        self.edit("Change it", index_html="<h1>Other</h1>\n", new_css="x{}\n")
        (self.root / "mine.txt").write_text("second\n")
        self.reopen()
        self.assertIn("★ before the redesign", self.run_line("/timeline"))
        self.assertIn(
            "~ mine.txt", self.run_line("/timeline compare before the redesign")
        )
        self.run_line("/restore before the redesign")
        self.assertEqual(self.disk(), saved)
        self.assertTrue(any("Replace it too" in q for q in self.questions))
        self.run_line("/undo")
        self.assertEqual((self.root / "mine.txt").read_text(), "second\n")

    def test_names(self):
        self.run_line("/timeline save Version A")
        for name in ("version a", "12", "now", "page.html", "x" * 41, "a\tb\x07"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.run_line(f"/timeline save {name}")
        self.run_line("/timeline save")
        self.assertEqual(len(timeline.points(self.s.store)), 2)

    def test_forgetting_removes_the_texts(self):
        (self.root / "mine.txt").write_text("only here\n")
        self.run_line("/timeline save one")
        self.run_line("/timeline save two")
        count = "SELECT count(*) FROM point_texts"
        self.assertEqual(self.s.store.db.execute(count).fetchone()[0], 2)
        self.run_line("/timeline forget one")
        self.assertEqual(self.s.store.db.execute(count).fetchone()[0], 2)
        self.run_line("/timeline forget two")
        self.assertEqual(self.s.store.db.execute(count).fetchone()[0], 0)
        self.assertEqual((self.root / "mine.txt").read_text(), "only here\n")

    def test_the_limits_refuse_and_delete_nothing(self):
        self.run_line("/timeline save one")
        with (
            patch.object(timeline, "SPACE", 1),
            self.assertRaisesRegex(ValueError, "more than"),
        ):
            self.run_line("/timeline save two")
        with (
            patch.object(timeline, "POINTS", 1),
            self.assertRaisesRegex(ValueError, "already has"),
        ):
            self.run_line("/timeline save three")
        self.assertEqual([p["name"] for p in timeline.points(self.s.store)], ["one"])

    def test_a_lost_text_is_not_an_empty_file(self):
        (self.root / "empty.txt").write_text("")
        for change in (
            "DELETE FROM point_texts WHERE hash=?",
            "UPDATE point_texts SET data=x'00' WHERE hash=?",
            "UPDATE point_texts SET data='' WHERE hash=?",
        ):
            with self.subTest(change=change):
                self.run_line("/timeline save clean")
                (self.root / "empty.txt").write_text("mine\n")
                with self.s.store.db as db:
                    db.execute(change, (hashlib.sha256(b"").hexdigest(),))
                with self.assertRaisesRegex(ValueError, "damaged in empty.txt"):
                    self.run_line("/restore clean")
                self.assertEqual((self.root / "empty.txt").read_text(), "mine\n")
                self.run_line("/timeline forget clean")
                (self.root / "empty.txt").write_text("")

    def test_a_damaged_point_changes_nothing(self):
        self.run_line("/timeline save one")
        self.page.write_text("other\n")
        with self.s.store.db as db:
            db.execute("UPDATE point_texts SET data=x'00'")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.run_line("/restore one")
        self.assertEqual(self.page.read_text(), "other\n")

    def test_keys_are_never_stored(self):
        secret = "sk-" + "a1B2" * 12
        (self.root / "config.py").write_text(f'API_KEY = "{secret}"\n')
        self.s.reset()
        self.assertIn("may hold keys", self.run_line("/timeline save one"))
        self.s.store.db.close()
        for path in (self.base / "data").rglob("*"):
            if path.is_file():
                self.assertNotIn(secret.encode(), path.read_bytes())
        self.s = self.open()
        self.assertNotIn("config.py", timeline.paths(timeline.points(self.s.store)[0]))

    def test_a_key_that_appears_later_is_never_shown(self):
        self.edit("Settings", conf_py="A = 1\n")
        self.run_line("/timeline save one")
        secret = "sk-" + "a1B2" * 12
        (self.root / "conf.py").write_text(f'A = 1\nAPI_KEY = "{secret}"\n')
        self.s.reset()
        for line in ("compare one", "compare 1", "compare 0 now conf.py", "", "1"):
            self.assertNotIn(secret, self.run_line(f"/timeline {line}"))
        text = self.run_line("/restore one exact")
        self.assertNotIn(secret, text)
        self.assertIn("it may hold a key", text)
        self.assertIn(secret, (self.root / "conf.py").read_text())

    def test_tests_and_links_are_left_alone(self):
        (self.root / "test_shop.py").write_text("one\n")
        self.run_line("/timeline save one")
        (self.root / "test_shop.py").write_text("two\n")
        self.assertIn("test_shop.py · it is protected", self.run_line("/restore one"))
        self.assertEqual((self.root / "test_shop.py").read_text(), "two\n")
        outside = self.base / "outside.txt"
        outside.write_text("private\n")
        self.page.unlink()
        self.page.symlink_to(outside)
        self.assertIn("▲ Left as it is", self.run_line("/restore one index.html"))
        self.assertEqual(outside.read_text(), "private\n")


class Anything(Case):
    """Whatever is done, each moment is exactly what was on disk."""

    def test_random_work(self):
        seed = int(os.environ.get("TIMELINE_SEED", "20261224"))
        choose = random.Random(seed)
        known = {0: self.disk()}
        for turn in range(60):
            files = [f"f{n}.txt" for n in range(4)]
            present = [f for f in files if (self.root / f).exists()]
            action = choose.choice(
                ["edit"] * 4 + ["undo", "redo", "rewind", "back", "delete", "restore"]
            )
            before = len(timeline.moments(self.s.store))
            if action == "edit":
                picked = choose.sample(files, choose.randint(1, 3))
                self.edit(
                    f"Turn {turn}",
                    **{
                        f.replace(".", "_"): f"{turn} {choose.random()}\n" * 3
                        for f in picked
                    },
                )
            elif action == "delete" and present:
                self.run_line(f"/delete {choose.choice(present)}")
            elif action == "restore" and known:
                number = choose.choice(list(known))
                self.run_line(f"/restore {number}")
                now = {k: v for k, v in self.disk().items() if k in files}
                want = {k: v for k, v in known[number].items() if k in files}
                self.assertEqual(now, want, (seed, turn, number))
            elif action in ("undo", "redo", "rewind", "back"):
                line = {
                    "undo": "/undo",
                    "redo": "/redo",
                    "rewind": f"/rewind {choose.randint(1, 4)} files",
                    "back": "/rewind undo",
                }[action]
                try:
                    self.run_line(line)
                except ValueError:
                    pass  # Not possible at this moment, so nothing changed.
            found = timeline.moments(self.s.store)
            if len(found) > before:
                known[len(found)] = self.disk()
            if choose.random() < 0.1:
                self.reopen()
        found = [timeline.start(), *timeline.moments(self.s.store)]
        self.assertGreater(len(found), 25)
        for number, want in known.items():
            state = timeline.at(self.s.store, found[number]).files
            self.assertEqual(
                {k: v for k, v in state.items() if v is not None},
                {k: v for k, v in want.items() if k in state},
                (seed, number, found[number].title),
            )

    def test_lines_of_the_person_are_never_lost(self):
        """Without permission to replace them, every line they wrote is still there."""
        seed = int(os.environ.get("TIMELINE_SEED", "20261224"))
        choose = random.Random(seed)
        for name in ("a_txt", "b_txt"):
            self.edit("Start", **{name: "".join(f"line {n}\n" for n in range(12))})
        mine, went = [], 0

        def polite(question):
            return not question.startswith("Replace")

        with patch.object(app, "yes", side_effect=polite):
            for turn in range(50):
                path = self.root / choose.choice(["a.txt", "b.txt"])
                action = choose.choice(["edit", "edit", "mine", "undo", "redo", "go"])
                if not path.exists() and action in ("edit", "mine"):
                    continue  # Enough /undo took back its creation.
                if action == "mine":
                    lines = path.read_text().splitlines(True)
                    lines.insert(choose.randint(0, len(lines)), f"mine {turn}\n")
                    path.write_text("".join(lines))
                    self.s.reset()
                    mine.append((path, f"mine {turn}\n"))
                    continue
                if action == "edit":
                    lines = path.read_text().splitlines(True)
                    own = [n for n, x in enumerate(lines) if not x.startswith("mine")]
                    lines[choose.choice(own)] = f"new {turn}\n"
                    self.s.reset()
                    self.edit(
                        f"T{turn}", **{path.name.replace(".", "_"): "".join(lines)}
                    )
                    continue
                count = len(timeline.moments(self.s.store))
                number = choose.randint(2, count)
                line = {"undo": "/undo", "redo": "/redo", "go": f"/restore {number}"}
                if action == "undo" and count <= 3:
                    continue  # The first two moments made the files.
                before = self.disk()
                try:
                    out = self.run_line(line[action])
                    went += "✓ Restored" in out
                except ValueError:
                    self.assertEqual(self.disk(), before)
                for file, text in mine:
                    if file.exists():
                        self.assertIn(text, file.read_text(), (seed, turn, action))
        self.assertTrue(mine and went, seed)


if __name__ == "__main__":
    unittest.main()
