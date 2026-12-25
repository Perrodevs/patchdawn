"""What somebody does to a file in the last moment, after the new text is ready."""

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.workspace import placing


class LastLook(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / "a.txt"
        self.file.write_text("old\n")
        self.file.chmod(0o644)
        self.directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.directory)

    def another_file(self):
        other = self.root / "other"
        other.write_text("old\n")
        other.chmod(0o644)
        os.replace(other, self.file)

    def replace(self, meanwhile):
        placing.replace(
            self.directory, "a.txt", "old\n", "new\n", meanwhile, placing.Trace()
        )

    def remove(self, meanwhile):
        class Trace(placing.Trace):
            def taken(trace):
                meanwhile()

        placing.remove(self.directory, "a.txt", "old\n", Trace())

    def both_ways(self):
        """With the swap of the system and on a disk that cannot do it."""
        for swap in (placing.exchange, lambda *_: False):
            with patch.object(placing, "exchange", swap), self.subTest(swap=swap):
                yield

    def only_theirs(self):
        self.assertEqual([p.name for p in self.root.iterdir()], ["a.txt"])

    def test_an_expected_change_leaves_nothing_behind(self):
        for _ in self.both_ways():
            self.file.write_text("old\n")
            self.replace(lambda: None)
            self.assertEqual(self.file.read_text(), "new\n")
            self.only_theirs()

    def test_another_text_goes_back_at_once(self):
        for _ in self.both_ways():
            self.file.write_text("old\n")
            with self.assertRaisesRegex(ValueError, "at the last moment"):
                self.replace(lambda: self.file.write_text("mine\n"))
            self.assertEqual(self.file.read_text(), "mine\n")
            self.only_theirs()

    def test_another_file_with_the_same_text_is_kept(self):
        for _ in self.both_ways():
            self.file.write_text("old\n")
            seen = []

            def meanwhile(seen=seen):
                self.another_file()
                seen.append(self.file.stat().st_ino)

            with self.assertRaisesRegex(ValueError, "at the last moment"):
                self.replace(meanwhile)
            self.assertEqual(self.file.stat().st_ino, seen[0])
            self.only_theirs()

    def test_new_permissions_are_kept(self):
        for _ in self.both_ways():
            self.file.write_text("old\n")
            self.file.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "at the last moment"):
                self.replace(lambda: self.file.chmod(0o600))
            self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
            self.only_theirs()

    def test_a_file_that_changes_while_it_is_removed_goes_back(self):
        def write():
            next(self.root.glob(".continuum-*")).write_text("mine\n")

        with self.assertRaisesRegex(ValueError, "at the last moment"):
            self.remove(write)
        self.assertEqual(self.file.read_text(), "mine\n")
        self.only_theirs()


if __name__ == "__main__":
    unittest.main()
