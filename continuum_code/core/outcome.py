"""What really happened to the files of one request.

Nothing here reads what the model says it did as proof. The result comes from the
journal of writes, the pending proposal and the bytes on disk.
"""

import ast
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from continuum_code.terminal.language import plural, saved, t
from continuum_code.workspace.workspace import (
    EXT,
    clean,
    new_test,
    read,
    safe_name,
)

VERIFIED = "Verified"  # written, read back and covered by passing tests
UNVERIFIED = "Unverified"  # written and read back, but no test ran
PARTIAL = "Partially completed"
WAITING = "Waiting"
FAILED = "Failed"
NOTHING = "Nothing changed"

# Files a request names ---------------------------------------------------------

_NAME = re.compile(
    r"(?<![\w./@-])(?:\./)?(?:[\w-]+/)*[\w-][\w.-]*\.(?:"
    + "|".join(sorted(EXT, key=len, reverse=True))
    + r")\b(?![/\w-])",
    re.IGNORECASE,
)
_CREATE = re.compile(
    r"\b(?:cr[eé]a(?:me|r|lo|la|los|las)?|cree|crees|genera(?:me|r)?|haz(?:me)?|hacer|"
    r"escribe(?:me)?|escribir|agrega(?:me|r)?|a[nñ]ade(?:me)?|a[nñ]adir|construye|"
    r"prepara|programa|create|creates|creating|make|build|generate|write|add|set up)\b",
    re.IGNORECASE,
)
# A name after these words is something to read, to imitate or that the program
# itself will write later. It is not a file the person asked for.
_NOT_ASKED = re.compile(
    r"\b(?:no|not|don['’]?t|sin|without|never|nunca|excepto|except|salvo|"
    r"guard\w+|sav(?:e|es|ed|ing)|stor(?:e|es|ing)|persist\w*|export\w*|"
    r"escriba\w*|writes|written|le(?:a|e|er|yendo|yes)|read\w*|load\w*|carg\w+|"
    r"abr[ae]\w*|open\w*|import\w*|us(?:a|e|es|ando|ing)|utiliz\w+|como|like|"
    r"ejemplos?|examples?|similar\w*|based|basad\w+|parecid\w+|desde|from|seg[uú]n|instead|"
    r"en (?:vez|lugar) de)\b[^,;.\n]{0,40}$"
    # "tests for shop.py" names the file to test, not the one to write.
    r"|\b(?:tests?|pruebas?|probar|testing) (?:unitarias? )?(?:for |of |para |de )?$",
    re.IGNORECASE,
)
# Products whose name looks like a file.
_PRODUCTS = {
    f"{name}.js"
    for name in [
        "node",
        "next",
        "vue",
        "express",
        "react",
        "three",
        "d3",
        "chart",
        "p5",
        "nuxt",
        "alpine",
        "socket",
        "backbone",
        "ember",
        "angular",
        "discord",
        "day",
        "moment",
        "electron",
        "solid",
    ]
}


_ANNOUNCE = re.compile(
    r"\b(?:crear[eé]|voy a crear|generar[eé]|escribir[eé]|he creado|"
    r"(?:I will|I['’]ll|I am going to|I['’]m going to|let me) (?:create|write|build|make)|"
    r"(?:I have|I['’]ve|I) (?:created|written))\b",
    re.IGNORECASE,
)


def announces(reply):
    """Tell whether a reply says it creates something. It may not have done it."""
    return bool(_ANNOUNCE.search(reply))


def named(task, existing=(), *, creating=False):
    """The new files a request asks for by name, in order.

    `creating` is for a request whose answer already creates files, so it needs no
    word such as "create" to be read as one.
    """
    start = _CREATE.search(task)
    if not start and not creating:
        return []
    begin = 0 if creating else start.end()
    found = []
    for match in _NAME.finditer(task, begin):
        name = match[0].removeprefix("./")
        if (
            name.lower() not in _PRODUCTS
            and name not in existing
            and name not in found
            and safe_name(name)
            and not _NOT_ASKED.search(task[begin : match.start()])
        ):
            found.append(name)
    return found


_TEST_WORDS = (
    r"(?:pruebas?|tests?|test cases?|casos? de prueba|unit tests?|test suite|"
    r"(?:archivo|file) (?:de pruebas?|of tests))"
)
_ASKS_TESTS = re.compile(
    r"\b(?:cr[eé]a\w*|cree|genera\w*|haz(?:me)?|haces|hagas|hacer|prepar\w+|escrib\w+|agreg\w+|a[nñ]ad\w+|"
    r"pon(?:le|me)?|quiero|necesito|falta\w*|incluy\w+|con|create|creates|generate|"
    r"write|add|adds|make|build|include|including|with|need|want)\b"
    r"(?:\W+(?!(?:no|not|sin|without|don|pass\w*|pas\w+)\b)[\w./-]+){0,5}?\W+"
    + _TEST_WORDS
    + r"\b(?!\s+(?:pass\w*|pas\w+|funcion\w+|fail\w*|fall\w+|green|work\w*))",
    re.IGNORECASE,
)
_NO_TESTS = re.compile(
    r"\b(?:sin|no|not|don['’]?t|without|never|nunca|ni)\b(?:\W+\w+){0,4}?\W+"
    + _TEST_WORDS
    + r"\b",
    re.IGNORECASE,
)


def tests_guide(names, tree):
    """Tell the model where its new tests go. It may not touch those that exist."""
    asked = [name for name in names if new_test(name)]
    if asked:
        place = "Name: " + ", ".join(asked)
    elif any(name.startswith("tests/") for name in tree):
        place = "Name: tests/test_NAME.py"
    else:
        # Beside the code, where "python3 -m unittest" finds them.
        place = "Name: test_NAME.py, in the same folder as the code it tests"
    return (
        "\nThe person asked for tests, so you may CREATE new test files with before "
        f"empty. {place}. Python tests use unittest and import the real code. Never "
        "change a test that already exists. Do not say they passed."
    )


def wants_tests(task):
    """Tell whether a person asks for new tests. Fixing the code is not that."""
    return bool(_ASKS_TESTS.search(task)) and not _NO_TESTS.search(task)


def file_names(text):
    """Every file name in a text, in order."""
    return [
        m[0].removeprefix("./")
        for m in _NAME.finditer(text)
        if m[0].lower() not in _PRODUCTS
    ]


def is_file_name(text):
    """Tell whether a word is the name of a text file, and not of a product."""
    return bool(_NAME.fullmatch(text)) and text.lower() not in _PRODUCTS


def displaced(names, tree):
    """Where each name is when it is not exactly where the request says."""
    found = {}
    for name in names:
        away = [path for path in tree if path.endswith("/" + name)]
        if name not in tree and away:
            found[name] = away[0]
    return found


def lacking(names, tree):
    """Names without their file.

    A folder chosen for all of them counts, such as notes/app.py and notes/data.py.
    One file in its place and another in some folder does not.
    """
    away = displaced(names, tree)
    folders = {path.removesuffix(name) for name, path in away.items()}
    together = len(folders) == 1 and not any(name in tree for name in names)
    return [n for n in names if n not in tree and not (together and n in away)]


# Claims of the model -----------------------------------------------------------

_DONE_ES = (
    r"cread|modificad|actualizad|eliminad|borrad|cambiad|a[nñ]adid|agregad|guardad|"
    r"ejecutad|corregid|arreglad|renombrad|movid|revertid|restaurad|instalad|escrit|"
    r"deshech|probad|implementad|reemplazad"
)
_DONE_EN = (
    r"created|modified|updated|deleted|removed|changed|added|saved|executed|ran|run|"
    r"fixed|renamed|moved|reverted|restored|installed|written|wrote|undone|tested|"
    r"implemented|replaced"
)
_CLAIM = re.compile(
    rf"\b(?:he|hemos|se (?:ha|han)|ha sido|han sido|fue|fueron)(?: \w+)? (?:{_DONE_ES})\w*"
    r"|\b(?:cre[eé]|elimin[eé]|borr[eé]|modifiqu[eé]|cambi[eé]|ejecut[eé]|actualic[eé]|"
    r"arregl[eé]|correg[ií]|renombr[eé]|mov[ií]|guard[eé])\s+(?:el|la|los|las|un|una|tu)\b"
    rf"|\bI(?:['’]ve| have)?(?: \w+)? (?:{_DONE_EN})\b"
    rf"|\b(?:has|have) been(?: \w+)? (?:{_DONE_EN})\b"
    r"|\b(?:files? (?:created|changed|deleted)|archivos? (?:cread|modificad|eliminad)os?)\b"
    r"|\b(?:tests?|checks?|pruebas?) (?:(?:now|all|are|is|ya|est[aá]n|todas?) ){0,2}"
    r"(?:pass(?:ed|ing)?|green|en verde|pasan|pasaron|superadas?|correctas?)\b"
    r"|\b(?:todo|everything|it|all|ya)(?: \w+)? (?:qued[oó] |est[aá] |is |has been )?(?:now )?"
    r"(?:corregido|arreglado|resuelto|solucionado|fixed|solved|resolved)\b"
    r"|\b(?:exitosamente|successfully)\b",
    re.IGNORECASE,
)
_DENIED = re.compile(r"\b(?:no|not|nunca|never|sin|ning[uú]n\w*|nada)\b", re.IGNORECASE)


def claims(reply):
    """Tell whether a reply describes work as already done."""
    return any(
        not _DENIED.search(reply[max(0, m.start() - 14) : m.end()])
        for m in _CLAIM.finditer(reply)
    )


_RETURNED = re.compile(
    r"\b(?:restaurad[oa]s?|restaur[eé]|revertid[oa]s?|revert[ií]|deshech[oa]s?|deshice|"
    r"restored|reverted|undone|undid|rolled back)\b"
    r"|\b(?:vuelto|regresado|devuelto|returned|went back|back)\b[^.\n]{0,40}"
    r"\b(?:original|anterior|previous|estaba|was)\b",
    re.IGNORECASE,
)


_ASKS_WORK = re.compile(
    r"\b(?:revis|check|review|verif|comprueb|comprob|solv|resuelv|resolv)",
    re.IGNORECASE,
)


def asks_work(task):
    """Tell whether a request expects something to change or to be checked."""
    from continuum_code.models import adaptive
    from continuum_code.models.providers import _WORK

    work = _WORK.search(task) or _ASKS_WORK.search(task)
    return bool(work) and adaptive.kind(task) != "chat"


def says_returned(reply):
    """Tell whether a reply says that files are back in an earlier version."""
    return any(
        not _DENIED.search(reply[max(0, m.start() - 14) : m.start()])
        for m in _RETURNED.finditer(reply)
    )


def invented(session, since):
    """Files of this request that match no earlier version of them.

    Used when the model says that it restored something. Only the journal and the
    saved points know how a file was, so its word is compared with them.
    """
    from continuum_code.memory import timeline

    final = {}
    for _, name, _, new in timeline.writes(session.store, (since, 2**62)):
        final[name] = new
    final.update({name: new for name, (_, new) in session.pending().items()})
    return unlike(session, final, since)


def unlike(session, final, since):
    """The files whose text is not equal to any version that was saved."""
    from continuum_code.memory import timeline

    store, known = session.store, {}
    for name in final:
        for (number, _), _, old, new in timeline.writes(store, name=name):
            known.setdefault(name, set()).add(old)
            if number <= since:
                known[name].add(new)
    # The number of each text is enough. A damaged point must not stop the request.
    points = [timeline.numbers(row) for row in timeline.points(store)]
    return sorted(
        name
        for name, text in final.items()
        if text not in known.get(name, set())
        and not any(timeline.same_text(files.get(name), text) for files in points)
    )


# Result ------------------------------------------------------------------------

# Receipts keep these in English. The screen translates them.
SAID = (
    "The AI says it deleted {shown}. It is still there.",
    "The AI says it made {shown}. There is no such file.",
    "The AI says it made {shown}. That file did not change.",
    "The AI says it changed {shown}. That file did not change.",
    "The AI said it restored {name}. It wrote something new.",
)
WHY = (
    "{name} has a syntax error in line {line}",
    "{name} has a syntax error",
    "syntax error in line {line}",
    "{count} new line never ran",
    "{count} new lines never ran",
)


@dataclass
class Outcome:
    state: str
    written: dict = field(default_factory=dict)  # path -> sha256, None if removed
    changed_since: list = field(default_factory=list)
    waiting: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    tests: bool | None = None  # None when nothing ran on the final files
    told: bool = False  # the person already knows that the proposal waits
    levels: dict = field(default_factory=dict)  # what was proved, and how far
    wanted: list = field(default_factory=list)  # files the request named
    false: list = field(default_factory=list)  # what the AI said and did not happen
    invented: list = field(default_factory=list)  # said restored, and equal to nothing
    away: dict = field(default_factory=dict)  # asked name -> where it really is
    untested: bool = False  # tests were asked for and no new file has one

    def doubt(self, names):
        """Say which files were said to be restored and are something new."""
        self.invented = names
        if names and self.state == VERIFIED:
            # Tests that pass do not prove that an old version is back.
            self.state = UNVERIFIED

    def deny(self, claims):
        """Say what the AI told and did not happen."""
        self.false = claims
        if claims and self.state == VERIFIED:
            self.state = UNVERIFIED

    def lines(self):
        """What is on disk now, in the words a person uses."""
        if self.waiting and not self.told:
            yield (
                t(
                    "  Not written yet · {waiting} · /diff, /apply or /discard",
                    waiting=_names(self.waiting),
                )
            )
        if self.written:
            count = len(self.written)
            checked = {
                True: t("checks passed"),
                False: t("checks failed"),
                None: t("not tested"),
            }[self.tests]
            runs = self.levels.get("runs")
            if runs and runs.state == PARTLY:
                checked += t(", but ") + saved(runs.why, WHY)
            mark = "✓" if self.state == VERIFIED else "●"
            yield (
                plural(
                    count,
                    "  {mark} {count} file written and read back · {checked}",
                    "  {mark} {count} files written and read back · {checked}",
                    mark=mark,
                    checked=checked,
                )
            )
        files = self.levels.get("files")
        if (
            self.written
            and files
            and files.state == BAD
            and "syntax error" in files.why
        ):
            yield f"  ▲ {saved(files.why, WHY)}"
        if self.changed_since:
            yield t(
                "  ▲ Not as written on disk · {changed_since}",
                changed_since=_names(self.changed_since),
            )
        if self.invented:
            yield (
                t(
                    "  ▲ Not a restored version · {invented} · the AI wrote it again and it is not equal to any version saved before",
                    invented=_names(self.invented),
                )
            )
            yield t(
                "  To return for real · /restore {value}", value=clean(self.invented[0])
            )
        yield from (f"  ▲ {saved(text, SAID)}" for text in self.false)
        lost = [name for name in self.missing if name not in self.away]
        if lost:
            yield t(
                "  ▲ Incomplete · you asked for {lost} and it is missing",
                lost=_names(lost),
            )
        for name, path in self.away.items():
            if name in self.missing:
                yield (
                    t(
                        "  ▲ Not where you asked · {name} is at {path} · /move puts it in its place",
                        name=clean(name),
                        path=clean(path),
                    )
                )
            else:
                yield t("  In a folder · {path}", path=clean(path))
        if self.untested:
            yield t("  ▲ You asked for tests and the new files have none that can run")


def _names(paths, limit=4):
    shown = ", ".join(clean(path) for path in paths[:limit])
    more = len(paths) - limit
    return shown + (t(" and {more} more", more=more) if more > 0 else "")


def mark(store):
    """The last write before a request starts."""
    return store.db.execute(
        "SELECT COALESCE(MAX(id),0) FROM changes WHERE project=?", (store.key,)
    ).fetchone()[0]


def _on_disk(root, name):
    try:
        return read(root, name)
    except FileNotFoundError:
        return None


def _has_tests(session, final):
    """Tell whether one of these files has a test that a runner here would find."""
    from continuum_code.execution import project_tests

    rest = {n: t for n, t in session.files.items() if n not in final}
    now = rest | {n: t for n, t in final.items() if t is not None}
    count = lambda tree: len(project_tests.scripts(session, tree))
    return count(now) > count(rest)


def settle(session, since, missing=(), tests_asked=False):
    """Read the journal and the disk to say how a request ended."""
    store = session.store
    rows = store.db.execute(
        """SELECT name,new,target FROM changes WHERE project=? AND id>?
           AND state IN ('applied','reverted') ORDER BY id""",
        (store.key, since),
    ).fetchall()
    final = {row["name"]: row["new"] for row in rows}
    written, differs = {}, []
    for name, text in final.items():
        try:
            current = _on_disk(session.root, name)
        except (OSError, ValueError, RuntimeError):
            differs.append(name)
            continue
        if current != text:
            differs.append(name)
        else:
            written[name] = text and hashlib.sha256(text.encode()).hexdigest()
    waiting = sorted(session.pending())
    tests, entry = _tested(session, final)
    tree = {**session.files, **{n: t for n, t in final.items() if t is not None}}
    away = displaced(missing, tree)
    missing = [
        name for name in lacking(missing, tree) if not (session.root / name).is_file()
    ]
    untested = bool(tests_asked and written and not _has_tests(session, final))
    if missing or differs or untested:
        state = PARTIAL if written or waiting else FAILED
    elif waiting:
        state = WAITING
    elif written:
        state = {True: VERIFIED, False: FAILED, None: UNVERIFIED}[tests]
    else:
        state = NOTHING
    proved = levels(final, written, differs, missing, tests, entry)
    if state == VERIFIED and proved["runs"].state != GOOD:
        state = UNVERIFIED  # The tests passed, and they do not prove it.
    if state in (VERIFIED, UNVERIFIED) and proved["files"].state == BAD:
        state = FAILED
    return Outcome(
        state,
        written,
        differs,
        waiting,
        missing,
        tests,
        levels=proved,
        away={n: p for n, p in away.items() if p in final},
        untested=untested,
    )


# How far it was proved -----------------------------------------------------------

GOOD, PARTLY, BAD, NONE = "proved", "partly", "failed", "not checked"
_RUNS = {
    *(
        [
            ".py",
            ".js",
            ".mjs",
            ".cjs",
            ".jsx",
            ".ts",
            ".tsx",
            ".rs",
            ".go",
            ".sh",
            ".html",
            ".htm",
            ".vue",
            ".svelte",
        ]
    ),
    *(
        [
            ".c",
            ".cc",
            ".cpp",
            ".h",
            ".java",
            ".kt",
            ".swift",
            ".rb",
            ".php",
            ".sql",
            ".cs",
            ".lua",
        ]
    ),
}


@dataclass
class Level:
    state: str
    why: str


def syntax(name, text):
    """The problem of a text that this program can read as code, "" or None."""
    kind = Path(name).suffix.lower()
    try:
        if kind == ".py":
            ast.parse(text)
        elif kind == ".json":
            json.loads(text)
        elif kind == ".toml":
            tomllib.loads(text)
        else:
            return None
    except (ValueError, SyntaxError, RecursionError, MemoryError) as exc:
        line = getattr(exc, "lineno", None)
        return "syntax error" + (f" in line {line}" if line else "")
    return ""


def levels(final, written, differs, missing, tests, entry):
    """Three different questions. One that was not asked is never a yes.

    files: is it on disk as it was written? runs: did something run it?
    meaning: is it what the person wanted? No program can answer the last one, unless
    a test that failed before passes now.
    """
    entry = entry or {}
    broken = {n: found for n in written if (found := syntax(n, final[n] or ""))}
    for name in [n for n in broken if final[n] is None]:
        del broken[name]  # A deleted file has no syntax.
    if differs:
        files = Level(BAD, "The disk is not as it was written")
    elif missing:
        files = Level(BAD, "Something you asked for is missing")
    elif broken:
        name, found = next(iter(broken.items()))
        files = Level(BAD, f"{name} has a {found}")
    elif written:
        files = Level(GOOD, "Written and read back")
    else:
        files = Level(NONE, "Nothing was written")
    code = [n for n in final if Path(n).suffix.lower() in _RUNS and not new_test(n)]
    seen = entry.get("uncovered") or {}
    count = sum(map(len, seen.values()))
    if tests is False:
        runs = Level(BAD, "the checks failed")
    elif not any(Path(n).suffix.lower() in _RUNS for n in final):
        # Tests that pass say nothing about a text or a style.
        runs = Level(NONE, "there is nothing to run in these files")
    elif tests is None:
        runs = Level(NONE, "nothing ran these files")
    elif entry.get("own_tests"):
        runs = Level(PARTLY, "the AI wrote tests of them now")
    elif entry.get("web_page"):
        runs = Level(PARTLY, "they only opened the page")
    elif count:
        runs = Level(PARTLY, f"{count} new line{'' if count == 1 else 's'} never ran")
    elif any(name not in seen for name in code if final[name] is not None):
        runs = Level(PARTLY, "they do not show which lines they ran")
    else:
        runs = Level(GOOD, "the checks passed with these exact files")
    fix = entry.get("fix", "")
    meaning = (
        Level(PARTLY, fix.removeprefix("Fix verified · "))
        if tests and fix.startswith("Fix verified")
        else Level(NONE, "only you can tell if it is what you wanted")
    )
    return {"files": files, "runs": runs, "meaning": meaning}


def _tested(session, final):
    """The last check, only if it saw exactly the files that were written."""
    from continuum_code.agents.team import fingerprint, latest_check

    check = latest_check(session.history) if final else None
    if not check or not check[1] or check[1] != fingerprint(session.files):
        return None, None
    entry = next(
        (e for e in reversed(session.history) if e.get("tested_snapshot") == check[1]),
        None,
    )
    return check[0], entry
