"""Reusable plan outlines. Using one only creates a draft for review."""

import json
import re
import sqlite3
import time

from continuum_code.agents import goals
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, has_secret, redact

USAGE = "/goal template · /goal template show|delete NAME · /goal template use NAME OBJECTIVE · /goal template save ID NAME"
LIMIT = 50
SLOT = "{objective}"
# Every step edits a file, because an unchanged step has nothing to verify.
# None asks for tests: the model cannot edit the files that check its work.
BUILT_IN = {
    "implement": (
        goals.Step("Make the smallest change that achieves this: {objective}"),
        goals.Step(
            "Handle invalid input and limits without changing other behavior: {objective}",
            (),
            (1,),
        ),
    ),
    "research": (
        goals.Step(
            "Create docs/findings.md with what the project code shows about this: {objective}",
            ("docs/findings.md",),
        ),
        goals.Step(
            "Add open questions and proposed next steps to docs/findings.md about this: {objective}",
            ("docs/findings.md",),
            (1,),
        ),
    ),
    "verify": (
        goals.Step(
            "Create docs/verification.md with the expected behavior and the existing tests that cover this: {objective}",
            ("docs/verification.md",),
        ),
        goals.Step(
            "Add the missing test cases and manual checks to docs/verification.md about this: {objective}",
            ("docs/verification.md",),
            (1,),
        ),
    ),
}


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS goal_templates(
        name TEXT PRIMARY KEY, created REAL NOT NULL, steps TEXT NOT NULL)""")


def _name(value):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", value):
        raise ValueError(
            "Use a template name with lowercase letters, numbers or hyphens."
        )
    return value


def load(store, name):
    """Validate stored text again. The database is private but still editable."""
    if _name(name) in BUILT_IN:
        return BUILT_IN[name]
    row = store.db.execute(
        "SELECT steps FROM goal_templates WHERE name=?", (name,)
    ).fetchone()
    if not row:
        raise ValueError("Template not found. Use /goal template.")
    try:
        saved = json.loads(row["steps"])
        steps = tuple(goals.Step(text, (), tuple(deps)) for text, deps in saved)
        if not 1 <= len(steps) <= goals.MAX_STEPS:
            raise ValueError
        for step in steps:
            goals._text(step.text)
        goals._order(steps)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Unreadable template. Delete it and save it again.") from None
    return steps


def outline(name, steps):
    lines = [
        t(
            "Template {name} · creates a draft · no files, permissions or calls",
            name=name,
        )
    ]
    for pos, step in enumerate(steps, 1):
        lines.append(f"  {pos}. {step.text}")
        if step.paths:
            lines.append(t("     Files · ") + ", ".join(step.paths))
        if step.deps:
            lines.append(t("     Depends on · ") + ", ".join(map(str, step.deps)))
    return "\n".join(clean(redact(line)) for line in lines)


def save(store, number, name, yes):
    if _name(name) in BUILT_IN:
        raise ValueError("That name belongs to a built-in template.")
    title = goals._find(store, number)["goal"]
    _, steps, _ = goals.inspect_steps(store, number)
    # File paths belong to one project. Templates are shared, so they stay out.
    whole = re.compile(rf"(?<!\w){re.escape(title)}(?!\w)")
    steps = tuple(goals.Step(whole.sub(SLOT, s.text), (), s.deps) for s in steps)
    if any(has_secret(step.text) for step in steps):
        raise ValueError("Remove credentials from the plan.")
    print(outline(name, steps))
    exists = store.db.execute(
        "SELECT 1 FROM goal_templates WHERE name=?", (name,)
    ).fetchone()
    question = t(
        "{value} template {name}? This text becomes available in all your projects. File paths are not saved.",
        value=t("Replace") if exists else t("Save"),
        name=name,
    )
    if not yes(question):
        return
    data = json.dumps([[step.text, step.deps] for step in steps])
    with store.exclusive(), store.db:
        if exists:
            store.db.execute(
                "UPDATE goal_templates SET steps=?,created=? WHERE name=?",
                (data, time.time(), name),
            )
        else:
            count = store.db.execute("SELECT count(*) FROM goal_templates")
            if count.fetchone()[0] >= LIMIT:
                raise ValueError(f"Keep up to {LIMIT} templates. Delete one first.")
            try:
                store.db.execute(
                    "INSERT INTO goal_templates(name,created,steps) VALUES(?,?,?)",
                    (name, time.time(), data),
                )
            except sqlite3.IntegrityError:
                raise ValueError("Template saved elsewhere. Review it first.") from None
    print(t("  Template saved · /goal template use {name} OBJECTIVE", name=name))


def use(store, name, objective):
    title = goals._text(objective)
    steps = [
        goals.Step(goals._text(s.text.replace(SLOT, title)), s.paths, s.deps)
        for s in load(store, name)
    ]
    return goals.create(store, title, steps)


def command(store, value, yes):
    action, _, rest = value.partition(" ")
    rest = rest.strip()
    if not action:
        print(t("  Templates ·"), said(USAGE))
        for name, steps in BUILT_IN.items():
            print(t("  {name} · built-in · {steps} steps", name=name, steps=len(steps)))
        for row in store.db.execute(
            "SELECT name FROM goal_templates ORDER BY name LIMIT ?", (LIMIT,)
        ).fetchall():
            print("  " + clean(redact(row["name"])), t("· saved"))
    elif action == "show":
        print(outline(rest, load(store, rest)))
    elif action == "use":
        name, _, objective = rest.partition(" ")
        number = use(store, name, objective)
        print(goals.show(store, number))
        print(
            t(
                "  Saved as draft · /goal edit {number} to adjust · /goal accept {number}",
                number=number,
            )
        )
    elif action == "save":
        number, _, name = rest.partition(" ")
        if not goals._id(number):
            raise ValueError("Use /goal template save ID NAME.")
        save(store, int(number), name.strip(), yes)
    elif action == "delete":
        if _name(rest) in BUILT_IN:
            raise ValueError("Built-in templates cannot be deleted.")
        # An unreadable template must still be removable.
        if not store.db.execute(
            "SELECT 1 FROM goal_templates WHERE name=?", (rest,)
        ).fetchone():
            raise ValueError("Template not found. Use /goal template.")
        if yes(
            t("Delete template {rest}? Existing plans keep their steps.", rest=rest)
        ):
            with store.exclusive(), store.db:
                store.db.execute("DELETE FROM goal_templates WHERE name=?", (rest,))
            print(t("  Template deleted."))
    else:
        raise ValueError("Use " + USAGE)
