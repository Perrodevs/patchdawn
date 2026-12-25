"""A run may only stop what it started. Every program here belongs to this test."""

import errno
import os
import re
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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
        sent, real = [], owned._signal
        with (
            patch.object(
                owned, "_signal", side_effect=lambda *a: sent.append(a) or real(*a)
            ),
            patch.object(owned.os, "killpg") as group,
        ):
            family.stop()
        known = {one.pid for one in family.known.values()}
        self.assertTrue(sent)
        self.assertLessEqual({one.number for one, _ in sent}, family.known.keys())
        group.assert_not_called()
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
            patch.object(owned, "_signal") as sent,
            patch.object(owned.os, "killpg") as group,
        ):
            self.assertFalse(family.look())
            self.assertEqual(family.alive(), [])
            family.stop()
        sent.assert_not_called()
        group.assert_not_called()

    def test_the_system_refuses_a_signal_for_another_program(self):
        """The pid is right and the identity is not. Both programs are of this test."""
        proc = self.start()
        now = owned.look_up(proc.pid)
        other = owned.Program(
            now.pid, now.number, now.starter, now.group, now.version + 1
        )
        self.assertEqual(owned._signal(other, signal.SIGKILL), errno.ESRCH)
        self.assertIsNone(proc.poll())
        self.assertEqual(owned._signal(now, signal.SIGKILL), 0)
        self.assertEqual(proc.wait(5), -signal.SIGKILL)

    def test_a_program_that_loads_another_is_still_the_same(self):
        proc = self.start(
            "import os, sys; print('x', flush=True); "
            f"os.execv(sys.executable, [sys.executable, '-I', '-c', {WAIT!r}])"
        )
        family = owned.Family(proc)
        proc.stdout.readline()
        family.stop()
        self.assertEqual(proc.returncode, -signal.SIGKILL)

    def test_one_left_behind_by_a_program_that_ended_at_once(self):
        """Its parent is gone, and the first program ended and was not collected."""
        proc = self.start(
            "import os, time\n"
            "if os.fork() == 0:\n"
            "    if os.fork() == 0:\n"
            "        print(os.getpid(), flush=True); time.sleep(20)\n"
            "    os._exit(0)\n"
            "os.wait()\n"
        )
        with patch.object(owned.select, "kqueue", side_effect=OSError("too many")):
            family = owned.Family(proc)
        left = int(proc.stdout.readline())
        owned.wait(proc, 5)
        self.assertIsNone(proc.returncode)
        family.stop()
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(ended(left))

    def test_a_python_without_the_call_still_leaves_the_child_uncollected(self):
        """Python 3.12 on a Mac has no os.waitid."""
        proc = self.start("input()", stdin=subprocess.PIPE)
        if hasattr(os, "waitid"):
            self.addCleanup(setattr, os, "waitid", os.waitid)
            del os.waitid
        self.assertIs(owned._finished(proc.pid), False)
        self.assertFalse(owned.ended(proc))
        proc.stdin.write("\n")
        proc.stdin.close()
        owned.wait(proc, 5)
        self.assertIsNone(proc.returncode)
        self.assertIs(owned._finished(proc.pid), True)
        self.assertEqual(proc.wait(), 0)
        self.assertIsNone(owned._finished(proc.pid))

    def test_a_program_of_somebody_else_is_never_a_first_one(self):
        proc = self.start()
        with patch.object(owned.os, "getpid", return_value=os.getppid()):
            family = owned.Family(proc)
        self.assertEqual(family.known, {})
        # Its own child still ends, through its own object and nothing else.
        with (
            patch.object(owned, "_signal") as sent,
            patch.object(owned.os, "killpg") as group,
        ):
            family.stop()
        self.assertEqual(proc.returncode, -signal.SIGKILL)
        sent.assert_not_called()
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
                patch.object(owned, "_signal") as sent,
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


class Decision(unittest.TestCase):
    """What it would do, with an invented system. No program starts or ends here."""

    ME, FIRST, OTHER = 100, 911110, 911111

    def family(self, starter=ME):
        self.proc = Mock(pid=self.FIRST, returncode=None)
        self.proc.poll.return_value = 0
        self.there = {
            os.getpid(): owned.Program(os.getpid(), self.ME, 1, 1),
            self.FIRST: owned.Program(self.FIRST, 101, starter, self.FIRST),
        }
        for name, does in (
            ("look_up", self.there.get),
            (
                "_listed",
                lambda kind, pid: [
                    p
                    for p, one in self.there.items()
                    if kind == owned._GROUP and one.group == pid and p != os.getpid()
                ],
            ),
        ):
            self.enterContext(patch.object(owned, name, side_effect=does))
        self.enterContext(patch.object(owned.Family, "_watch"))
        self.sent = self.enterContext(patch.object(owned, "_signal", return_value=0))
        self.kill = self.enterContext(patch.object(owned.os, "kill"))
        self.group = self.enterContext(patch.object(owned.os, "killpg"))
        return owned.Family(self.proc)

    def add(self, pid, number, starter, group=FIRST):
        self.there[pid] = owned.Program(pid, number, starter, group)

    def quiet(self):
        for call in (self.sent, self.kill, self.group):
            call.assert_not_called()

    def test_a_first_program_that_is_not_ours_gets_nothing(self):
        family = self.family(starter=2)
        family.stop()
        self.assertEqual(family.known, {})
        self.quiet()

    def test_a_group_number_given_to_another_program(self):
        family = self.family()
        del self.there[self.FIRST]
        self.add(self.OTHER, 301, 300)
        self.assertFalse(family.look())
        family.stop()
        self.quiet()

    def test_a_group_counts_only_next_to_one_of_ours(self):
        family = self.family()
        self.add(self.OTHER, 301, 300)
        self.assertTrue(family.look())
        # The first one is gone. The one that was written down still proves the group.
        del self.there[self.FIRST]
        self.add(self.OTHER + 1, 303, 302)
        self.assertTrue(family.look())
        del self.there[self.OTHER], self.there[self.OTHER + 1]
        self.add(self.OTHER + 2, 305, 304)
        self.assertFalse(family.look())
        family.stop()
        self.quiet()

    def test_without_a_signal_that_checks_the_identity(self):
        """A pid alone is not a proof, so only the direct child ends."""
        with patch.object(owned, "_sender", return_value=None):
            one = owned.Program(self.OTHER, 301, 101, self.FIRST, 7)
            with patch.object(owned.os, "kill") as kill:
                self.assertEqual(owned._signal(one, signal.SIGKILL), errno.ENOTSUP)
                kill.assert_not_called()
        family = self.family()
        self.add(self.OTHER, 301, 101)
        family.look()
        self.sent.return_value = errno.ENOTSUP
        self.proc.poll.return_value = None
        family.stop()
        self.kill.assert_not_called()
        self.group.assert_not_called()
        self.proc.kill.assert_called_once_with()

    def test_each_one_is_looked_at_again_before_its_signal(self):
        family = self.family()
        self.add(self.OTHER, 301, 101)
        family.look()

        def given_away(one, number):
            # While the first signal is sent, the other pid changes its owner.
            self.add(self.OTHER, 999, 998, self.OTHER)
            return 0

        self.sent.side_effect = given_away
        family.stop()
        self.assertEqual({c.args[0].number for c in self.sent.call_args_list}, {101})


class Source(unittest.TestCase):
    def test_nothing_goes_through_the_programs_of_the_computer(self):
        """The search that closed other programs on 24 December must not come back."""
        search = re.compile(
            r"proc_listallpids|sandbox_check|\b(?:pkill|killall|pgrep)\b"
            r"|killpg\(|kill\((?:0|-1),"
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
