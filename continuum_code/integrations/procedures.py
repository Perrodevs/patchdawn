"""User-invoked text procedures. Every operation goes through the current session."""

import re
import shlex
from dataclasses import dataclass

from continuum_code.integrations import open_skills
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, has_secret

NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


@dataclass(frozen=True)
class Skill:
    prompt: str
    edit: bool = False

    @property
    def label(self):
        return t("edits follow current mode") if self.edit else t("read-only")


LEGACY_NAMES = {
    "revisar": "review",
    "pruebas": "tests",
    "explicar": "explain",
    "corregir": "fix",
}
BUILTINS = {
    "review": Skill(
        "Review the code. Prioritize reproducible errors, possible regressions and untested cases. Give a file, evidence and a concrete suggestion per finding. Distinguish observations from unverified details."
    ),
    "tests": Skill(
        "List concise test cases with inputs, expected results and the errors each would catch. Do not claim to have run tests."
    ),
    "explain": Skill(
        "Explain the main flow step by step using available files. Cite real functions and give an input and output example. Mention details the excerpt cannot confirm."
    ),
    "fix": Skill(
        "Fix the reported error with a minimal change. Preserve existing tests and explain the cause. Return the proposed edit for PatchDawn to verify.",
        True,
    ),
}


def validate_skill(name, prompt, *, stored=False):
    if (
        not NAME.fullmatch(name)
        or name in LEGACY_NAMES
        or (name in BUILTINS and not stored)
        or name in ("add", "show", "remove")
    ):
        raise ValueError(
            "Choose a different name of up to 32 lowercase letters, digits, - or _. Start with a letter."
        )
    if (
        not prompt.strip()
        or len(prompt) > 1200
        or not prompt.isprintable()
        or prompt.startswith("/")
        or has_secret(prompt)
    ):
        raise ValueError(
            "Use a text instruction without commands or secrets, up to 1200 characters."
        )


def find(db, name):
    if name in BUILTINS:
        return BUILTINS[name]
    # A 2.0.0 user could already own a skill named "review", "tests", etc.
    if name.startswith("personal:") and name[9:] in BUILTINS:
        name = name[9:]
    row = db.execute(
        "SELECT prompt,editable FROM skills WHERE name=?", (name,)
    ).fetchone()
    if row is None:
        raise ValueError("Unknown skill. See /skills.")
    validate_skill(name, row[0], stored=True)
    return Skill(row[0], bool(row[1]))


def names(db):
    return [
        *BUILTINS,
        *(
            "personal:" + r[0] if r[0] in BUILTINS else r[0]
            for r in db.execute("SELECT name FROM skills ORDER BY name")
            if NAME.fullmatch(r[0])
        ),
    ]


def _open(session, name):
    """A reviewed third-party skill, unless a skill of your own has that name."""
    if not name or name in names(session.store.db):
        return None
    return open_skills.pick(session, name)


def save(db, name, prompt, edit):
    validate_skill(name, prompt)
    with db:
        saved = db.execute(
            "INSERT OR IGNORE INTO skills(name,prompt,editable) VALUES (?,?,?)",
            (name, prompt, int(edit)),
        )
        if not saved.rowcount:
            raise ValueError("Name already taken. Choose another or use /skill remove.")


def skill_command(session, arg, confirm):
    db = session.store.db
    action, _, rest = arg.strip().partition(" ")
    rest = rest.strip()
    action = LEGACY_NAMES.get(action, action)
    if action in ("show", "remove"):
        rest = LEGACY_NAMES.get(rest, rest)
    if not action:
        print(t("  Skills · /skill name [task or file]"))
        for key in names(db):
            skill = find(db, key)
            source = t("built-in") if key in BUILTINS else t("personal")
            print(f"  {key:14} · {skill.label} · {source}")
        for line in open_skills.listing(session):
            print("  " + clean(line))
        print(t("  /skill show name [file] · /skill add name · /skill remove name"))
        print(t("  /skill run name script · third-party skills need your review first"))
        return
    if action == "run" and rest and "run" not in names(db):
        try:
            name, script, *arguments = shlex.split(rest)
        except ValueError:
            raise ValueError("Use /skill run NAME SCRIPT [ARGUMENTS].") from None
        if not (found := _open(session, name)):
            raise ValueError("Unknown third-party skill. See /skills.")
        open_skills.run_script(session, found, script, arguments, confirm)
        return
    name, _, detail = rest.partition(" ")
    if action == "show" and (found := _open(session, name)):
        open_skills.show(session, found, detail.strip())
        return
    if action == "remove" and not detail and (found := _open(session, name)):
        open_skills.forget(session, found, confirm)
        return
    if action not in ("add", "show", "remove") and (found := _open(session, action)):
        open_skills.use(session, found, rest, confirm)
        return
    if action == "add":
        validate_skill(rest, "instruction")
        print(t("  Personal skill for all projects on this computer. Omit private data."))
        prompt = console_view.ask(t("  Instruction › ")).strip()
        if not prompt:
            return
        validate_skill(rest, prompt)
        edit = confirm(t("Allow proposed edits when the current mode permits them?"))
        if open_skills.hidden(prompt):
            raise ValueError(t("Remove invisible characters before saving."))
        skill = Skill(prompt, edit)
        console_view.details([
            t("  Preview · personal skill for all projects on this computer"),
            f"  /skill {rest} · {skill.label}",
            t("  Full instruction follows. No scripts or extra permissions."),
            prompt,
        ])
        if not confirm(t("Install this exact skill?")):
            print(t("  Cancelled. No skill installed."))
            return
        save(db, rest, prompt, edit)
        print(
            t(
                "  ✓ Saved · /skill {rest} · {label}",
                rest=rest,
                label=Skill(prompt, edit).label,
            )
        )
        return
    if action in ("show", "remove"):
        skill = find(db, rest)
        print(f"  {clean(rest)} · {skill.label}\n  {clean(skill.prompt)}")
        if action == "remove":
            if rest in BUILTINS:
                raise ValueError("Built-in skills cannot be removed.")
            if confirm(t("Remove this personal skill from all your projects?")):
                with db:
                    result = db.execute(
                        "DELETE FROM skills WHERE name=? AND prompt=? AND editable=?",
                        (rest.removeprefix("personal:"), skill.prompt, int(skill.edit)),
                    )
                    if not result.rowcount:
                        raise ValueError(
                            "Skill changed in another session. Check /skills."
                        )
                print(t("  ✓ Removed ·"), rest)
        return
    skill = find(db, action)
    if action == "fix" and not rest:
        raise ValueError(
            "Describe the problem. Example · /skill fix The total adds instead of multiplying."
        )
    readonly = not skill.edit or session.mode == "plan"
    print(f"  ◇ {action} · {said('read-only' if readonly else session.mode)}")
    # Distinguish generated instructions from a user's own one-line decisions,
    # including when this prompt is replayed after an interruption.
    task = "Skill instructions\n" + skill.prompt
    if rest:
        task += "\nUser request · " + rest
    if session.pending() and readonly:
        task += (
            "\nReview the pending proposal without applying it. Proposed files · "
            + ", ".join(session.pending())
        )
    session.run(task, read_only=readonly)
