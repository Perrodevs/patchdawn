"""Interactive session display for PatchDawn."""

import os
import shutil
import sys
import textwrap
import unicodedata

from continuum_code.terminal import accessibility, experience
from continuum_code.terminal import banner as wordmark
from continuum_code.terminal.language import plural, t
from continuum_code.worlds.engine.singularity import _ink, depth, ink, rgb

LOGO, SMALL_LOGO = wordmark.LOGO, wordmark.SMALL_LOGO
VERSION = "12.6.0"
# tools/version.py writes both from CHANGELOG.md.
HIGHLIGHTS = (
    "Save your own reviewers with /agents new.",
    "Get a review offer after /diff FILE with /away watch.",
    "Try the forms of a local page with /web tour.",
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


def message_hint(width):
    if hint := experience.hint():
        return fit(hint, width)
    for text in (
        t("Type a message, or what to do like change the theme   |   /help"),
        t("Type a message or / for commands   |   /chats   /help"),
        t("Type a message   /chats   /help   / commands"),
        t("Type a message   /chats   /help"),
        t("Type a message   /chats"),
    ):
        if len(text) <= width:
            return text
    return fit(t("Type a message"), width)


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
            and not accessibility.reader()
        )

    def ink(self, text, color):
        from continuum_code.terminal.console_view import paint

        return paint(text, f"38;5;{color}") if self.color else text

    def rule(self, left, right=""):
        if accessibility.reader():
            return ". ".join(filter(None, (left, right)))
        if self.width < len(left) + 3:
            return self.ink(fit(left, self.width), LILAC)
        if len(left) + len(right) + 8 > self.width:
            right = ""
        left = fit(left, self.width)
        line = "─" * max(0, self.width - len(left) - len(right) - 2)
        return (
            self.ink(left, LILAC) + self.ink(f" {line} ", MUTED) + self.ink(right, BLUE)
        )

    def banner(self, options=None):
        from continuum_code.terminal.console_view import current
        from continuum_code.terminal.preferences import global_options

        if accessibility.reader():
            return 0
        if options is None:
            ui = current()
            options = ui.options if ui else global_options()
        mode = depth(options.get("color", "auto")) if self.color else "mono"
        lines = wordmark.render(self.width, self.height, options)
        for row, color in lines:
            if accessibility.light():
                # The start screens use the terminal's own background.
                prefix = _ink(accessibility.middle(rgb(color)), mode)
            else:
                prefix = ink(rgb(color), mode)
            print(
                " " * max(0, (self.columns - len(row)) // 2)
                + prefix
                + fit(row, self.width)
                + ("\033[0m" if prefix else "")
            )
        print()
        return len(lines) + 1

    def release_letter(self, available, noted=False):
        """Show local release highlights without taking a key or a menu row."""
        if accessibility.reader():
            # Do not read the letter again after a wrong answer.
            return (
                []
                if noted
                else [t("New in {version}.", version=VERSION), *map(t, HIGHLIGHTS), ""]
            )
        if available < 1:
            return []
        width = min(self.width, 72)
        indent = " " * ((self.columns - width) // 2)
        title = t(" What's new in {version} ", version=VERSION)
        inner = width - 6
        body = []
        if inner >= 32:
            for paragraph in HIGHLIGHTS:
                lines = textwrap.wrap(t(paragraph), inner)
                # Keep each highlight whole, plus the frame, greeting and signature.
                if len(body) + len(lines) + 4 > available:
                    break
                body.extend(lines)
        if not body:
            summary = (
                t("New · C for chat, then /chats")
                if width >= 32
                else t("New · C for chat")
            )
            return [self.ink(fit(summary, self.width), LILAC)]

        def border(text):
            return self.ink(text, MUTED)

        def line(text="", color=None):
            side = border("│")
            padded = "  " + text.ljust(inner) + "  "
            return side + (self.ink(padded, color) if color else padded) + side

        space = available - len(body) - 4
        rows = [
            border("╭─")
            + self.ink(title, LILAC)
            + border("─" * (width - len(title) - 3) + "╮"),
            line(t("Hello there,"), BLUE),
        ]
        if space >= 2:
            rows.append(line())
        rows.extend(line(text) for text in body)
        if space >= 3:
            rows.append(line())
        rows.append(line(t("— The PatchDawn team").rjust(inner), BLUE))
        rows.append(border("╰" + "─" * (width - 2) + "╯"))
        return [indent + row for row in rows] + ([""] if space else [])

    def picker(self, cwd, favorite=None, note=""):
        short = self.width < 48
        work = t("Code in ") if short else t("Work on code in ")
        options = [
            (
                "C",
                t("Chat, study or research")
                + ("" if short else t(" · no folder needed")),
            ),
            ("Enter", work + favorite.name if favorite else None),
            (
                "F" if favorite else "Enter",
                (
                    t("Choose a folder")
                    if short
                    else t("Work on code · choose a folder")
                ),
            ),
            ("2", work + cwd.name if cwd else None),
            ("P", t("Change how the AI behaves")),
            ("q", t("Quit")),
        ]
        rows = self.banner()
        notes = self.note_lines(note)
        # Reserve the version rule, visible actions, feedback and input prompt.
        available = (
            self.height
            - rows
            - sum(bool(label) for _, label in options)
            - len(notes)
            - 2
        )
        letter = self.release_letter(available, bool(notes))
        for line in letter:
            print(line)
        rows += len(letter) + 1
        reader = accessibility.reader()
        print(
            self.rule(
                "PatchDawn" if reader else "∞  PatchDawn",
                VERSION if reader else "LOCAL   /   " + VERSION,
            )
        )
        visible = [(key, label) for key, label in options if label]
        for i, (key, label) in enumerate(visible):
            rows += 1
            marker = "┌" if not i else "└" if i == len(visible) - 1 else "│"
            accent = LILAC if key == "Enter" else MUTED if key == "q" else BLUE
            lead = "  " if short or reader else self.ink(f"  {marker}  ", accent)
            keys = self.ink(f"[{key}]".ljust(9), accent)
            caption = fit(label, self.width - (11 if short or reader else 14))
            print(
                lead + keys + (self.ink(caption, accent) if key == "Enter" else caption)
            )
        for line in notes:
            print("  " + line)
        return rows + len(notes)

    def note_lines(self, text):
        return textwrap.wrap(text, max(10, self.width - 4))[:3]

    def note(self, text):
        """Explain the last answer above the prompt, in at most three lines."""
        lines = self.note_lines(text)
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
            print(t("  Permissions · ") + paint(t(session.mode), PURPLE))
            if getattr(session, "profile", None):
                label = (
                    t("  AI profile · ") if experience.current() else t("  Profile · ")
                )
                print(label + paint(session.profile.name, PURPLE))
            return rows + 4
        self.simple_welcome(session)

    def simple_welcome(self, session):
        print()
        prefs = getattr(session, "preferences", None)
        self.banner(prefs.options if prefs else None)
        print(
            self.rule(
                "∞  PatchDawn",
                getattr(session.model, "provider", "LM Studio") + " · " + VERSION,
            )
        )
        count = len(session.files)
        files = plural(count, "1 text file", "{count} text files")
        for label, value in (
            (t("Project"), session.root.name),
            (t("Model"), session.model),
            (t("Contents"), files),
        ):
            print("  " + self.ink(label.ljust(11), BLUE) + fit(value, self.width - 13))
        print()
        hints = [
            ("/chats", t("Open saved chats")),
            ("/history", t("Read this chat")),
            ("/project", t("Switch folder")),
            ("/setup", t("Choose your AI")),
            ("/doctor", t("Check it all")),
            ("/profile", t("How the AI acts")),
            ("/theme", t("Choose background")),
            ("/help", t("First steps")),
            ("/help all", t("All commands")),
        ]
        if getattr(getattr(session, "profile", None), "chat", False):
            hints = [
                ("/profile", t("How the AI acts")),
                ("/chats", t("Open saved chats")),
                ("/doctor", t("Check it all")),
                ("/help", t("First steps")),
            ]
        if experience.current():
            hints = experience.shortcuts(session)
            for line in self.note_lines(experience.intro(session)):
                print("  " + fit(line, self.width - 2))
        if self.height < 15:
            print(
                "  " + self.ink(fit(t("/help   Show commands"), self.width - 2), LILAC)
            )
            return
        columns = 2 if self.width >= 68 and not accessibility.reader() else 1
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
            t("1  I review each change first · Isolated   [Enter]"),
            t("2  The AI writes in my folder · Local"),
            t("3  Only read, change nothing · Plan"),
        ):
            print("  " + fit(label, self.width))
        self.note(note)

    def workspace(self, heading=None, note=""):
        """Ask for the mode. With a heading the menu owns the startup screen."""
        from continuum_code.terminal.console_view import (
            StartMenu,
            active,
            ask,
            line_input,
        )

        if active() and heading:

            def draw():
                heading()
                # The size may have changed since this object was created.
                Terminal().modes(note)

            return StartMenu(draw, t("  Mode › ")).ask().strip().lower()
        if active():
            self.modes(note)
            return ask(t("  Mode › ")).strip().lower()
        print(
            "\n"
            + self.rule(
                t("◇ How should the AI work?"), t("/workspace changes it later")
            )
        )
        for key, label in [
            ("1", t("I review each change first · Isolated  [Enter]")),
            ("2", t("The AI writes in my folder · Local")),
            ("3", t("Only read, change nothing · Plan")),
        ]:
            print("  " + self.ink(f"[{key}] ", BLUE) + fit(label, self.width - 6))
        self.note(note)
        return line_input(t("  Mode › ")).strip().lower()

    def prompt(self, mode, percent=0):
        from continuum_code.terminal.console_view import line_input

        left = "◇ " + (
            t("local · direct") if mode == "direct" and self.width >= 48 else t(mode)
        )
        meter = t("Context ~{percent}%", percent=percent)
        if self.width >= 70 and not accessibility.reader():
            filled = percent // 10
            meter = (
                t(" / commands · /chats  ")
                + "▪" * filled
                + "▫" * (10 - filled)
                + " "
                + meter
            )
        if self.width < len(left) + len(meter) + 8:
            meter = f"~{percent}%"
        print("\n" + self.rule(left, meter))
        # Let readline measure the editable prompt without escape sequences.
        return line_input(
            t("  Message: ") if accessibility.reader() else "  ❯ "
        ).strip()
