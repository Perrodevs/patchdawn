"""Go from a phrase in the help to an untitled chat in a real terminal."""

import os
import select
import subprocess
import sys
import time
import unittest

from tests.integration import test_start_menu as menus

CHATS = """
import io
from contextlib import redirect_stdout
from continuum_code.core import profiles
from continuum_code.core.app import Session

with redirect_stdout(io.StringIO()):
    s = Session(None, profile=profiles.Profile("Companion", "Companion"))
    for text in ("Quiero una receta de pizza", "Explícame los volcanes"):
        s.log("user", text, kind="request")
        s.log("assistant", "Listo.")
        s.save()
        s.command("/new")
"""


class FindChat(unittest.TestCase):
    setUp = menus.StartMenus.setUp
    open = menus.StartMenus.open
    close = menus.StartMenus.close
    window = menus.StartMenus.window

    def watch(self, screen, want):
        """The background may keep moving, so wait for text and not for silence."""
        limit, seen = time.monotonic() + 15, None
        while time.monotonic() < limit:
            if select.select([screen.fd], [], [], 0.05)[0]:
                data = os.read(screen.fd, 65536)
                screen.raw += data
                screen.feed(screen.decoder.decode(data))
            if want in screen.text():
                seen = seen or time.monotonic()
            if seen and time.monotonic() - seen > 0.2:
                return screen.text()
        self.fail(f"Missing {want!r} in:\n{screen.text()}")

    def story(self, size):
        env = {k: v for k, v in os.environ.items() if k != "CONTINUUM_HOME"}
        env.update(HOME=str(self.home), PYTHONPATH=str(menus.ROOT))
        subprocess.run([sys.executable, "-B", "-c", CHATS], env=env, check=True)
        screen = self.open(size, CONTINUUM_REDUCE_MOTION="1")
        self.watch(screen, "Project ›")
        for keys, want in (
            ("c\r", "Companion"),
            ("/help buscar chat de pizza", "› /chats pizza"),
            ("\r", "Enter to run"),
            ("\r", "Search › pizza"),
        ):
            os.write(screen.fd, keys.encode())
            shown = self.watch(screen, want)
        self.assertIn("› #1 ", shown)
        self.assertNotIn("volcanes", shown)
        os.write(screen.fd, b"\r")
        self.assertIn("#1", self.watch(screen, "This chat has no name"))
        os.write(screen.fd, b"/chats dinosaurio\r")
        shown = self.watch(screen, "› Clear the search")
        self.assertIn("Companion", shown)
        os.write(screen.fd, b"\r")
        self.assertIn("#2 ", self.watch(screen, "› #"))
        os.write(screen.fd, b"\x1b")
        self.watch(screen, "#1 /rename")

    def test_wide_window(self):
        self.story((96, 28))

    def test_narrow_window(self):
        self.story((46, 20))


if __name__ == "__main__":
    unittest.main()
