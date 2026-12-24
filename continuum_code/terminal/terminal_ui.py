"""Interactive session display for PatchDawn."""

import os
import shutil
import sys
import textwrap
import unicodedata

VERSION = "6.4.0"
LOGO = (
    "██████▄  ▄███▄  ████████  ▄█████ ██   ██ ██████▄   ▄███▄  ██     ██ ██▄  ██",
    "██   ██ ██▀ ▀██    ██    ██▀     ██   ██ ██   ▀██ ██▀ ▀██ ██  ▄  ██ ███▄ ██",
    "██████▀ ███████    ██    ██      ███████ ██    ██ ███████ ██ ███ ██ ██▀█▄██",
    "██      ██   ██    ██    ██▄     ██   ██ ██   ▄██ ██   ██ ███▀ ▀███ ██ ▀███",
    "██      ██   ██    ██     ▀█████ ██   ██ ██████▀  ██   ██ ██▀   ▀██ ██  ▀██",
)
SMALL_LOGO = (
    "█▀█ ▄▀▄ ▀█▀ █▀▀ █ █ █▀▄ ▄▀▄ █   █ █▄ █",
    "█▀▀ █▀█  █  █   █▀█ █ █ █▀█ █ █ █ █ ▀█",
    "▀   ▀ ▀  ▀  ▀▀▀ ▀ ▀ ▀▀  ▀ ▀ ▀▄▀▄▀ ▀  ▀",
)
LILAC, BLUE, MUTED = 183, 117, 103


def fit(value, width):
    """Keep paths on one terminal line, including wide characters."""
    if width < 1:
        return ""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    cells = 0
    for index, char in enumerate(text):
        cells += 2 if unicodedata.east_asian_width(char) in "WF" else 1
        if cells > width:
            return text[: max(0, index - 1)] + "…"
    return text


class Terminal:
    def __init__(self):
        size = shutil.get_terminal_size()
        self.columns = size.columns
        self.width = max(1, min(120, size.columns - 2))
        self.height = size.lines
        self.color = (
            sys.stdout.isatty()
            and os.getenv("TERM") != "dumb"
            and not os.getenv("NO_COLOR")
        )

    def ink(self, text, color):
        from continuum_code.terminal.console_view import paint

        return paint(text, f"38;5;{color}") if self.color else text

    def rule(self, left, right=""):
        if self.width < len(left) + 3:
            return self.ink(fit(left, self.width), LILAC)
        if len(left) + len(right) + 8 > self.width:
            right = ""
        left = fit(left, self.width)
        line = "─" * max(0, self.width - len(left) - len(right) - 2)
        return (
            self.ink(left, LILAC) + self.ink(f" {line} ", MUTED) + self.ink(right, BLUE)
        )

    def banner(self):
        logo = LOGO if self.height >= 20 and self.width >= len(LOGO[0]) else SMALL_LOGO
        if self.width < len(logo[0]) or self.height < 13:
            logo = ("∞ PATCHDAWN",)
        from continuum_code.terminal.console_view import current

        if current() and current().options["ascii"]:
            logo = tuple(line.translate(str.maketrans("█▄▀∞", "#%*~")) for line in logo)
        for row, color in zip(logo, (183, 147, 111, 117, 159)):
            print(
                " " * max(0, (self.columns - len(row)) // 2)
                + self.ink(fit(row, self.width), color)
            )
        print()
        return len(logo) + 1

    def picker(self, cwd, favorite=None, note=""):
        rows = self.banner() + 1
        print(self.rule("∞  PatchDawn", VERSION))
        for key, label in [
            ("Enter", favorite.name if favorite else None),
            (
                "F" if favorite else "Enter",
                "Choose project in Finder" if self.width >= 36 else "Open Finder",
            ),
            ("2", f"Use {cwd.name}" if cwd else None),
            ("q", "Quit"),
        ]:
            if label:
                rows += 1
                print(
                    "  "
                    + self.ink(f"[{key}]".ljust(9), BLUE)
                    + fit(label, self.width - 11)
                )
        rows += self.note(note)
        return rows

    def note(self, text):
        """Explain the last answer above the prompt, in at most three lines."""
        lines = textwrap.wrap(text, max(10, self.width - 4))[:3]
        for line in lines:
            print("  " + line)
        return len(lines)

    def welcome(self, session, *, banner=True):
        from continuum_code.terminal.console_view import (
            CLEAR,
            GRAY,
            PURPLE,
            active,
            emit,
            paint,
        )

        if active():
            emit(CLEAR)
            rows = self.banner() if banner and self.height >= 25 else 0
            print(
                "  "
                + paint("∞", PURPLE)
                + "  "
                + paint("PatchDawn", "1")
                + paint("  (" + VERSION + ")", GRAY)
            )
            print("     " + paint(fit(session.root, self.width - 6), GRAY))
            print("     " + paint(fit(str(session.model), self.width - 6), "38;5;223"))
            print("  Permissions · " + paint(session.mode, PURPLE))
            return rows + 4
        self.simple_welcome(session)

    def simple_welcome(self, session):
        print()
        self.banner()
        print(
            self.rule(
                "∞  PatchDawn",
                getattr(session.model, "provider", "LM Studio") + " · " + VERSION,
            )
        )
        count = len(session.files)
        files = "1 text file" if count == 1 else f"{count} text files"
        for label, value in (
            ("Project", session.root.name),
            ("Model", session.model),
            ("Contents", files),
        ):
            print("  " + self.ink(label.ljust(11), BLUE) + fit(value, self.width - 13))
        print()
        hints = [
            ("/project", "Switch folder"),
            ("/setup", "Set up model"),
            ("/doctor", "Check connection"),
            ("/skills", "Show skills"),
            ("/workspace", "Editing mode"),
            ("/help", "Show commands"),
            ("/mcp", "Local tools"),
            ("/plugins", "Project plugins"),
            ("/team", "Coordinate agents"),
            ("/agents", "Local subagents"),
            ("/test", "Test in a copy"),
            ("/review", "Second opinion"),
            ("/parallel", "Parallel editing"),
            ("/status", "Session and proposals"),
        ]
        if self.height < 15:
            print("  " + self.ink(fit("/help   Show commands", self.width - 2), LILAC))
            return
        columns = 2 if self.width >= 68 else 1
        for i in range(0, len(hints), columns):
            print(
                "".join(
                    "  "
                    + self.ink(cmd.ljust(11), LILAC)
                    + fit(label, self.width // columns - 13).ljust(
                        self.width // columns - 13
                    )
                    for cmd, label in hints[i : i + columns]
                ).rstrip()
            )

    def modes(self, note=""):
        print()
        for label in (
            "1  Isolated · review before applying   [Enter]",
            "2  Local · authorize direct edits",
            "3  Plan · read-only",
        ):
            print("  " + fit(label, self.width))
        self.note(note)

    def workspace(self, heading=None, note=""):
        """Ask for the mode. With a heading the menu owns the startup screen."""
        from continuum_code.terminal.console_view import StartMenu, active, ask

        if active() and heading:

            def draw():
                heading()
                # The size may have changed since this object was created.
                Terminal().modes(note)

            return StartMenu(draw, "  Mode › ").ask().strip().lower()
        if active():
            self.modes(note)
            return ask("  Mode › ").strip().lower()
        print(
            "\n"
            + self.rule(
                "◇ Workspace", "/workspace to switch · /permissions for approvals"
            )
        )
        for key, label in [
            ("1", "Isolated  · Review with /diff and confirm with /apply  [Enter]"),
            ("2", "Local     · Create and edit files directly in your folder"),
            ("3", "Plan      · Read-only"),
        ]:
            print("  " + self.ink(f"[{key}] ", BLUE) + fit(label, self.width - 6))
        self.note(note)
        return input("  Mode › ").strip().lower()

    def prompt(self, mode, percent=0):
        left = "◇ " + (
            "local · direct" if mode == "direct" and self.width >= 48 else mode
        )
        meter = f"Context ~{percent}%"
        if self.width >= 70:
            filled = percent // 10
            meter = (
                " / commands · Tab to complete  "
                + "▪" * filled
                + "▫" * (10 - filled)
                + " "
                + meter
            )
        if self.width < len(left) + len(meter) + 8:
            meter = f"~{percent}%"
        print("\n" + self.rule(left, meter))
        # Let readline measure the editable prompt without escape sequences.
        return input("  ❯ ").strip()
