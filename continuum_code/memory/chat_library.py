"""Favorite, archived and branched chats.

Everything here lives in one table of its own. The original chat, its date and its
revision never change, so an earlier 10.x version opens the same chats and only
misses the marks.
"""

import json
import time
from datetime import datetime
from pathlib import Path

VIEWS = ("", "pending", "favorites", "archived")
PERIODS = ("", "today", "week", "month")
PERIOD_NAMES = {"today": "Today", "week": "Last 7 days", "month": "Last 30 days"}
MARKS = ("favorite", "archived")


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS chat_marks(
        chat INTEGER PRIMARY KEY, project TEXT NOT NULL,
        favorite INTEGER NOT NULL DEFAULT 0 CHECK(favorite IN (0,1)),
        archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
        parent INTEGER, entries INTEGER)""")


def since(period):
    if period == "today":
        return datetime.now().replace(hour=0, minute=0, second=0).timestamp()
    days = {"week": 7, "month": 30}.get(period)
    return time.time() - days * 86400 if days else 0


def marks(store, number):
    row = store.db.execute(
        "SELECT favorite,archived,parent,entries FROM chat_marks WHERE project=? AND chat=?",
        (store.key, number),
    ).fetchone()
    return dict(row) if row else dict.fromkeys((*MARKS, "parent", "entries"), 0)


def toggle(store, number, mark):
    """Turn a mark on or off and return its new state."""
    if mark not in MARKS:
        raise ValueError("Unknown mark.")
    with store.db:
        row = store.db.execute(
            f"""INSERT INTO chat_marks(chat,project,{mark})
                SELECT id,project,1 FROM chats WHERE id=? AND project=?
                ON CONFLICT(chat) DO UPDATE SET {mark}=1-{mark}
                WHERE project=excluded.project RETURNING {mark}""",
            (number, store.key),
        ).fetchone()
    if row is None:
        raise ValueError("Session not found here. Use /chats to choose a saved chat.")
    return bool(row[0])


def models(store):
    """Name the models used here, most recent first. Older chats did not keep it."""
    found = {}
    for row in store.db.execute(
        "SELECT history FROM chats WHERE project=? ORDER BY updated DESC,id DESC",
        (store.key,),
    ):
        if '"model"' in row["history"]:
            found.update(dict.fromkeys(used(json.loads(row["history"]))))
    return list(found)


def used(history):
    return {str(m["model"]) for m in history if m.get("model")}


def projects(store):
    """Folders with chats in this same profile. Names and dates, never messages."""
    found = []
    for row in store.db.execute(
        "SELECT project,count(*) AS n,max(updated) AS last FROM chats GROUP BY project ORDER BY last DESC"
    ):
        try:
            root, _, _, *profile = json.loads(row["project"])
        except (TypeError, ValueError):
            continue
        if "".join(map(str, profile)) == store.profile:
            here = row["project"] == store.key
            found.append((Path(str(root)), row["n"], row["last"], here))
    return found


def cut(history, number):
    """Keep a message with its reply, so the copy never ends in a question."""
    end = number
    while end < len(history) and history[end].get("role") != "user":
        end += 1
    return history[:end]


def branch(store, history):
    """Copy these messages to another chat. The original keeps every one of them."""
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        store.check_revision()
        number = store.db.execute(
            "INSERT INTO chats(project,updated,history,pending) VALUES(?,?,?,'{}')",
            (store.key, time.time(), json.dumps(history, ensure_ascii=False)),
        ).lastrowid
        # Copied requests must not reintroduce forgotten or superseded decisions.
        store.db.execute(
            "INSERT INTO decision_scans(project,chat,revision,entries) VALUES(?,?,0,?)",
            (store.key, number, len(history)),
        )
        store.db.execute(
            "INSERT INTO chat_marks(chat,project,parent,entries) VALUES(?,?,?,?)",
            (number, store.key, store.id, len(history)),
        )
    return number
