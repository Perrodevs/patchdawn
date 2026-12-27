"""See what the next message carries, read it, pin it or leave it out.

Counts come from the same functions that build a request. Leaving something out
only changes what the model reads. The chat and the files stay as they are.
"""

import re
from dataclasses import dataclass, replace

from continuum_code.memory import context_window as window
from continuum_code.memory import personal_memory
from continuum_code.models import providers
from continuum_code.terminal import console_view as view
from continuum_code.terminal import picker
from continuum_code.terminal.language import said, t
from continuum_code.workspace import project_rules
from continuum_code.workspace.workspace import clean, redact

USAGE = (
    "Use /context, /context show PART, /context messages, /context pin|unpin N, "
    "/context exclude|include N, N-M or FILE, /context compact or /context undo."
)
RANGE = re.compile(r"([1-9]\d{0,5})(?:-([1-9]\d{0,5}))?")


@dataclass(frozen=True)
class Part:
    key: str
    label: str
    tokens: int
    text: str
    note: str = ""


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS context_left_out(
            project TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY(project,path))""")


def left_out(store):
    return {
        row["path"]
        for row in store.db.execute(
            "SELECT path FROM context_left_out WHERE project=?", (store.key,)
        )
    }


def sources(session, task=""):
    """Project files a chat request may quote. An exact @mention explains itself."""
    hidden = left_out(session.store)
    if not hidden:
        return session.files
    for match in re.finditer(r'(?<!\S)@(?:"([^"\n]+)"|([^\s#]+))', task):
        if (name := match[1] or match[2]) in hidden:
            raise ValueError(
                f"{clean(name)} is left out of the context. Use /context include {clean(name)}"
            )
    return {name: text for name, text in session.files.items() if name not in hidden}


def _messages(history):
    """Split the live conversation the way a request does."""
    pins, summary, rest = [], [], []
    for item in window.active(history):
        (
            summary if item.get("checkpoint") else pins if item.get("pinned") else rest
        ).append(item)
    return summary, pins, rest


def _dialogue(items):
    return "\n\n".join(f"{item['role']} · {item['content']}" for item in items)


def parts(session):
    """Every category of the next request, with its text and a token estimate."""
    limits = window.Budget.for_model(session.model)
    local = session.model.provider in providers.LOCAL
    profile, chat = session.profile, session.profile.chat
    count = limits.tokens
    bare = replace(profile, prompt="", preference="")
    base = providers.profile_system(bare, chat)
    found = [Part("rules", t("PatchDawn rules"), count(base), base)]
    if profile.instructions:
        found.append(
            Part(
                "profile",
                t("Profile ") + clean(profile.name),
                count(profile.instructions),
                profile.instructions,
            )
        )
    personal = personal_memory.text_for(session.store, session.model, limits)
    if personal:
        found.append(
            Part("personal", t("About you"), count(personal), personal, "/remember")
        )
    if local and not chat:
        files = sources(session)
        rules = project_rules.Rules(files, session.store)
        context, seen = providers.excerpts(files, "", "", limits)
        guide, sent, _ = providers.guidance(rules, seen, "", limits)
        if guide:
            context, seen = providers.excerpts(files, "", "", limits, guide=guide)
            found.append(
                Part(
                    "project", t("Project rules"), count(guide), guide, ", ".join(sent)
                )
            )
        hidden = left_out(session.store)
        note = t(
            "{seen} of {files} files · changes with your message",
            seen=len(seen),
            files=len(files),
        )
        if hidden:
            note += t(" · {hidden} left out", hidden=len(hidden))
        found.append(Part("files", t("Project files"), count(context), context, note))
    summary, pins, rest = _messages(session.history)
    for key, label, items in (
        ("summary", t("Summary"), summary),
        ("pinned", t("Pinned"), pins),
        ("messages", t("Messages"), rest),
    ):
        if items or key == "messages":
            note = (
                f"{len(items)}" if key != "summary" else t("/history has the originals")
            )
            found.append(Part(key, label, limits.cost(items), _dialogue(items), note))
    out = [i for i in session.history if i.get("excluded")]
    if out:
        found.append(Part("excluded", t("Left out"), 0, _dialogue(out), f"{len(out)}"))
    return limits, found


def bar(tokens, capacity, width=16):
    filled = min(width, -(-tokens * width // max(1, capacity))) if tokens else 0
    return "█" * filled + "░" * (width - filled)


def rows(session, *, wide=False):
    limits, found = parts(session)
    for part in found:
        percent = window.percentage(part.tokens, limits.capacity)
        yield (
            part.key,
            (f"{bar(part.tokens, limits.capacity, 12)} " if wide else "")
            + f"{part.label} · ~{part.tokens} ({percent}%)"
            + (f" · {clean(part.note)}" if part.note else ""),
        )


def show_part(session, name):
    _, found = parts(session)
    part = next((part for part in found if part.key == name), None)
    if part is None:
        raise ValueError("Choose a part · " + ", ".join(part.key for part in found))
    text = clean(redact(part.text)).strip() or "Empty"
    view.details([f"{part.label} · ~{part.tokens} tokens", "", *text.splitlines()])


def message_rows(session):
    """Newest first, since recent messages are the ones people change."""
    limits = window.Budget.for_model(session.model)
    live = {id(item) for item in window.active(session.history)}
    for number in range(len(session.history), 0, -1):
        item = session.history[number - 1]
        if item.get("checkpoint"):
            continue
        state = (
            t("left out")
            if item.get("excluded")
            else "pinned"
            if item.get("pinned")
            else t("in use")
            if id(item) in live
            else "summarized"
        )
        text = " ".join(clean(redact(item["content"])).split())[:120]
        yield (
            number,
            f"{number} · {state} · ~{limits.cost([item])} · {item['role']} · {text}",
        )


def _change(session, action, value):
    """Copy the history, change the marks and save it as the current view."""
    match = RANGE.fullmatch(value)
    if match is None:
        raise ValueError(USAGE)
    first, last = int(match[1]), int(match[2] or match[1])
    if not first <= last <= len(session.history):
        raise ValueError("Choose messages from /context messages.")
    history, changed = session.history.copy(), 0
    for index in range(first - 1, last):
        item = history[index]
        if item.get("checkpoint") or bool(item.get("excluded")) == (
            action == "exclude"
        ):
            continue
        if item.get("pinned"):
            raise ValueError(f"Message {index + 1} is pinned. Unpin it first.")
        history[index] = {k: v for k, v in item.items() if k != "excluded"}
        if action == "exclude":
            history[index]["excluded"] = True
        changed += 1
    if not changed:
        print(t("  Nothing to change there."))
        return
    covered = window.checkpoint_index(history)
    # Opening only the latest summary could reactivate an earlier one that
    # still quotes a now-excluded message. Keep unrelated older summaries.
    for index in range(first - 1, covered + 1):
        if history[index].get("checkpoint"):
            history[index] = dict(history[index], expanded=True)
    session.save_memory(history)
    label = t("left out of") if action == "exclude" else t("back in")
    print(
        t(
            "  {changed} message(s) {label} the context · the chat keeps everything",
            changed=changed,
            label=label,
        )
    )
    if covered >= first - 1:
        print(t("  The summary was opened again so it does not repeat them."))


def _files(session, action, name):
    store = session.store
    if session.profile.chat:
        raise ValueError("This profile reads no files. Choose a message number.")
    if action == "exclude" and name not in session.files:
        raise ValueError("Choose a message number or a name from /files.")
    if action == "include" and name not in left_out(store):
        raise ValueError(f"{clean(name)} is not left out.")
    with store.exclusive(), store.db as db:
        if action == "exclude":
            db.execute(
                "INSERT OR IGNORE INTO context_left_out VALUES(?,?)", (store.key, name)
            )
        else:
            db.execute(
                "DELETE FROM context_left_out WHERE project=? AND path=?",
                (store.key, name),
            )
    if action == "exclude":
        print(
            t("  {name} · left out of chat requests in this project", name=clean(name))
        )
        print(
            t("  Tests and /team still use it. To hide a file, list it in .agentignore")
        )
    else:
        print(t("  {name} · back in the context", name=clean(name)))


def choose_messages(session):
    """Pin or leave out messages without typing their numbers."""
    start = 0
    while True:
        listed = list(message_rows(session))
        chosen = picker.choose(
            t("Messages in this chat"),
            listed,
            actions={"p": "pin", "x": "exclude"},
            hint=t("Enter read · p pin · x leave out · again to undo · Esc back")
            if view.current_composer().width >= 66
            else t("Esc back · p pin · x leave out"),
            start=start,
        )
        if chosen is None or chosen[1] is None:
            return
        action, number = chosen
        start = next(i for i, row in enumerate(listed) if row[0] == number)
        item = session.history[number - 1]
        try:
            if action == "open":
                view.details(clean(redact(item["content"])).splitlines())
                view.ask(t("  Enter to go back › "), pager=True)
            elif action == "pin":
                pin(session, "unpin" if item.get("pinned") else "pin", str(number))
            else:
                action = "include" if item.get("excluded") else "exclude"
                _change(session, action, str(number))
        except ValueError as error:
            print("  ×", clean(said(error)))
            view.ask(t("  Enter to go back › "), pager=True)


def pin(session, action, value):
    number = int(value) if value.isdecimal() else 0
    if 0 < number <= len(session.history) and session.history[number - 1].get(
        "excluded"
    ):
        raise ValueError(f"Message {value} is left out. Include it first.")
    history, notice = window.memory_change(session.history, action, value)
    session.save_memory(history)
    print("  " + notice)


def panel(session):
    """Move through the categories. Reading one never changes it."""
    start = 0
    while True:
        limits, found = parts(session)
        used = sum(part.tokens for part in found)
        listed = list(rows(session, wide=view.current_composer().width >= 70))
        title = t(
            "Context · ~{used} of {capacity} · {used2}%",
            used=used,
            capacity=limits.capacity,
            used2=window.percentage(used, limits.capacity),
        )
        chosen = picker.choose(
            title,
            listed,
            actions={"m": "messages", "c": "compact"},
            hint=t("Enter read · m choose messages · c summarize · Esc close")
            if view.current_composer().width >= 60
            else t("Esc close · Enter read · m · c"),
            start=start,
        )
        if chosen is None:
            return
        action, key = chosen
        start = next((i for i, row in enumerate(listed) if row[0] == key), 0)
        if action == "messages":
            choose_messages(session)
        elif action == "compact":
            session.context_status(False, True)
            view.ask(t("  Enter to go back › "), pager=True)
        else:
            try:
                show_part(session, key)
                view.ask(t("  Enter to go back › "), pager=True)
            except KeyboardInterrupt:
                continue


def command(session, arg):
    action, _, value = arg.partition(" ")
    value = value.strip()
    if action == "summary" and not value:
        return window.show_summary(session.history)
    if action == "messages" and not value:
        if view.current_composer():
            return choose_messages(session)
        if not session.history:
            print(t("  This chat has no messages yet."))
        return view.details("  " + text for _, text in message_rows(session))
    if action == "show" and value:
        return show_part(session, value.casefold())
    if action in ("pin", "unpin") and value:
        return pin(session, action, value)
    if action in ("exclude", "include") and value:
        if RANGE.fullmatch(value):
            return _change(session, action, value)
        return _files(session, action, value)
    if action == "compact" and not value:
        return session.context_status(True, True)
    if action == "undo" and not value:
        history, notice = window.memory_change(session.history, "undo")
        session.save_memory(history)
        print("  " + notice)
        return
    raise ValueError(USAGE)
