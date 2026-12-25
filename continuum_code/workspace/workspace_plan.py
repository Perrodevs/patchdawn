"""Coordinate existing chat proposals without copying histories between projects."""

import ast
import json
from contextlib import ExitStack
from copy import copy
from graphlib import CycleError, TopologicalSorter

from continuum_code.agents.team import fingerprint, latest_check
from continuum_code.core import tasks
from continuum_code.memory.storage import Store
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, has_secret, snapshot, validate

USAGE = "/workspace plan ALIAS:CHAT ALIAS:CHAT … · /workspace check|diff|apply|apply-verified|recover|rollback ID"


def _number(text):
    if not text.isascii() or not text.isdigit() or len(text) > 18 or not int(text):
        raise ValueError(USAGE)
    return int(text)


def _tree(store, pending):
    files = snapshot(store.root)
    for name, (old, new) in pending.items():
        validate(store.root, name, old)
        if (
            files.get(name) != old
            or not isinstance(new, str)
            or has_secret(new)
            or len(new.encode()) > 100000
        ):
            raise ValueError("Restricted proposal. Review the source chat.")
        try:
            if name.lower().endswith(".py"):
                ast.parse(new)
            elif name.lower().endswith(".json"):
                json.loads(new)
        except (ValueError, SyntaxError, RecursionError) as exc:
            raise ValueError(f"Invalid proposed syntax in {clean(name)}.") from exc
        files[name] = new
    return fingerprint(files)


def _dependencies(links, alias):
    """Pin reachable edges, including intermediate aliases outside the plan."""
    result = {}
    todo = [alias]
    while todo:
        name = todo.pop()
        if name not in links:
            raise ValueError("A project is no longer registered.")
        if name not in result:
            result[name] = links[name]
            todo.extend(links[name])
    return result


def _order(links, names):
    try:
        # Include intermediate dependencies when two selected projects depend
        # on one another transitively, but never add an unselected chat.
        order = TopologicalSorter({**dict.fromkeys(names, ()), **links}).static_order()
        return [alias for alias in order if alias in names]
    except CycleError as exc:
        raise ValueError("Workspace dependency cycle.") from exc


def _validate_order(session, parts, strict=False):
    from continuum_code.workspace.multi_workspace import graph

    links = graph(session)
    # Several orders can satisfy a graph. Sorting again with the *output*
    # as the new input can reorder ties and reject an unchanged plan.
    remaining = {p["alias"] for p in parts}
    for part in parts:
        remaining.remove(part["alias"])
        dependencies = _dependencies(links, part["alias"])
        if remaining.intersection(dependencies):
            raise ValueError("Dependency order changed. Create a new plan.")
        if "requires" not in part:
            if strict:
                raise ValueError(
                    "Legacy plan lacks a dependency snapshot. Create a new plan."
                )
        elif part["requires"] != dependencies:
            raise ValueError("Dependencies changed. Create a new plan.")


def _proposal_task(store, history):
    task = tasks.proposal_id(history)
    if task is not None:
        if store.db.execute(
            "SELECT 1 FROM goal_steps WHERE task=?", (task,)
        ).fetchone():
            raise ValueError(
                "Goal proposals must be handled through /goal in their project."
            )
        row = tasks.find(store, task)
        if row["chat"] != store.id or row["state"] in ("cancelled", "reverted"):
            raise ValueError("Proposal task unavailable. Review /tasks in its project.")
    return task


def _plan(session, args):
    from continuum_code.workspace.multi_workspace import graph, project

    if not 2 <= len(args) <= 16:
        raise ValueError(USAGE)
    chats = {}
    for arg in args:
        alias, _, number = arg.partition(":")
        if not alias or alias in chats:
            raise ValueError("Select one pending chat per project.")
        chats[alias] = _number(number)
    parts = []
    links = graph(session)
    for alias in _order(links, chats):
        store = Store(project(session, alias), profile=session.store.profile)
        try:
            history, pending = store.load(chats[alias])
            if not pending:
                raise ValueError(f"No pending changes for {alias}.")
            if any(p["project"] == store.key for p in parts):
                raise ValueError("Select distinct project folders.")
            parts.append(
                {
                    "alias": alias,
                    "project": store.key,
                    "chat": store.id,
                    "rev": store.rev,
                    "files": list(pending),
                    "tree": _tree(store, pending),
                    "task": _proposal_task(store, history),
                    "requires": _dependencies(links, alias),
                }
            )
        finally:
            store.db.close()
    db = session.store.db
    with db:
        number = db.execute(
            "INSERT INTO workspace_plans(owner,parts) VALUES(?,?)",
            (session.store.key, json.dumps(parts)),
        ).lastrowid
    print(
        t(
            "  Plan {number} · dependency order · /workspace check {number} · /workspace diff {number}",
            number=number,
        )
    )
    for p in parts:
        print(
            t(
                "  {alias} · chat {chat} · {value}",
                alias=p["alias"],
                chat=p["chat"],
                value=clean(", ".join(p["files"])),
            )
        )


def _written(store, number, part):
    return store.db.execute(
        """SELECT c.* FROM changes c JOIN batches b ON b.change_id=c.id
           WHERE c.project=? AND c.chat=? AND b.batch=? AND c.state IN ('applied','undone')
           ORDER BY c.id DESC""",
        (store.key, part["chat"], f"workspace:{number}"),
    ).fetchall()


def _changes(store, number, part, undo):
    history, pending = store.load(part["chat"])
    written = _written(store, number, part)
    if undo:
        edits = []
        for row in written:
            if row["state"] == "undone":
                continue
            name = row["name"]
            latest = store.db.execute(
                "SELECT max(id) FROM changes WHERE project=? AND name=? AND state='applied'",
                (store.key, name),
            ).fetchone()[0]
            if latest != row["id"] or name in pending:
                raise ValueError(
                    "Newer edits conflict with rollback. Inspect /backups."
                )
            validate(store.root, name, row["new"])
            edits.append((name, row["new"], row["old"], row["id"]))
        note = "rollback"
    else:
        if (
            _proposal_task(store, history) != part["task"]
            or any(row["state"] == "undone" for row in written)
            or store.rev != part["rev"] + len(written)
            or [row["name"] for row in reversed(written)] + list(pending)
            != part["files"]
            or _tree(store, pending) != part["tree"]
        ):
            raise ValueError(
                "Plan changed or stale. Review /diff and create a new plan or roll back."
            )
        edits = [(name, old, new, None) for name, (old, new) in pending.items()]
        passed, tested = latest_check(history) or (None, None)
        note = (
            "tests passed"
            if passed is True and tested == part["tree"]
            else "tests failed or incomplete"
            if passed is False
            else "unverified"
        )
    if any(has_secret(text) for _, old, new, _ in edits for text in (old, new) if text):
        raise ValueError("Sensitive content. Review in the original project.")
    return note, edits


def _review(session, number, stores, parts, undo, write, strict=False):
    from continuum_code.workspace.multi_workspace import _identity, project

    if not undo:
        _validate_order(session, parts, strict)
    if write and session.mode == "plan":
        raise ValueError("Read-only mode. No workspace writes.")
    result = {}
    for part in parts:
        alias = part["alias"]
        store = stores[alias]
        if (
            _identity(project(session, alias, write=write), session) != store.key
            or store.key != part["project"]
        ):
            raise ValueError("Workspace folder changed. Review the plan.")
        if (
            write
            and store.key == session.store.key
            and part["chat"] != session.store.id
            and session.pending()
        ):
            raise ValueError(
                "Use /pause to preserve the active proposal before writing another chat."
            )
        result[alias] = _changes(store, number, part, undo)
        if strict and result[alias][0] != "tests passed":
            raise ValueError(
                f"{alias} needs passing tests for this exact snapshot. Review /workspace check {number}."
            )
    return result


def _check(session, number, parts):
    """Inspect every project without opening another store or reconciling its journal."""
    from continuum_code.workspace.multi_workspace import _members, _resolve

    order = " → ".join(p["alias"] for p in parts)
    print(
        t(
            "  Plan {number} · {order} · saved evidence only · no tests or writes",
            number=number,
            order=clean(order),
        )
    )
    editable = session.mode != "plan"
    if not editable:
        print(t("  Plan mode · writes disabled"))
    ready = verified = reversible = True
    applied = pending = 0
    members = _members(session)
    try:
        _validate_order(session, parts)
    except ValueError as exc:
        ready = False
        print(t("  Blocked ·"), clean(said(exc)))
    if any("requires" not in p for p in parts):
        verified = False
        print(t("  Legacy plan · create a new plan for verified application."))
    for part in parts:
        checked_rollback = False
        alias = part["alias"]
        access = members.get(alias, {}).get("access", "detached")
        print(
            t(
                "  {alias} · {access} · chat {chat}",
                alias=alias,
                access=access,
                chat=part["chat"],
            )
        )
        if access != "edit":
            editable = False
        try:
            # Store construction normally reconciles interrupted writes. A shallow
            # view shares only this connection for queries and keeps chat IDs local.
            store = copy(session.store)
            store.key = members.get(alias, {}).get("identity")
            if store.key != part["project"]:
                raise ValueError("Folder changed. Review its registration.")
            store.root = _resolve(store.key, session)
            if (
                store.key == session.store.key
                and part["chat"] != session.store.id
                and session.pending()
            ):
                editable = False
                print(
                    t("    Use /pause to preserve the current proposal before writing.")
                )
            if store.db.execute(
                "SELECT 1 FROM changes WHERE project=? AND state='writing'",
                (store.key,),
            ).fetchone():
                raise ValueError(
                    "Unfinished file journal. Reopen this project to reconcile it."
                )
            written = _written(store, number, part)
            count = sum(row["state"] == "applied" for row in written)
            applied += count
            print(
                t(
                    "    {count}/{files} applied · {value}",
                    count=count,
                    files=len(part["files"]),
                    value=clean(", ".join(part["files"])),
                )
            )
            if count:
                try:
                    _changes(store, number, part, True)
                except (ValueError, OSError) as exc:
                    reversible = False
                    print(t("    Rollback blocked ·"), clean(said(exc)))
            checked_rollback = True
            if len(written) != count:
                ready = False
                print(
                    t(
                        "    {value} rolled back · plan cannot be replayed",
                        value=len(written) - count,
                    )
                )
                continue
            note, edits = _changes(store, number, part, False)
            print(t("    {note} · {edits} pending", note=said(note), edits=len(edits)))
            pending += len(edits)
            verified &= note == "tests passed"
        except (OSError, ValueError) as exc:
            reversible &= checked_rollback
            ready = False
            print(t("    Blocked ·"), clean(said(exc)))
    if not editable:
        print(t("  Every project needs edit access outside Plan mode."))
    if editable and ready and pending:
        if not verified:
            print(
                t("  Verified apply unavailable. Check tests in the original projects.")
            )
        action = "apply-verified" if verified else "recover" if applied else "apply"
        print(
            t(
                "  Review remaining changes · /workspace {action} {number}",
                action=action,
                number=number,
            )
        )
    if editable and reversible and applied:
        print(t("  Review reversal · /workspace rollback {number}", number=number))


def _sync(session, stores):
    # Reload only acknowledgements for the active chat, never another chat's text.
    for store in stores.values():
        if store.key != session.store.key:
            continue
        session.verified = None
        session.undo = list(session.store.active())
        if session.store.id == store.id and store.id is not None:
            history, pending = session.store.load(store.id)
            session.history = history
            session.reset()
            for name, (old, new) in pending.items():
                if old is None:
                    session.base.pop(name, None)
                else:
                    session.base[name] = old
                session.files[name] = new
        else:
            session.refresh()


def _checkpoint(store, number, part, undo):
    """A crash may leave the file journal ahead of its proposal task."""
    if not part["task"]:
        return
    state, step = ("reverted", "reverted") if undo else ("completed", "applied")
    with store.db:
        # A partially applied proposal still has pending edits, even after
        # undoing its earlier writes. Never close it or revive a cancelled task.
        store.db.execute(
            """UPDATE tasks SET state=?,step=?,revision=?
               WHERE id=? AND project=? AND chat=? AND state!='cancelled'
               AND ?=(SELECT count(*) FROM changes c JOIN batches b ON b.change_id=c.id
                      WHERE c.project=tasks.project AND c.chat=tasks.chat
                      AND b.batch=? AND c.state=?)""",
            (
                state,
                step,
                part["rev"] + len(part["files"]),
                part["task"],
                store.key,
                part["chat"],
                len(part["files"]),
                f"workspace:{number}",
                "undone" if undo else "applied",
            ),
        )


def _execute(session, number, parts, stores, preview, undo, strict=False):
    from continuum_code.workspace.multi_workspace import _identity, project

    # Each project's Store shares the global writer lock. Its _commit and
    # recover methods journal and acknowledge each write, including on restart.
    with session.store.exclusive(), ExitStack() as stack:
        for part in parts:
            if part["task"] and not stack.enter_context(tasks.lease(part["task"])):
                raise ValueError("A proposal task is still running.")
        if _review(session, number, stores, parts, undo, True, strict) != preview:
            raise ValueError("Proposal changed during approval. No writes started.")
        try:
            for part in parts:
                alias = part["alias"]
                store = stores[alias]
                store.batch = f"workspace:{number}"
                for name, old, new, target in preview[alias][1]:
                    if (
                        _identity(project(session, alias, write=True), session)
                        != store.key
                    ):
                        raise ValueError("Workspace membership changed.")
                    try:
                        store._commit(name, old, new, target)
                    except BaseException:
                        store.recover()
                        raise
                    if not undo and not store.applied_event():
                        raise ValueError("Unconfirmed write. Inspect /backups.")
                    print(
                        f"  {alias} · {said('reverted' if undo else 'applied')} · {clean(name)}"
                    )
        except BaseException:
            print(
                t(
                    "  Interrupted · /workspace {value} {number} · /workspace rollback {number}",
                    value="apply-verified" if strict else "recover",
                    number=number,
                )
            )
            raise
        finally:
            try:
                for part in parts:
                    _checkpoint(stores[part["alias"]], number, part, undo)
            finally:
                _sync(session, stores)


def command(session, arg, yes):
    from continuum_code.core.app import show_diff
    from continuum_code.workspace.multi_workspace import project

    action, *args = arg.split()
    db = session.store.db
    if action == "check":
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workspace_plans'"
        ).fetchone():
            raise ValueError("Unknown plan. Use /workspace plan.")
    else:
        db.execute("""CREATE TABLE IF NOT EXISTS workspace_plans(
            id INTEGER PRIMARY KEY, owner TEXT NOT NULL, parts TEXT NOT NULL)""")
    if action == "plan":
        if args:
            return _plan(session, args)
        print("  " + said(USAGE))
        for row in db.execute(
            "SELECT id,parts FROM workspace_plans WHERE owner=? ORDER BY id DESC LIMIT 20",
            (session.store.key,),
        ):
            print(
                t("  Plan"),
                row["id"],
                "·",
                clean(" → ".join(p["alias"] for p in json.loads(row["parts"]))),
            )
        return
    if (
        action
        not in ("check", "diff", "recover", "apply", "apply-verified", "rollback")
        or len(args) != 1
    ):
        raise ValueError(USAGE)
    number = _number(args[0])
    row = db.execute(
        "SELECT parts FROM workspace_plans WHERE id=? AND owner=?",
        (number, session.store.key),
    ).fetchone()
    if not row:
        raise ValueError("Unknown plan. Use /workspace plan.")
    parts = json.loads(row[0])
    if action == "check":
        return _check(session, number, parts)
    undo = action == "rollback"
    strict = action == "apply-verified"
    write = action != "diff"
    if undo:
        parts.reverse()
    with ExitStack() as stack:
        stores = {}
        for part in parts:
            alias = part["alias"]
            store = Store(
                project(session, alias, write=write), profile=session.store.profile
            )
            stack.callback(store.db.close)
            stores[alias] = store
        preview = _review(session, number, stores, parts, undo, write, strict)
        active = []
        for alias, (note, edits) in preview.items():
            print(
                t(
                    "  {alias} · {root} · {note} · {edits} files",
                    alias=alias,
                    root=clean(stores[alias].root),
                    note=note,
                    edits=len(edits),
                )
            )
            for name, old, new, _ in edits:
                show_diff(name, old, new)
            if edits:
                active.append(alias)
        if not write or (not active and action in ("apply", "apply-verified")):
            return
        for alias in active:
            if not yes(
                t(
                    "{value} plan {number} in {alias} · {value2}?",
                    value=t("Roll back") if undo else t("Apply"),
                    number=number,
                    alias=alias,
                    value2=preview[alias][0],
                )
            ):
                print(t("  Declined. No writes started."))
                return
        _execute(session, number, parts, stores, preview, undo, strict)
