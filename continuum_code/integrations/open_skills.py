"""Skills in the open SKILL.md format, reviewed by the user before any use.

Everything in a skill folder is untrusted. An approval covers one exact copy of
every file. It adds text to a request and never grants tools, files or a network.
"""

import hashlib
import os
import re
import shlex
import stat
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from continuum_code.execution import dependencies, project_tests
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, ends, has_secret, redact

PROJECT = (".agents/skills", ".claude/skills", ".github/skills")
HOME = (".agents/skills", ".claude/skills")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FILES, SIZE, BODY, DEPTH = 200, 2_000_000, 24_000, 8
SCRIPT_LIMIT = 60
# Requests that start like this always ask before a write, even when replayed.
MARK = "Third-party skill instructions\n"
SCRIPTS = (".py", ".sh", ".js", ".mjs", ".cjs")
IGNORED = {".DS_Store"}
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
LINK = re.compile(r"https?://[^\s)>\]\"'`]+")
FIELD = re.compile(r"([A-Za-z][\w-]*):(?:[ \t]+(.*))?")


@dataclass(frozen=True)
class Found:
    """A folder that looks like a skill. Nothing in it has been read yet."""

    name: str
    scope: str
    place: str
    path: Path

    @property
    def label(self):
        return f"{self.scope}:{self.name}"


@dataclass(frozen=True)
class Package:
    """Every file of one skill, read once. Review and use share this copy."""

    found: Found
    files: dict
    programs: frozenset
    fields: dict = field(default_factory=dict)
    body: str = ""

    @property
    def digest(self):
        total = hashlib.sha256()
        for name, data in sorted(self.files.items()):
            mark = "x" if name in self.programs else "-"
            line = f"{hashlib.sha256(data).hexdigest()} {mark} {len(name)} {name}\n"
            total.update(line.encode())
        return total.hexdigest()

    @property
    def scripts(self):
        return sorted(
            name
            for name, data in self.files.items()
            if name in self.programs
            or name.lower().endswith(SCRIPTS)
            or data.startswith(b"#!")
        )

    def text(self, name):
        try:
            return self.files[name].decode()
        except KeyError:
            raise ValueError(
                f"No file {clean(name)[:80]} in this skill. See /skill show "
                f"{self.found.label}."
            ) from None
        except UnicodeDecodeError:
            raise ValueError(f"{clean(name)} is not text.") from None


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS open_skills(
        scope TEXT NOT NULL, path TEXT NOT NULL, created REAL NOT NULL,
        digest TEXT NOT NULL, PRIMARY KEY(scope,path))""")


# Discovery --------------------------------------------------------------------


def _folder(base, relative):
    """Open a folder below a trusted base, refusing a link at every step."""
    descriptor = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    for part in Path(relative).parts:
        try:
            following = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=descriptor,
            )
        finally:
            os.close(descriptor)
        descriptor = following
    return descriptor


def discover(session):
    """List skills by folder name. The project's own come first."""
    places = [("home", Path.home(), place) for place in HOME]
    if session.project_root is not None:
        places[:0] = [("project", session.root, place) for place in PROJECT]
    found = {}
    for scope, base, place in places:
        try:
            descriptor = _folder(base, place)
        except OSError:
            continue
        try:
            names = sorted(os.listdir(descriptor))[:FILES]
        except OSError:
            continue
        finally:
            os.close(descriptor)
        for name in names:
            if len(name) <= 64 and NAME.fullmatch(name):
                found.setdefault(
                    (scope, name), Found(name, scope, place, base / place / name)
                )
    return list(found.values())


def pick(session, name):
    scope, _, plain = name.rpartition(":")
    return next(
        (
            item
            for item in discover(session)
            if item.name == plain and scope in ("", item.scope)
        ),
        None,
    )


# Reading ----------------------------------------------------------------------


def _walk(descriptor, prefix, files, programs):
    if prefix.count("/") > DEPTH:
        raise ValueError("Skill folders are nested too deep.")
    for name in sorted(os.listdir(descriptor)):
        if name in IGNORED:
            continue
        path = prefix + name
        if not name.isprintable() or "\\" in name:
            raise ValueError("A file name in this skill has hidden characters.")
        info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            below = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=descriptor,
            )
            try:
                _walk(below, path + "/", files, programs)
            finally:
                os.close(below)
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(
                f"{clean(path)} is a link or a special file. Skills must be real files."
            )
        left = SIZE - sum(map(len, files.values()))
        opened = os.open(
            name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=descriptor,
        )
        with os.fdopen(opened, "rb") as stream:
            info = os.fstat(opened)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f"{clean(path)} changed while it was read.")
            data = stream.read(left + 1)
        if len(data) > left or len(files) >= FILES:
            raise ValueError(
                f"Skill is too large. The limits are {FILES} files and "
                f"{SIZE // 1_000_000} MB."
            )
        files[path] = data
        if info.st_mode & 0o111:
            programs.add(path)


def _fields(lines):
    """Read the simple YAML that skills use. Unknown keys are only displayed."""
    found, name = {}, ""
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace() or line.startswith("- "):
            if not name:
                raise ValueError("SKILL.md has an unsupported header.")
            found[name] = (found[name] + " " + line.strip()).strip()
            continue
        match = FIELD.fullmatch(line.rstrip())
        if not match or match[1].lower() in found:
            raise ValueError("SKILL.md has an unsupported header.")
        name = match[1].lower()
        value = (match[2] or "").strip()
        found[name] = "" if re.fullmatch(r"[|>][+-]?\d?", value) else value
    return {
        key: value[1:-1]
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'"
        else value
        for key, value in found.items()
    }


def hidden(text):
    """Characters a person cannot see but a model reads."""
    count = 0
    for position, char in enumerate(text):
        if char in "\n\t" or char.isprintable():
            # Variation selectors and fillers print nothing either.
            code = ord(char)
            invisible = (
                0xFE00 <= code <= 0xFE0E
                or 0xE0100 <= code <= 0xE01EF
                or char in "\u034f\u115f\u1160\u3164\uffa0\u2800"
            )
            count += invisible
        elif char == "\r" and text[position + 1 : position + 2] == "\n":
            continue
        elif char == "\u200d" and position and _emoji(text[position - 1]):
            # Joins two emoji into one.
            continue
        elif char == "\ufeff" and position == 0:
            continue
        else:
            count += 1
    return count


def _emoji(char):
    return char == "\ufe0f" or unicodedata.category(char) in ("So", "Sk")


def read(found):
    """Read the whole folder into memory, or refuse it with a reason."""
    files, programs = {}, set()
    try:
        base = found.path.parents[len(Path(found.place).parts)]
        descriptor = _folder(base, Path(found.place, found.name))
        try:
            _walk(descriptor, "", files, programs)
        finally:
            os.close(descriptor)
    except OSError:
        raise ValueError(
            "This skill is a link or cannot be read. Only real folders are accepted."
        ) from None
    if "SKILL.md" not in files:
        raise ValueError("This folder has no SKILL.md.")
    try:
        text = files["SKILL.md"].decode().removeprefix("\ufeff").replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise ValueError("SKILL.md is not UTF-8 text.") from None
    match = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.DOTALL)
    if not match:
        raise ValueError("SKILL.md needs a header with name and description.")
    fields = _fields(match[1].split("\n"))
    body = text[match.end() :].strip()
    if fields.get("name") != found.name:
        raise ValueError("The name inside SKILL.md differs from its folder.")
    if not 0 < len(fields.get("description", "")) <= 1024:
        raise ValueError("SKILL.md needs a description of up to 1024 characters.")
    if not body or len(body) > BODY:
        raise ValueError(f"SKILL.md must have 1 to {BODY} characters of instructions.")
    if has_secret(text):
        raise ValueError("SKILL.md seems to contain a password or key.")
    if count := hidden(text):
        raise ValueError(
            f"SKILL.md has {count} hidden character(s) that a model would read and you "
            "would not see. It cannot be used."
        )
    return Package(found, files, frozenset(programs), fields, body)


# Approval ---------------------------------------------------------------------


def _owner(session, found):
    return "" if found.scope == "home" else session.store.key


def _saved(session, found):
    row = session.store.db.execute(
        "SELECT digest FROM open_skills WHERE scope=? AND path=?",
        (_owner(session, found), str(found.path)),
    ).fetchone()
    return row[0] if row else None


def state(session, found):
    saved = _saved(session, found)
    try:
        package = read(found)
    except ValueError as exc:
        return f"unavailable · {exc}"
    if saved is None:
        return t("needs review")
    return "approved" if saved == package.digest else t("changed · review it again")


def _kind(package, name):
    if name in package.scripts:
        return "script"
    try:
        text = package.files[name].decode()
    except UnicodeDecodeError:
        return "binary"
    return t("text · hidden characters") if hidden(text) else "text"


def describe(package):
    fields = package.fields
    text = package.text("SKILL.md")
    scripts = package.scripts
    lines = [
        f"Skill {package.found.label}",
        "  About     " + fields["description"],
        f"  Folder    {package.found.path}",
        t(
            "  Version   {value} · all {files} files",
            value=package.digest[:16],
            files=len(package.files),
        ),
        t("  Asks for  ")
        + (
            fields["allowed-tools"] + t(" · not granted")
            if fields.get("allowed-tools")
            else t("no tools")
        ),
    ]
    known = ("name", "description", "allowed-tools")
    lines += [f"  Header    {k}: {v}" for k, v in fields.items() if k not in known]
    if scripts:
        lines.append(
            t(
                "  Scripts   {scripts} · only you can run one, with /skill run",
                scripts=len(scripts),
            )
        )
    if COMMENT.search(text):
        lines.append(t("  ▲ Has comments that web pages hide. They are shown below."))
    links = {link.split("/")[2] for link in LINK.findall(text)}
    if links:
        lines.append(t("  ▲ Mentions ") + ", ".join(sorted(links)[:8]))
    lines += ["", "  Files"]
    lines += [
        f"    {name} · {len(data):,} bytes · {_kind(package, name)}"
        for name, data in sorted(package.files.items())
    ]
    lines += ["", t("  Instructions the model will receive"), ""]
    lines += ["  │ " + line for line in package.body.split("\n")]
    lines += [
        "",
        t("  A skill is text written by someone else. It cannot change"),
        t("  permissions, read other files or connect. Its edits always wait"),
        t("  for your review."),
    ]
    return [clean(redact(line)) for line in lines]


def approve(session, package, yes):
    console_view.details(describe(package))
    if not yes(t("Trust this exact version of {label}?", label=package.found.label)):
        print(t("  Not approved. Nothing was sent to a model."))
        return False
    if read(package.found).digest != package.digest:
        raise ValueError("Skill changed during confirmation. Nothing approved.")
    with session.store.db as db:
        db.execute(
            "INSERT OR REPLACE INTO open_skills VALUES(?,?,?,?)",
            (
                _owner(session, package.found),
                str(package.found.path),
                time.time(),
                package.digest,
            ),
        )
    print(t("  ✓ Approved · {label}", label=package.found.label))
    return True


def ready(session, found, yes):
    """Return the approved copy, asking again after any change."""
    package = read(found)
    saved = _saved(session, found)
    if saved == package.digest:
        return package
    if saved:
        print(t("  ▲ This skill changed since you approved it."))
    return package if approve(session, package, yes) else None


# Use --------------------------------------------------------------------------


def listing(session):
    for found in discover(session):
        yield f"{found.label} · {state(session, found)}"


def show(session, found, name=""):
    package = read(found)
    if name:
        text = package.text(name)
        note = (
            t(" · {text} hidden characters removed", text=hidden(text))
            if hidden(text)
            else ""
        )
        lines = [f"{found.label} / {name}{note}", ""]
        lines += ["  │ " + line for line in text.split("\n")]
        console_view.details([clean(redact(line)) for line in lines])
    else:
        console_view.details(describe(package))
        print("  " + state(session, found).capitalize())


def forget(session, found, yes):
    if _saved(session, found) is None:
        print(t("  This skill is not approved."))
    elif yes(
        t("Withdraw your approval of {label}? Its files stay.", label=found.label)
    ):
        with session.store.db as db:
            db.execute(
                "DELETE FROM open_skills WHERE scope=? AND path=?",
                (_owner(session, found), str(found.path)),
            )
        print(t("  Approval withdrawn."))


def use(session, found, text, yes):
    """Send the approved instructions with the user's request. `+FILE` adds one."""
    if (package := ready(session, found, yes)) is None:
        return
    names, words = [], text.split(" ")
    while words and words[0].startswith("+") and len(words[0]) > 1:
        names.append(words.pop(0)[1:])
    request = " ".join(words).strip()
    parts = [MARK + clean(package.body)]
    for name in names:
        extra = package.text(name)
        if has_secret(extra) or hidden(extra):
            raise ValueError(
                f"{clean(name)} has hidden characters or a key. It was not sent."
            )
        parts.append(f"Skill file {name}\n{clean(extra)}")
    if sum(map(len, parts)) > BODY:
        raise ValueError(f"The skill and its files exceed {BODY} characters.")
    if request:
        parts.append("User request · " + request)
    print(t("  ◇ {label} · edits wait for your review", label=found.label))
    others = [n for n in package.files if n not in {"SKILL.md", *names}]
    if others and not names:
        print(
            t(
                "  Not sent · {others} other file(s). Add one with +FILE",
                others=len(others),
            )
        )
    session.run("\n\n".join(parts), read_only=session.mode == "plan")


def restrict(session, task):
    """Drop direct writing before instructions from a skill reach the model."""
    if task.startswith(MARK) and session.mode == "direct":
        session.mode = "isolated"
        session.verified = None
        print(t("  Permissions set to ask, because this skill comes from someone else"))


# Scripts ----------------------------------------------------------------------


def _plan(package, name, arguments):
    first = package.files[name].split(b"\n", 1)[0].decode(errors="replace")
    line = first if first.startswith("#!") else ""
    if name.lower().endswith(".py") or "python" in line:
        program = Path(os.path.realpath(sys.executable))
        argv = (str(program), "-B", "-u")
        runtime = tuple(dependencies._python_runtime(program))
        stub = program.parent.parent / "Resources/Python.app/Contents/MacOS/Python"
        programs = (program, *((stub,) if stub.is_file() else ()))
    elif name.lower().endswith((".js", ".mjs", ".cjs")) or "node" in line:
        from continuum_code.execution.runner import node_executable

        node = node_executable()
        if not node:
            raise ValueError("Node is not installed.")
        program = Path(os.path.realpath(node))
        argv, programs = (str(program),), (program,)
        runtime = tuple(dependencies._homebrew(program))
    elif name.lower().endswith(".sh") or re.fullmatch(
        r"#!\s*(?:/usr/bin/env )?(?:/bin/)?(?:ba)?sh\b.*", line
    ):
        program = Path("/bin/sh")
        argv, runtime = ("/bin/sh",), ()
        programs = (*dependencies.SHELL, *dependencies.SHELL_TOOLS)
    else:
        raise ValueError("Only Python, shell and Node scripts are supported.")
    return dependencies.Plan(
        kind="script",
        argv=(*argv, "skill/" + name, *arguments),
        executable=program,
        source="skill",
        runtime=runtime,
        executables=programs,
    )


def run_script(session, found, name, arguments, yes):
    if (package := ready(session, found, yes)) is None:
        return
    if name not in package.scripts:
        raise ValueError(f"No script {clean(name)[:80]} in {found.label}.")
    source = package.text(name)
    plan = _plan(package, name, arguments)
    files = {k: v for k, v in session.files.items() if not k.startswith("skill/")}
    skipped = 0
    for path, data in package.files.items():
        try:
            plan.extras["skill/" + path] = data.decode()
        except UnicodeDecodeError:
            skipped += 1
    lines = [t("Script {label} / {name}", label=found.label, name=name), ""]
    lines += ["  │ " + line for line in source.split("\n")]
    lines += [
        "",
        "  Runs   " + shlex.join(plan.argv),
        t(
            "  In     a temporary copy of the project, for up to {script_limit} seconds",
            script_limit=SCRIPT_LIMIT,
        ),
        t("  Can't  connect, read your other files or change the project"),
        t("  Its output is shown to you and not sent to a model."),
    ]
    if count := hidden(source):
        lines.append(
            t(
                "  ▲ The script has {count} hidden character(s), removed above.",
                count=count,
            )
        )
    if skipped:
        lines.append(
            t("  Left out {skipped} file(s) that are not text", skipped=skipped)
        )
    console_view.details([clean(redact(line)) for line in lines])
    if not yes(t("Run this script once?")):
        print(t("  Not run."))
        return
    code, output = project_tests.execute(plan, files, SCRIPT_LIMIT, "Skill script")
    console_view.details(ends(output, 6000).splitlines())
    print(t("  {value} Exit status {code}", value="✓" if code == 0 else "×", code=code))
