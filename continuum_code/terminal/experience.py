"""Order suggestions only. Command dispatch and permissions do not depend on this module."""

from continuum_code.memory.session_schema import location
from continuum_code.terminal.language import _choice, _save_choice, t

FILE = "experience"
VIEWS = ("beginner", "developer", "advanced")


def current():
    # No preference means the complete 12.4 layout, including after an upgrade.
    return _choice(location(), FILE, VIEWS)


def title():
    return {
        None: t("Original view"),
        "beginner": t("Beginner"),
        "developer": t("Development"),
        "advanced": t("Advanced"),
    }[current()]


def choose():
    from continuum_code.terminal import console_view

    print("  " + t("View · {name}", name=title()))
    for n, text in enumerate(
        (
            t("Beginner · chat and learn"),
            t("Development · code and test"),
            t("Advanced · agents and nodes"),
            t("Original view"),
        ),
        1,
    ):
        print(f"  {n}  {text}")
    print("  " + t("Only suggestions change."))
    value = console_view.ask(t("  View [Enter to cancel] › ")).strip()
    if not value:
        return
    if value not in ("1", "2", "3", "4"):
        raise ValueError(t("Choose 1, 2, 3 or 4."))
    _save_choice(
        FILE, (*VIEWS, "auto")[int(value) - 1], t("Unsafe view file. Nothing changed.")
    )
    print("  ✓ " + t("View · {name}", name=title()))


def hint():
    match current():
        case "beginner":
            return t("Ask a question · /help")
        case "developer":
            return t("/status · /context · /help")
        case "advanced":
            return t("/doctor · /resources · /help")
    return ""


def intro(session):
    if current() == "beginner":
        if getattr(getattr(session, "profile", None), "chat", False):
            return t("Ask a question. Use /chats to return later.")
        return t(
            "Start with /plan to read only. Check /diff before approving a change."
        )
    return t("View · {name}", name=title())


def shortcuts(session):
    """Respect the existing Companion restrictions and retain full help."""
    groups = {
        "beginner": [
            ("/help", t("First steps")),
            ("/setup", t("Choose your AI")),
            ("/chats", t("Open saved chats")),
            ("/study", t("Study your notes")),
        ],
        "developer": [
            ("/project", t("Switch folder")),
            ("/diff", t("Review changes")),
            ("/test", t("Run project tests")),
            ("/fleet", t("Queue work")),
            ("/status", t("Project status")),
            ("/context", t("Inspect context")),
        ],
        "advanced": [
            ("/agents", t("Ask specialists")),
            ("/nodes", t("Manage nodes")),
            ("/route", t("Choose models by task")),
            ("/permissions", t("Review permissions")),
            ("/doctor", t("Check it all")),
            ("/resources", t("Inspect resource use")),
        ],
    }
    available = session.available_commands()
    return [(cmd, hint) for cmd, hint in groups[current()] if cmd in available] + [
        ("/settings", t("Change view")),
        ("/help all", t("All commands")),
    ]
