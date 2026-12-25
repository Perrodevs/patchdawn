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
from string import Formatter
from xml.parsers.expat import ExpatError

from continuum_code.memory.session_schema import home, location

FILE = "language"
# What a person has to write in place of each word of a syntax line.
WORDS = {
    "ARGUMENTS": "DATOS",
    "CALLS": "CONSULTAS",
    "COMMAND": "COMANDO",
    "DECISION": "DECISIÓN",
    "FILE": "ARCHIVO",
    "FOLDER": "CARPETA",
    "HOURS": "HORAS",
    "IMAGE": "IMAGEN",
    "MINUTES": "MINUTOS",
    "MODEL": "MODELO",
    "NAME": "NOMBRE",
    "NUMBER": "NÚMERO",
    "OBJECTIVE": "OBJETIVO",
    "PART": "PARTE",
    "PATH": "RUTA",
    "QUESTION": "PREGUNTA",
    "STEP": "PASO",
    "SYMBOL": "SÍMBOLO",
    "TASK": "TAREA",
    "TEXT": "TEXTO",
    "[file]": "[archivo]",
    "[folder]": "[carpeta]",
    "[page]": "[página]",
}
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


@lru_cache(maxsize=1)
def _errors():
    """Every template with fields, the most specific first."""
    from continuum_code.locales.es_errors import ERRORS

    found = []
    for english in ERRORS:
        pieces = [piece for piece, *_ in Formatter().parse(english)]
        if len(pieces) > 1 or "{" in english:
            pattern = re.sub(r"\\\{(\d+)\\\}", r"(?P<f\1>.*)", re.escape(english))
            # Two fields together · the first one is a sentence, or nothing.
            pattern = re.sub(r"\.\*\)(?=\(\?P)", r"(?:.*\\. )?)", pattern)
            size = sum(map(len, pieces))
            found.append((size, [p for p in pieces if p.strip()], pattern, english))
    return sorted(found, key=lambda one: -one[0])


def said(text, depth=2):
    """Show an error or a saved reason in the chosen language.

    The program keeps these texts in English, because the AI reads some of them
    and saved results compare them. Only call this for a text about to be shown.
    """
    text = str(text)
    if current() != "es" or not text.strip() or len(text) > 2000:
        return text
    if text != text.strip():
        inner = text.strip()
        return text.replace(inner, said(inner, depth))
    from continuum_code.locales.es import MESSAGES
    from continuum_code.locales.es_errors import ERRORS

    if exact := ERRORS.get(text) or MESSAGES.get(text):
        return exact
    if not depth:
        return text
    if "\n" not in text and re.match(r"Use /|/[a-z]+ [a-zA-Z\[]", text):
        # The forms of a command, such as "Use /a FILE or /b."
        shown = re.sub(r",? or (?=/)", " o ", re.sub(r"^Use", "Usa", text))
        words = re.compile(r"\b[A-Z]{2,}\b|\[(?:page|file|folder)\]")
        return words.sub(lambda word: WORDS.get(word[0], word[0]), shown)
    for _, pieces, pattern, english in _errors():
        if all(piece in text for piece in pieces) and (
            match := re.fullmatch(pattern, text, re.DOTALL)
        ):
            values = {k[1:]: said(v, depth - 1) for k, v in match.groupdict().items()}
            return re.sub(
                r"\{(\d+)\}",
                lambda field, values=values: values[field[1]],
                ERRORS[english],
            )
    if " · " in text:
        return " · ".join(said(part, depth - 1) for part in text.split(" · "))
    return text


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
