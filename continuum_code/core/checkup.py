"""Doctor mode. Check the whole program and say in plain words what to do.

Nothing of the person changes. Functions are tried in a disposable copy, and the
internet is contacted only after a yes.
"""

import os
import shutil
import sqlite3
import subprocess
import time
import zipfile
from contextlib import suppress
from dataclasses import dataclass

from continuum_code.core import assistant, selftest
from continuum_code.memory import session_schema
from continuum_code.memory.session_schema import home
from continuum_code.models import providers
from continuum_code.models.providers import LOCAL, Model
from continuum_code.security import network, sandbox
from continuum_code.terminal import console_view as view
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean

NAME = "doctor-start"
USAGE = "Use /doctor, /doctor details or /doctor auto on|off."
OK, LOOK, BAD, INFO = "✓", "▲", "×", "·"
SPACE = 2 * 2**30
# Both answer a fixed address. No question, name or file of the person is sent.
SITES = (
    ("Wikipedia, for /research", "https://en.wikipedia.org/robots.txt"),
    ("GitHub, for updates", "https://api.github.com/zen"),
)


@dataclass(frozen=True)
class Finding:
    mark: str
    title: str
    text: str
    # What to do about it, and the command that does it if there is one.
    advice: str = ""
    fix: str = ""


def program(session):
    archive = selftest.root()
    if os.path.isfile(archive):
        try:
            with zipfile.ZipFile(archive) as source:
                damaged = source.testzip()
        except (OSError, zipfile.BadZipFile):
            damaged = True
        if damaged:
            return Finding(
                BAD,
                "Program",
                "The installed copy is damaged.",
                "Close PatchDawn and type patchdawn rollback, or install it again.",
            )
    return Finding(OK, "Program", f"PatchDawn {VERSION} is complete.")


def data(session):
    db = session.store.db
    try:
        session_schema.integrity(db)
    except sqlite3.OperationalError:
        # Another window is saving. That says nothing about the file.
        raise
    except (ValueError, sqlite3.DatabaseError):
        return Finding(
            BAD,
            "Your data",
            "The file with your chats has an error. It was not changed.",
            f"Copy the folder {home()} to a safe place before you go on.",
        )
    chats = db.execute("SELECT count(*) FROM chats").fetchone()[0]
    if session.preferences.blocked:
        return Finding(
            LOOK,
            "Your data",
            "Your chats are fine, but your settings could not be read.",
            "Your settings file was kept. The usual values are in use.",
        )
    free = shutil.disk_usage(home()).free
    if free < SPACE:
        return Finding(
            LOOK,
            "Your data",
            f"Your chats are fine, but only {free / 2**30:.1f} GB of disk is free.",
            "Free some space so chats and changes can be saved.",
        )
    return Finding(OK, "Your data", f"{chats} chats and your settings are fine.")


def server(session):
    """See if the AI is there, without asking it anything."""
    model = session.model
    if model.provider not in LOCAL:
        return Finding(
            INFO,
            "AI",
            f"{clean(model.provider)} is an online service. It was not contacted.",
            "Send a message to try it. You will see what is sent first.",
        )
    try:
        available = providers.models(model.provider)
    except ValueError:
        return Finding(
            BAD,
            "AI",
            f"{model.provider} does not answer.",
            f"Open {model.provider} and start its server. Then choose an AI.",
            "/setup",
        )
    if model.name not in available:
        return Finding(
            BAD,
            "AI",
            f"{model.provider} is open, but {clean(model.name)} is not there."
            if available
            else f"{model.provider} is open, but it has no AI model.",
            "Choose another AI." if available else "Download a model there first.",
            "/setup" if available else "/fit",
        )
    return Finding(OK, "AI", f"{clean(model.name)} is ready.")


def answer(session):
    """Ask the local AI one fixed question."""
    model = Model(session.model.provider, session.model.name)
    shape = providers.obj(answer=providers.STRING)
    started = time.monotonic()
    try:
        reply = providers.ask(
            model,
            [{"role": "user", "content": "Reply with the word ready, as JSON."}],
            shape=shape,
            output_limit=200,
        )
    except ValueError as exc:
        return Finding(
            BAD,
            "AI",
            f"{clean(model.name)} is there, but it did not answer.",
            f"{clean(exc)}"[:200],
            "/setup",
        )
    seconds = time.monotonic() - started
    if not reply.get("answer", "").strip():
        return Finding(
            BAD, "AI", "The AI gave an empty answer.", "Try another AI.", "/setup"
        )
    if seconds > 20:
        return Finding(
            LOOK,
            "AI",
            f"{clean(model.name)} answers, but it took {seconds:.0f} seconds.",
            "A smaller AI can be faster on this computer.",
            "/tune",
        )
    return Finding(OK, "AI", f"{clean(model.name)} answered in {seconds:.1f} seconds.")


def exposed(session):
    """An AI server open to other computers lets them use it."""
    found = [
        name
        for name, port in LOCAL.items()
        if assistant.listeners(port).startswith("Warning")
    ]
    if found:
        return Finding(
            LOOK,
            "Privacy",
            f"Other computers on your network could use {' and '.join(found)}.",
            "Turn off network access in its server settings.",
        )
    return Finding(OK, "Privacy", "Your AI is open only to this computer.")


def isolation(session):
    if problem := sandbox.problem():
        return Finding(
            LOOK,
            "Safe tests",
            "This computer cannot run your code in isolation, so tests stay off.",
            problem,
        )
    return Finding(OK, "Safe tests", "Your code can be tested in a separate copy.")


def functions():
    """Yield one finding for each area, as the trial goes on."""
    for area, tried, failures in selftest.run():
        if failures:
            names = ", ".join(line for line, _ in failures[:4])
            yield Finding(
                BAD,
                area,
                f"{len(failures)} of {tried} failed · {names}",
                failures[0][1],
            )
        else:
            yield Finding(OK, area, f"{tried} checked, all fine.")


def extras(session):
    """Other programs that only some functions need."""
    from continuum_code.execution import web_check
    from continuum_code.execution.runner import node_executable

    missing = []
    if not (web_check.PYTHON.is_file() and web_check.CHROME.is_file()):
        missing.append("Chrome with Playwright, to check web pages")
    if not node_executable(session.root):
        missing.append("Node, to test JavaScript")
    if missing:
        return Finding(INFO, "Extras", "Optional, not here · " + " · ".join(missing))
    return Finding(OK, "Extras", "Web pages and JavaScript can be tested too.")


def connected(session):
    """Count what the person connected. Starting it needs their own yes."""
    from continuum_code.integrations.mcp import mcp_servers
    from continuum_code.integrations.nodes import nodes

    tools = len(mcp_servers.names(session.store))
    machines = len(nodes.providers_list(session.store.db))
    if not tools and not machines:
        return Finding(INFO, "Connections", "You have not connected other tools.")
    return Finding(
        INFO,
        "Connections",
        f"{tools} tools and {machines} other computers saved. They were not contacted.",
        "/mcp list and /nodes show them.",
    )


def offline():
    if any("×" in line for line in network.report()):
        return Finding(
            BAD,
            "Internet",
            "Offline mode is on, but something could still connect.",
            "Close PatchDawn and open it again. /offline shows the details.",
        )
    return Finding(OK, "Internet", "Offline mode is on and nothing can go out.", "", "")


def internet():
    from continuum_code.knowledge import web

    failed = []
    for name, url in SITES:
        try:
            web.fetch(url, seconds=8)
        except (OSError, ValueError):
            failed.append(name)
    if failed:
        return Finding(
            LOOK,
            "Internet",
            "No answer from " + " or ".join(failed) + ".",
            "Check your connection. Chatting with a local AI works without it.",
        )
    return Finding(OK, "Internet", "Wikipedia and GitHub answer.")


def safely(title, check, *args):
    """A check that breaks is a finding too. It never closes the program."""
    try:
        return check(*args)
    except Exception as exc:  # noqa: BLE001 - the doctor must not break the program
        return Finding(LOOK, title, "This could not be checked.", clean(str(exc))[:200])


def show(finding):
    mark = finding.mark
    print(f"  {mark} {finding.title} · {finding.text}")


def run(session, yes):
    interactive = getattr(session, "interactive", False)
    print("  Doctor mode · checks everything and changes nothing of yours")
    ask_web = (
        interactive
        and not network.active()
        and yes("Also check the internet? It opens wikipedia.org and github.com.")
    )
    found = []

    def note(finding):
        found.append(finding)
        show(finding)

    note(safely("Program", program, session))
    note(safely("Your data", data, session))
    ready = safely("AI", server, session)
    if ready.mark == OK:
        with view.working("Trying your AI"):
            ready = safely("AI", answer, session)
    note(ready)
    note(safely("Privacy", exposed, session))
    note(safely("Safe tests", isolation, session))
    if network.active():
        note(safely("Internet", offline))
    elif ask_web:
        with view.working("Trying the internet"):
            note(safely("Internet", internet))
    else:
        note(Finding(INFO, "Internet", "Not checked."))
    note(safely("Connections", connected, session))
    note(safely("Extras", extras, session))
    print("  Trying the commands in a separate copy…")
    try:
        for finding in functions():
            note(finding)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        note(
            Finding(
                LOOK, "Functions", "They could not be tried.", clean(str(exc))[:200]
            )
        )
    finish(session, [f for f in found if f.mark in (BAD, LOOK)], interactive)


def finish(session, problems, interactive):
    print()
    if not problems:
        print("  ✓ Everything works.")
        return
    count = len(problems)
    print(f"  {count} thing{'s' * (count != 1)} to look at")
    for number, finding in enumerate(problems, 1):
        print(f"  {number}  {finding.title} · {finding.text}")
        if finding.advice:
            print("     " + finding.advice)
        if finding.fix and not interactive:
            print("     " + finding.fix)
    fixes = {str(n): f.fix for n, f in enumerate(problems, 1) if f.fix}
    if not fixes or not interactive:
        return
    choice = view.ask(
        f"Fix one now? {' or '.join(fixes)} · Enter to go back › "
    ).strip()
    if choice in fixes:
        session.command(fixes[choice])


def automatic():
    with suppress(OSError, ValueError):
        return os.path.lexists(home() / NAME)
    return False


def auto(value):
    path = home() / NAME
    if value == "on":
        flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
        os.close(os.open(path, flags, 0o600))
        print("  ✓ PatchDawn checks itself each time you open it.")
        print("  It is quick, stays on this computer and speaks only of problems.")
    else:
        with suppress(FileNotFoundError):
            path.unlink()
        print("  ✓ It no longer checks itself when you open it. /doctor still works.")


def opening(session):
    """The short check at the start. Say nothing when all is well."""
    if not automatic():
        return ""
    checks = (("Program", program), ("Your data", data), ("AI", server))
    found = [safely(title, check, session) for title, check in checks]
    problems = [f for f in found if f.mark in (BAD, LOOK)]
    if not problems:
        return "Doctor · all well"
    return f"Doctor · {problems[0].text} /doctor to see what to do"


def command(session, text, yes, details):
    text = " ".join(text.split()).casefold()
    if not text:
        run(session, yes)
    elif text == "details":
        details()
    elif text in ("auto on", "auto off"):
        auto(text.split()[1])
    elif text == "auto":
        print("  Check when opening · " + ("on" if automatic() else "off"))
        print("  /doctor auto on or /doctor auto off")
    else:
        raise ValueError(USAGE)
