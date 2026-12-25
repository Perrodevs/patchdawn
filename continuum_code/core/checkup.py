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
from continuum_code.terminal.language import plural, said, t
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
                t("Program"),
                t("The installed copy is damaged."),
                t("Close PatchDawn and type patchdawn rollback, or install it again."),
            )
    return Finding(
        OK, t("Program"), t("PatchDawn {version} is complete.", version=VERSION)
    )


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
            t("Your data"),
            t("The file with your chats has an error. It was not changed."),
            t(
                "Copy the folder {folder} to a safe place before you go on.",
                folder=home(),
            ),
        )
    chats = db.execute("SELECT count(*) FROM chats").fetchone()[0]
    if session.preferences.blocked:
        return Finding(
            LOOK,
            t("Your data"),
            t("Your chats are fine, but your settings could not be read."),
            t("Your settings file was kept. The usual values are in use."),
        )
    free = shutil.disk_usage(home()).free
    if free < SPACE:
        return Finding(
            LOOK,
            t("Your data"),
            t(
                "Your chats are fine, but only {free:.1f} GB of disk is free.",
                free=free / 2**30,
            ),
            t("Free some space so chats and changes can be saved."),
        )
    return Finding(
        OK, t("Your data"), t("{chats} chats and your settings are fine.", chats=chats)
    )


def server(session):
    """See if the AI is there, without asking it anything."""
    model = session.model
    if model.provider not in LOCAL:
        return Finding(
            INFO,
            t("AI"),
            t(
                "{provider} is an online service. It was not contacted.",
                provider=clean(model.provider),
            ),
            t("Send a message to try it. You will see what is sent first."),
        )
    try:
        available = providers.models(model.provider)
    except ValueError:
        return Finding(
            BAD,
            t("AI"),
            t("{provider} does not answer.", provider=model.provider),
            t(
                "Open {provider} and start its server. Then choose an AI.",
                provider=model.provider,
            ),
            "/setup",
        )
    if model.name not in available:
        return Finding(
            BAD,
            t("AI"),
            t(
                "{provider} is open, but {name} is not there.",
                provider=model.provider,
                name=clean(model.name),
            )
            if available
            else t(
                "{provider} is open, but it has no AI model.", provider=model.provider
            ),
            t("Choose another AI.")
            if available
            else t("Download a model there first."),
            "/setup" if available else "/fit",
        )
    return Finding(OK, t("AI"), t("{name} is ready.", name=clean(model.name)))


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
            t("AI"),
            t("{name} is there, but it did not answer.", name=clean(model.name)),
            clean(said(exc))[:200],
            "/setup",
        )
    seconds = time.monotonic() - started
    if not reply.get("answer", "").strip():
        return Finding(
            BAD,
            t("AI"),
            t("The AI gave an empty answer."),
            t("Try another AI."),
            "/setup",
        )
    if seconds > 20:
        return Finding(
            LOOK,
            t("AI"),
            t(
                "{name} answers, but it took {seconds:.0f} seconds.",
                name=clean(model.name),
                seconds=seconds,
            ),
            t("A smaller AI can be faster on this computer."),
            "/tune",
        )
    return Finding(
        OK,
        t("AI"),
        t(
            "{name} answered in {seconds:.1f} seconds.",
            name=clean(model.name),
            seconds=seconds,
        ),
    )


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
            t("Privacy"),
            t(
                "Other computers on your network could use {servers}.",
                servers=t(" and ").join(found),
            ),
            t("Turn off network access in its server settings."),
        )
    return Finding(OK, t("Privacy"), t("Your AI is open only to this computer."))


def isolation(session):
    if problem := sandbox.problem():
        return Finding(
            LOOK,
            t("Safe tests"),
            t("This computer cannot run your code in isolation, so tests stay off."),
            said(problem),
        )
    return Finding(
        OK, t("Safe tests"), t("Your code can be tested in a separate copy.")
    )


def functions():
    """Yield one finding for each area, as the trial goes on."""
    for area, tried, failures in selftest.run():
        if failures:
            names = ", ".join(line for line, _ in failures[:4])
            yield Finding(
                BAD,
                t(area),
                t(
                    "{failed} of {tried} failed · {names}",
                    failed=len(failures),
                    tried=tried,
                    names=names,
                ),
                t(failures[0][1]),
            )
        else:
            yield Finding(OK, t(area), t("{tried} checked, all fine.", tried=tried))


def extras(session):
    """Other programs that only some functions need."""
    from continuum_code.execution import web_check
    from continuum_code.execution.runner import node_executable

    missing = []
    if not (web_check.PYTHON.is_file() and web_check.CHROME.is_file()):
        missing.append(t("Chrome with Playwright, to check web pages"))
    if not node_executable(session.root):
        missing.append(t("Node, to test JavaScript"))
    if missing:
        return Finding(INFO, "Extras", t("Optional, not here · ") + " · ".join(missing))
    return Finding(OK, "Extras", t("Web pages and JavaScript can be tested too."))


def connected(session):
    """Count what the person connected. Starting it needs their own yes."""
    from continuum_code.agents import fleet_machines
    from continuum_code.integrations.mcp import mcp_servers
    from continuum_code.integrations.nodes import nodes

    if waiting := fleet_machines.outdated(session):
        return Finding(
            LOOK,
            t("Connections"),
            t(
                "These computers no longer receive jobs from this project · {names}.",
                names=", ".join(fleet_machines.label(row[0]) for row in waiting),
            ),
            t("/fleet allow renews their permission or says what is missing."),
            "/fleet allow",
        )
    tools = len(mcp_servers.names(session.store))
    machines = len(nodes.providers_list(session.store.db))
    if not tools and not machines:
        return Finding(INFO, t("Connections"), t("You have not connected other tools."))
    return Finding(
        INFO,
        t("Connections"),
        t(
            "{tools} tools and {machines} other computers saved. They were not contacted.",
            tools=tools,
            machines=machines,
        ),
        t("/mcp list and /nodes show them."),
    )


def offline():
    if any("×" in line for line in network.report()):
        return Finding(
            BAD,
            "Internet",
            t("Offline mode is on, but something could still connect."),
            t("Close PatchDawn and open it again. /offline shows the details."),
        )
    return Finding(
        OK, "Internet", t("Offline mode is on and nothing can go out."), "", ""
    )


def internet():
    from continuum_code.knowledge import web

    failed = []
    for name, url in SITES:
        try:
            web.fetch(url, seconds=8)
        except (OSError, ValueError):
            failed.append(t(name))
    if failed:
        return Finding(
            LOOK,
            "Internet",
            t("No answer from ") + t(" or ").join(failed) + ".",
            t("Check your connection. Chatting with a local AI works without it."),
        )
    return Finding(OK, "Internet", t("Wikipedia and GitHub answer."))


def safely(title, check, *args):
    """A check that breaks is a finding too. It never closes the program."""
    try:
        return check(*args)
    except Exception as exc:  # noqa: BLE001 - the doctor must not break the program
        return Finding(
            LOOK, title, t("This could not be checked."), clean(said(exc))[:200]
        )


def show(finding):
    mark = finding.mark
    print(f"  {mark} {finding.title} · {finding.text}")


def run(session, yes):
    interactive = getattr(session, "interactive", False)
    print(t("  Doctor mode · checks everything and changes nothing of yours"))
    ask_web = (
        interactive
        and not network.active()
        and yes(t("Also check the internet? It opens wikipedia.org and github.com."))
    )
    found = []

    def note(finding):
        found.append(finding)
        show(finding)

    note(safely(t("Program"), program, session))
    note(safely(t("Your data"), data, session))
    ready = safely(t("AI"), server, session)
    if ready.mark == OK:
        with view.working(t("Trying your AI")):
            ready = safely(t("AI"), answer, session)
    note(ready)
    note(safely(t("Privacy"), exposed, session))
    note(safely(t("Safe tests"), isolation, session))
    if network.active():
        note(safely("Internet", offline))
    elif ask_web:
        with view.working(t("Trying the internet")):
            note(safely("Internet", internet))
    else:
        note(Finding(INFO, "Internet", t("Not checked.")))
    note(safely(t("Connections"), connected, session))
    note(safely("Extras", extras, session))
    print(t("  Trying the commands in a separate copy…"))
    try:
        for finding in functions():
            note(finding)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        note(
            Finding(
                LOOK,
                t("Functions"),
                t("They could not be tried."),
                clean(said(exc))[:200],
            )
        )
    finish(session, [f for f in found if f.mark in (BAD, LOOK)], interactive)


def finish(session, problems, interactive):
    print()
    if not problems:
        print(t("  ✓ Everything works."))
        return
    count = len(problems)
    print(plural(count, "  {count} thing to look at", "  {count} things to look at"))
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
        t("Fix one now? {choices} · Enter to go back › ", choices=t(" or ").join(fixes))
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
        print(t("  ✓ PatchDawn checks itself each time you open it."))
        print(t("  It is quick, stays on this computer and speaks only of problems."))
    else:
        with suppress(FileNotFoundError):
            path.unlink()
        print(
            t("  ✓ It no longer checks itself when you open it. /doctor still works.")
        )


def opening(session):
    """The short check at the start. Say nothing when all is well."""
    if not automatic():
        return ""
    checks = ((t("Program"), program), (t("Your data"), data), (t("AI"), server))
    found = [safely(title, check, session) for title, check in checks]
    problems = [f for f in found if f.mark in (BAD, LOOK)]
    if not problems:
        return t("Doctor · all well")
    return t("Doctor · {issue} /doctor to see what to do", issue=problems[0].text)


def command(session, text, yes, details):
    text = " ".join(text.split()).casefold()
    if not text:
        run(session, yes)
    elif text == "details":
        details()
    elif text in ("auto on", "auto off"):
        auto(text.split()[1])
    elif text == "auto":
        print(t("  Check when opening · ") + (t("on") if automatic() else t("off")))
        print(t("  /doctor auto on or /doctor auto off"))
    else:
        raise ValueError(t(USAGE))
