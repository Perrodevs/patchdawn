"""A run may only stop what it started. Every program here belongs to this test."""

import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.execution import owned

ROOT = Path(__file__).resolve().parents[2]
WAIT = "import time; time.sleep(20)"
# One child stays, one leaves the group, and one also loses its parent.
TREE = """
import os, subprocess, sys, time
stay = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(20)"])
away = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(20)"],
                        start_new_session=True)
quiet, tell = os.pipe()
if os.fork() == 0:
    os.setsid()
    if os.fork() == 0:
        os.write(tell, str(os.getpid()).encode())
        time.sleep(20)
    os._exit(0)
os.wait()
print(stay.pid, away.pid, os.read(quiet, 20).decode(), flush=True)
time.sleep(20)
"""


def there(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def ended(pid):
    """A stopped program may take a moment to disappear."""
    for _ in range(100):
        if not there(pid):
            return True
        time.sleep(0.02)
    return False


@unittest.skipUnless(sys.platform == "darwin", "Linux uses a private process space.")
class Owned(unittest.TestCase):
    def start(self, code=WAIT, **options):
        proc = subprocess.Popen(
            [sys.executable, "-I", "-c", code],
            stdout=subprocess.PIPE,
            text=True,
            **{"start_new_session": True, **options},
        )
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def test_everything_it_started_ends_and_nothing_else(self):
        beside, neighbour = self.start(), self.start(start_new_session=False)
        proc = self.start(TREE)
        family = owned.Family(proc)
        started = [int(pid) for pid in proc.stdout.readline().split()]
        self.assertEqual(len(started), 3)
        family.stop()
        self.assertIsNotNone(proc.returncode)
        for pid in started:
            self.assertTrue(ended(pid), pid)
        self.assertIsNone(beside.poll())
        self.assertIsNone(neighbour.poll())
        self.assertTrue({p.pid for p in family.known.values()} >= {*started, proc.pid})

    def test_two_runs_do_not_touch_each_other(self):
        first, second = self.start(TREE), self.start(TREE)
        one, two = owned.Family(first), owned.Family(second)
        self.addCleanup(two.stop)
        first.stdout.readline()
        kept = [int(pid) for pid in second.stdout.readline().split()]
        one.stop()
        self.assertTrue(all(map(there, [*kept, second.pid])))
        self.assertFalse(one.known.keys() & two.known.keys())

    def test_only_recorded_programs_get_a_signal(self):
        proc = self.start(TREE)
        family = owned.Family(proc)
        proc.stdout.readline()
        sent, real = [], os.kill
        with patch.object(
            owned.os, "kill", side_effect=lambda *a: sent.append(a) or real(*a)
        ):
            family.stop()
        known = {one.pid for one in family.known.values()}
        self.assertTrue(sent)
        self.assertLessEqual({pid for pid, _ in sent}, known)
        self.assertNotIn(os.getpid(), known)
        self.assertNotIn(os.getppid(), known)

    def test_a_reused_number_is_another_program(self):
        proc, stranger = self.start(), self.start()
        family = owned.Family(proc)
        family.stop()
        # As if the system had given the old number to a program of somebody else.
        now = owned.look_up(stranger.pid)
        reused = owned.Program(proc.pid, now.number, now.starter, proc.pid)
        with (
            patch.object(owned, "look_up", return_value=reused),
            patch.object(owned, "_listed", return_value=[proc.pid]),
            patch.object(owned.os, "kill") as kill,
            patch.object(owned.os, "killpg") as group,
        ):
            self.assertFalse(family.look())
            self.assertEqual(family.alive(), [])
            family.stop()
        kill.assert_not_called()
        group.assert_not_called()

    def test_a_program_of_somebody_else_is_never_a_first_one(self):
        proc = self.start()
        with patch.object(owned.os, "getpid", return_value=os.getppid()):
            family = owned.Family(proc)
        self.assertEqual(family.known, {})
        # Its own child still ends, by the number that nobody else can have yet.
        family.stop()
        self.assertIsNotNone(proc.returncode)
        with patch.object(owned.os, "killpg") as group:
            family.stop()
        group.assert_not_called()

    def test_it_only_asks_about_its_own_groups_and_children(self):
        proc = self.start(TREE)
        asked, (ask, find) = [], owned._system()

        def noted(kind, number, *rest):
            asked.append((kind, number))
            return find(kind, number, *rest)

        with patch.object(owned, "_system", return_value=(ask, noted)):
            family = owned.Family(proc)
            proc.stdout.readline()
            family.stop()
        known = {one.pid for one in family.known.values()}
        self.assertLessEqual({kind for kind, _ in asked}, {2, 6})
        self.assertLessEqual({number for _, number in asked}, known)

    def test_without_notices_the_group_and_the_children_still_end(self):
        proc = self.start(TREE)
        with patch.object(owned.select, "kqueue", side_effect=OSError("too many")):
            family = owned.Family(proc)
        stay, away, alone = map(int, proc.stdout.readline().split())
        self.addCleanup(lambda: there(alone) and os.kill(alone, 9))
        family.stop()
        self.assertTrue(ended(stay) and ended(away))
        # Nobody wrote down the one that left its parent, so it was not touched.
        self.assertTrue(there(alone))

    def test_what_the_system_starts_never_counts_even_in_the_same_group(self):
        # As if the number of the group were given to somebody else. Nothing is sent.
        proc = self.start()
        family = owned.Family(proc)
        real, listed = owned.look_up, owned._listed
        for starter, counts in ((1, False), (family.first - 1, False), (2**62, True)):
            other = owned.Program(999_999, 2**63, starter, proc.pid)
            with (
                patch.object(
                    owned,
                    "look_up",
                    lambda pid, other=other: other if pid == 999_999 else real(pid),
                ),
                patch.object(
                    owned,
                    "_listed",
                    lambda kind, pid: (
                        [999_999]
                        if (kind, pid) == (owned._GROUP, proc.pid)
                        else listed(kind, pid)
                    ),
                ),
                patch.object(owned.os, "kill") as sent,
            ):
                family.look()
            self.assertEqual(other.number in family.known, counts, starter)
            family.known.pop(other.number, None)
            sent.assert_not_called()
        family.stop()
        self.assertTrue(ended(proc.pid))

    def test_a_program_that_ended_by_itself(self):
        proc = self.start("pass")
        family = owned.Family(proc)
        proc.wait()
        family.stop()
        family.stop()
        self.assertEqual(proc.returncode, 0)


class Source(unittest.TestCase):
    def test_nothing_goes_through_the_programs_of_the_computer(self):
        """The search that closed other programs on 24 December must not come back."""
        search = re.compile(
            r"proc_listallpids|sandbox_check|\b(?:pkill|killall|pgrep)\b"
            r"|kill(?:pg)?\((?:0|-1),"
        )
        # Some files list names to describe the computer. Those never stop anything.
        names, stops = re.compile(r'"/bin/ps"'), re.compile(r"\bkill|\bsignal\.")
        found = []
        for path in sorted((ROOT / "continuum_code").rglob("*.py")):
            text = path.read_text()
            if search.search(text) or names.search(text) and stops.search(text):
                found.append(path.name)
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
