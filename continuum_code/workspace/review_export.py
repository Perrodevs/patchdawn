"""Explicit, local Markdown exports of a plan or pending edits."""

import difflib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

from continuum_code.agents.review import check_sensitive
from continuum_code.memory.session_schema import home
from continuum_code.security.exclusions import Exclusions
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import PROTECTED, clean, safe_name, validate

USAGE = "Use /export goal ID or /export diff [file]."
# Also inspect prose and both sides of changes, not just structured path fields.
_ABSOLUTE = re.compile(
    r"(?<![\w./<])/(?![/*\s])|\b[A-Za-z]:[/\\]|\\\\|file://|~/|"
    r"/(?:Users|home|private|var|tmp|etc|opt|Volumes)/",
    re.IGNORECASE,
)
_REFERENCE = re.compile(r"[\w.@+-]+(?:/[\w.@+-]+)*")
_BLOCKED = "Private, excluded or unsafe content. Nothing exported."


def _check(text, exclusions):
    check_sensitive(text)
    if clean(text) != text or _ABSOLUTE.search(text):
        raise ValueError(_BLOCKED)
    for match in _REFERENCE.finditer(text):
        name = match[0].rstrip(".")
        if "/" not in name and "." not in name:
            continue
        name = name.removeprefix("./")
        if name.startswith(".") and name[1:].isdigit():
            continue
        if any(part.startswith(".") for part in name.split("/")) or exclusions.blocked(
            name
        ):
            raise ValueError(_BLOCKED)


def _goal(session, value, exclusions):
    if not re.fullmatch(r"[1-9][0-9]{0,17}", value):
        raise ValueError(USAGE)
    # Keep the projection independent of /goal show, which syncs memory,
    # inspects tasks and includes links to decisions.
    store = session.store
    rows = store.db.execute(
        """SELECT g.goal,g.state,s.position,s.text,s.paths,s.deps
           FROM goals g JOIN goal_steps s ON s.goal=g.id
           WHERE g.project=? AND g.id=? ORDER BY s.position""",
        (store.key, int(value)),
    ).fetchall()
    if not rows:
        raise ValueError("Goal not found in this project.")
    title, state = rows[0][:2]
    _check(title, exclusions)
    lines = [f"Goal {value} ({state})", title, ""]
    for _, _, pos, text, paths, deps in rows:
        _check(text, exclusions)
        lines.append(f"{pos}. {text}")
        files, required = json.loads(paths), json.loads(deps)
        if (
            not isinstance(files, list)
            or not isinstance(required, list)
            or any(type(i) is not int or not 1 <= i <= len(rows) for i in required)
        ):
            raise ValueError("Invalid plan.")
        for name in files:
            if (
                not isinstance(name, str)
                or not safe_name(name)
                or PROTECTED.search(name)
                or exclusions.blocked(name)
                or (session.root / name).resolve() != session.root / name
            ):
                raise ValueError(_BLOCKED)
            lines.append("   File: " + name)
        if required:
            lines.append("   Depends on: " + ", ".join(map(str, required)))
    return "\n".join(lines)


def _diff(session, value, exclusions):
    session.store.check_revision()
    items = session.review(value)
    if not items:
        raise ValueError("No pending changes to export.")
    lines = []
    for name, (old, new) in items.items():
        validate(session.root, name, old)
        before = (old or "").replace("\r\n", "\n")
        after = new.replace("\r\n", "\n")
        for text in (before, after):
            _check(text, exclusions)
        lines.append(("New file: " if old is None else "Modified: ") + name)
        for line in difflib.unified_diff(
            before.splitlines(True), after.splitlines(True), "a/" + name, "b/" + name
        ):
            lines.append(line.removesuffix("\n"))
            if not line.endswith("\n"):
                lines.append(r"\ No newline at end of file")
        old_crlf, new_crlf = (old or "").count("\r\n"), new.count("\r\n")
        if old_crlf != new_crlf:
            lines.append(f"CRLF line endings: {old_crlf} -> {new_crlf}")
    return "\n".join(lines)


def _render(session, kind, value):
    exclusions = Exclusions(session.root)
    if kind == "goal":
        content = _goal(session, value, exclusions)
        label, language = "Goal", "text"
    else:
        content = _diff(session, value, exclusions)
        label, language = "Pending changes", "diff"
    # Fence all untrusted text, including filenames, against active Markdown.
    fence = "~" * max(
        3, 1 + max((len(m[0]) for m in re.finditer("~+", content)), default=0)
    )
    document = f"# {label}\n\n{fence}{language}\n{content}\n{fence}\n"
    check_sensitive(document)
    if clean(document) != document or len(document.encode()) > 256_000:
        raise ValueError("Unsafe or oversized preview. Try a single file.")
    return document


def _save(folder, kind, document, suffix=".md"):
    fd, path = tempfile.mkstemp(prefix=f"review-{kind}-", suffix=suffix, dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
            stream.write(document.encode())
            stream.flush()
            os.fsync(fd)
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise
    return Path(path).name


def command(session, arg, yes):
    """Show the exact Markdown before requesting a single local write."""
    kind, _, value = arg.strip().partition(" ")
    if kind not in ("goal", "diff"):
        raise ValueError(USAGE)
    store = session.store
    try:
        folder = home()
        identity = folder.stat()
        with store.exclusive():
            document = _render(session, kind, value.strip())
        console_view.details(document.splitlines())
        if not yes(t("Save this Markdown privately in the PatchDawn data folder?")):
            print(t("  Export cancelled."))
            return
        with store.exclusive():
            if (
                session.store is not store
                or not os.path.samestat(identity, home().stat())
                or _render(session, kind, value.strip()) != document
            ):
                raise ValueError("Export changed. Review it again.")
            name = _save(folder, kind, document)
    except OSError:
        raise ValueError("Cannot read or save the local review.") from None
    print(t("  Saved in the PatchDawn data folder: {name}", name=name))
