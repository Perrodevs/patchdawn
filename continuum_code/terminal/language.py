"""Localize the display, never user content, model instructions or stored records."""

import os
import plistlib
import re
import stat
import sys
import tempfile
from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from xml.parsers.expat import ExpatError

from continuum_code.memory.session_schema import home, location

FILE = "language"
NAMES = {"en": "English", "es": "Español"}


def _private(info):
    return info.st_uid == os.getuid() and not info.st_mode & 0o077


@lru_cache(maxsize=4)
def _choice(folder, filename=FILE, choices=tuple(NAMES)):
    # Do not create a data directory just to show the picker or help.
    try:
        info = folder.lstat()
        if not (stat.S_ISDIR(info.st_mode) and _private(info)):
            return None
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        path = folder / filename
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if stat.S_ISREG(info.st_mode) and _private(info) and info.st_nlink == 1:
                return {(code + "\n").encode("ascii"): code for code in choices}.get(
                    stream.read(32)
                )
    except OSError:
        return None
    return None


@lru_cache(maxsize=2)
def _apple_language(folder):
    path = folder / "Library/Preferences/.GlobalPreferences.plist"
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return ""
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as stream:
            data = stream.read(2**20 + 1)
        if len(data) <= 2**20:
            value = plistlib.loads(data)["AppleLanguages"]
            if isinstance(value, list) and value and isinstance(value[0], str):
                return value[0]
    except (
        OSError,
        ValueError,
        ExpatError,
        plistlib.InvalidFileException,
        KeyError,
        TypeError,
        RecursionError,
        OverflowError,
    ):
        pass
    return ""


def current():
    saved = _choice(location())
    if saved:
        return saved
    locale = next(
        (
            v
            for k in ("LC_ALL", "LC_MESSAGES", "LANG")
            if (v := os.getenv(k, "").strip())
        ),
        "",
    )
    if not locale and sys.platform == "darwin":
        locale = _apple_language(Path.home())
    code = (
        locale.lower()
        .split(".", 1)[0]
        .split("@", 1)[0]
        .replace("_", "-")
        .split("-", 1)[0]
    )
    return code if code in NAMES else "en"


def t(english, /, **fields):
    """Interpolate only trusted templates. Never format names supplied by users."""
    template = english
    if current() == "es":
        from continuum_code.locales.es import MESSAGES

        template = MESSAGES.get(english, english)
    return template.format(**fields) if fields else template


def plain(english, /, **fields):
    """The same text without translation, for copies that a person saves."""
    return english.format(**fields) if fields else english


def saved(text, templates):
    """Translate a text that was saved in English after its fields were filled."""
    for template in templates:
        pattern = re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>.+)", re.escape(template))
        if match := re.fullmatch(pattern, text):
            return t(template, **match.groupdict())
    return t(text)


def plural(count, one, many, /, **fields):
    return t(one if count == 1 else many, count=count, **fields)


def save(code):
    """One per-user choice, independent of settings export, profiles and projects."""
    if code not in (*NAMES, "auto"):
        raise ValueError(t("Use /language en, /language es or /language auto."))
    _save_choice(FILE, code, t("Unsafe language file. Nothing changed."))


def _save_choice(filename, code, warning):
    """Write only a validated interface choice to a private sidecar."""
    try:
        folder = home()
    except ValueError as exc:
        raise ValueError(t(str(exc))) from exc
    path = folder / filename
    if os.path.lexists(path):
        info = path.lstat()
        if not (_private(info) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
            raise ValueError(warning)
    if code == "auto":
        with suppress(FileNotFoundError):
            path.unlink()
    else:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            source = Path(tmp) / FILE
            source.write_bytes((code + "\n").encode("ascii"))
            source.chmod(0o600)
            os.replace(source, path)
    _choice.cache_clear()


def command(value=""):
    from continuum_code.terminal import console_view

    code = value.strip().casefold()
    if not code:
        print("  " + t("Language · {name}", name=NAMES[current()]))
        print("  1 English   2 Español   3 " + t("Automatic"))
        choice = (
            console_view.ask(t("  Language [Enter to cancel] › ")).strip().casefold()
        )
        if not choice:
            return
        code = {"1": "en", "2": "es", "3": "auto"}.get(choice, choice)
    save(code)
    print("  ✓ " + t("Language · {name}", name=NAMES[current()]))
