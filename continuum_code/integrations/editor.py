"""PatchDawn inside an editor, over the Agent Client Protocol (ACP) version 1.

The editor starts `patchdawn acp` and exchanges JSON lines with it. It shows the
questions. PatchDawn keeps its own rules, tests, backups and file writes, and no
answer from the editor can approve more than the one question it was asked.
"""

import json
import os
import queue
import re
import secrets
import signal
import sqlite3
import sys
import threading
from io import StringIO
from pathlib import Path
from urllib.parse import unquote, urlsplit

from continuum_code.security import network
from continuum_code.terminal import accessibility
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import said, t
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean, redact

PROTOCOL = 1
FRAME = 8 * 1024 * 1024
SESSIONS = 16
SGR = re.compile(r"\x1b\[[0-9;]*m")
# Commands that need no typed answers, pickers or a full screen.
COMMANDS = tuple(
    "/" + name
    for name in [
        "apply",
        "away",
        "backups",
        "batch",
        "branch",
        "btw",
        "cancel",
        "check",
        "commit",
        "compact",
        "container",
        "context",
        "continue",
        "deps",
        "diff",
        "discard",
        "eval",
        "explain",
        "export",
        "files",
        "git",
        "goal",
        "help",
        "hints",
        "history",
        "index",
        "languages",
        "memory",
        "model",
        "new",
        "offline",
        "plan",
        "read",
        "refs",
        "replay",
        "resume",
        "rewind",
        "rollback",
        "rules",
        "skill",
        "skills",
        "status",
        "tasks",
        "test",
        "undo",
        "web",
        "why",
    ]
)
MODES = {
    "ask": ("Ask", "Every change waits for your approval"),
    "plan": ("Plan", "Read-only"),
}
OPTIONS = [
    {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
    {"optionId": "reject", "name": "Reject", "kind": "reject_once"},
]


class Refused(Exception):
    """A request that the protocol answers with an error."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Output(accessibility.ReaderOutput):
    """Turn printed lines into messages. Replies and code keep their exact text."""

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def isatty(self):
        return False

    def fileno(self):
        raise OSError("The editor owns this output.")

    def _send(self, line, end):
        line = SGR.sub("", line)
        # Two spaces keep status lines apart when the editor renders Markdown.
        self.editor.say(line + end if self.exact else line.strip() + "  " + end)

    def write(self, text):
        lines = (self.pending + text).split("\n")
        self.pending = lines.pop()
        for line in lines:
            self._send(line, "\n")
        return len(text)

    def flush(self):
        if self.pending:
            text, self.pending = self.pending, ""
            self._send(text, "")


class Editor:
    def __init__(self, source, target):
        self.source, self.target = source, target
        self.sending = threading.Lock()
        self.jobs = queue.Queue()
        self.sessions = {}
        self.replies = {}
        self.active = None
        self.cancelled = self.closing = self.ready = False
        self.counter = 0

    # Wire --------------------------------------------------------------------

    def send(self, message):
        data = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False)
        # A lone surrogate from a file name cannot be sent as UTF-8.
        raw = data.encode("utf-8", "replace") + b"\n"
        with self.sending:
            try:
                self.target.write(raw)
                self.target.flush()
            except (OSError, ValueError):
                self.closing = True

    def update(self, **fields):
        self.send(
            {
                "method": "session/update",
                "params": {"sessionId": self.active, "update": fields},
            }
        )

    def say(self, text):
        if self.active and text:
            self.update(
                sessionUpdate="agent_message_chunk",
                content={"type": "text", "text": text},
            )

    def interrupt(self):
        self.cancelled = True
        signal.pthread_kill(threading.main_thread().ident, signal.SIGINT)

    def _on_signal(self, *_):
        # A late signal must not stop the next request.
        if self.active:
            raise KeyboardInterrupt

    def listen(self):
        """Read messages in a second thread, so a request can be cancelled."""
        while True:
            line = self.source.readline(FRAME + 1)
            if not line or len(line) > FRAME:
                break
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                self.send({"id": None, "error": _error(-32700, "Invalid JSON.")})
                continue
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                self.send({"id": None, "error": _error(-32600, "Invalid request.")})
            elif "method" not in message:
                waiting = self.replies.pop(str(message.get("id")), None)
                if waiting:
                    waiting.put(message.get("result"))
            elif message["method"] == "session/cancel":
                target = _params(message).get("sessionId")
                if self.active and target == self.active:
                    self.interrupt()
            else:
                self.jobs.put(message)
        self.closing = True
        for waiting in list(self.replies.values()):
            waiting.put(None)
        if self.active:
            self.interrupt()
        self.jobs.put(None)

    # Questions ---------------------------------------------------------------

    def ask(self, question, approval):
        """Ask for one decision. Anything except a clear yes means no."""
        sys.stdout.flush()
        if not approval:
            raise ValueError(
                "This step needs typed answers. Open the project in a terminal with pd."
            )
        self.counter += 1
        call = f"question-{self.counter}"
        title = clean(
            redact(SGR.sub("", question).replace(t(" [y/N] ").strip(), ""))
        ).strip()
        session = self.sessions[self.active]
        pending = session.pending()
        edits = pending and re.search(
            r"(?i)\b(?:apply|undo|discard|aplicar|deshacer|descartar|revertir)\b", title
        )
        content = [{"type": "content", "content": {"type": "text", "text": title}}]
        for name, (old, new) in pending.items():
            path = str(session.root / name)
            content.append(
                {"type": "diff", "path": path, "oldText": old, "newText": new or ""}
            )
        tool = {
            "toolCallId": call,
            "title": title.split("\n")[0][:200],
            "kind": "edit" if edits else "execute",
            "status": "pending",
            "content": content,
            "locations": [{"path": str(session.root / name)} for name in pending],
        }
        self.update(sessionUpdate="tool_call", **tool)
        answer = queue.Queue()
        self.replies[call] = answer
        self.send(
            {
                "id": call,
                "method": "session/request_permission",
                "params": {
                    "sessionId": self.active,
                    "toolCall": tool,
                    "options": [dict(one, name=t(one["name"])) for one in OPTIONS],
                },
            }
        )
        allowed = False
        try:
            if self.closing:
                raise KeyboardInterrupt
            reply = answer.get()
            outcome = reply.get("outcome") if isinstance(reply, dict) else None
            allowed = (
                isinstance(outcome, dict)
                and outcome.get("outcome") == "selected"
                and outcome.get("optionId") == "allow"
                and not self.cancelled
            )
        finally:
            self.replies.pop(call, None)
            self.update(
                sessionUpdate="tool_call_update",
                toolCallId=call,
                status="completed" if allowed else "failed",
            )
        return "y" if allowed else ""

    def details(self, lines):
        sys.stdout.flush()
        text = SGR.sub("", "\n".join(lines))
        fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
        kind = "diff" if re.search(r"(?m)^@@ ", text) else ""
        self.say(f"\n{fence}{kind}\n{text}\n{fence}\n\n")

    # Methods -----------------------------------------------------------------

    def handle(self, method, params):
        if method == "initialize":
            self.ready = True
            return {
                "protocolVersion": PROTOCOL,
                "agentCapabilities": {
                    "loadSession": False,
                    "promptCapabilities": {
                        "image": False,
                        "audio": False,
                        "embeddedContext": True,
                    },
                },
                "agentInfo": {
                    "name": "patchdawn",
                    "title": "PatchDawn",
                    "version": VERSION,
                },
                "authMethods": [],
            }
        if not self.ready:
            raise Refused(-32600, "Send initialize first.")
        if method == "session/new":
            return self.new(params)
        if method not in ("session/set_mode", "session/prompt"):
            raise Refused(-32601, "Method not supported.")
        key = params.get("sessionId")
        if not isinstance(key, str) or key not in self.sessions:
            raise Refused(-32002, "Unknown session.")
        session = self.sessions[key]
        if method == "session/set_mode":
            mode = params.get("modeId")
            if mode not in MODES:
                raise Refused(-32602, "Unknown mode.")
            if session.pending():
                raise Refused(-32602, "Use /apply or /discard first.")
            session.mode = "plan" if mode == "plan" else "isolated"
            return {}
        return self.prompt(key, session, params)

    def new(self, params):
        from continuum_code.core.app import Session

        folder = params.get("cwd")
        if not isinstance(folder, str) or not Path(folder).is_absolute():
            raise Refused(-32602, "cwd must be an absolute path.")
        root = Path(folder).resolve()
        if not root.is_dir() or root in (Path.home().resolve(), Path("/")):
            raise Refused(-32602, "Open a project folder, not your home folder.")
        if len(self.sessions) >= SESSIONS:
            raise Refused(-32000, "Too many open sessions. Restart the agent.")
        session = Session(root)
        session.interactive = True
        key = "patchdawn-" + secrets.token_hex(8)
        self.sessions[key] = session
        return {
            "sessionId": key,
            "modes": {
                "currentModeId": "ask",
                "availableModes": [
                    {"id": mode, "name": t(name), "description": t(about)}
                    for mode, (name, about) in MODES.items()
                ],
            },
        }

    def commands(self, session):
        return {k: v for k, v in session.available_commands().items() if k in COMMANDS}

    def announce(self, key):
        """Editors expect the command list after they know the session."""
        self.active = key
        self.update(
            sessionUpdate="available_commands_update",
            availableCommands=[
                {"name": name[1:], "description": about, "input": {"hint": "arguments"}}
                for name, about in self.commands(self.sessions[key]).items()
            ],
        )
        self.active = None

    def prompt(self, key, session, params):
        text = _text(params.get("prompt"), session)
        command = text.split(None, 1)[0] if text.startswith("/") else ""
        mode = session.mode
        self.cancelled = False
        self.active = key
        try:
            if command and command not in self.commands(session):
                print(
                    t(
                        "{value} is not available here. Use pd instead.",
                        value=clean(command)[:40],
                    )
                )
            else:
                session.command(text)
        except KeyboardInterrupt:
            self.cancelled = True
            print(t("Stopped. Finished work is kept."))
        except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
            print("✗", clean(redact(said(exc))))
        finally:
            sys.stdout.flush()
            if session.mode != mode:
                # The editor offers no direct mode, so none can start here.
                session.mode = "plan" if session.mode == "plan" else "isolated"
                self.update(
                    sessionUpdate="current_mode_update",
                    currentModeId="plan" if session.mode == "plan" else "ask",
                )
            self.active = None
        return {"stopReason": "cancelled" if self.cancelled else "end_turn"}

    def run(self):
        signal.signal(signal.SIGINT, self._on_signal)
        threading.Thread(target=self.listen, daemon=True).start()
        while (message := self.jobs.get()) is not None and not self.closing:
            answer = {}
            try:
                answer["result"] = self.handle(message["method"], _params(message))
            except Refused as exc:
                answer["error"] = _error(exc.code, str(exc))
            except KeyboardInterrupt:
                answer["error"] = _error(-32800, "Cancelled.")
            except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
                answer["error"] = _error(-32603, clean(redact(str(exc)))[:500])
            if "id" in message:
                self.send({"id": message["id"], **answer})
            if message["method"] == "session/new" and "result" in answer:
                self.announce(answer["result"]["sessionId"])
        for session in self.sessions.values():
            session.mcp.close()
            session.store.db.close()
        return 0


def _error(code, message):
    return {"code": code, "message": message}


def _params(message):
    params = message.get("params")
    return params if isinstance(params, dict) else {}


def _mention(uri, session):
    parts = urlsplit(uri) if isinstance(uri, str) else None
    if not parts or parts.scheme != "file" or parts.netloc not in ("", "localhost"):
        raise Refused(-32602, "Only files of this project can be attached.")
    path = Path(unquote(parts.path)).resolve()
    if not path.is_relative_to(session.root):
        raise Refused(-32602, "This file is outside the project. It was not read.")
    name = path.relative_to(session.root).as_posix()
    return f'@"{name}"' if " " in name else "@" + name


def _text(blocks, session):
    """Join the message. Attached files become mentions that follow the exclusions."""
    if not isinstance(blocks, list):
        raise Refused(-32602, "Invalid prompt.")
    parts = []
    for block in blocks:
        kind = block.get("type") if isinstance(block, dict) else None
        if kind == "text" and isinstance(block.get("text"), str):
            parts.append(block["text"])
        elif kind == "resource_link":
            parts.append(_mention(block.get("uri"), session))
        elif kind == "resource" and isinstance(block.get("resource"), dict):
            parts.append(_mention(block["resource"].get("uri"), session))
        else:
            raise Refused(-32602, "Only text and project files are supported.")
    text = " ".join(part.strip() for part in parts if part.strip())
    if not text or len(text) > 32000:
        raise Refused(-32602, "Send 1 to 32000 characters.")
    return text


def main():
    network.guard()
    if sys.stdin.isatty():
        print(
            t(
                "This mode is for editors. Add `patchdawn acp` as an agent in one that "
                "supports the Agent Client Protocol. To chat here, type patchdawn."
            ),
            file=sys.stderr,
        )
        return 2
    # Keep the real pipes. Anything else that prints cannot corrupt the messages.
    source = os.fdopen(os.dup(0), "rb")
    target = os.fdopen(os.dup(1), "wb")
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.dup2(2, 1)
    os.close(null)
    editor = Editor(source, target)
    sys.stdin = StringIO()
    sys.stdout = Output(editor)
    view.remote(editor)
    try:
        return editor.run()
    finally:
        view.remote(None)
        sys.stdout = sys.__stderr__
