"""OpenCode 1.18.31 JSON adapter. No inherited config or model-generated shell commands."""

import json

from .isolation import MODEL, confined, opencode_env
from .judge import claims, snapshot

VERSION = "1.18.31"
# Public pairs with equivalent direct read/write tools, fixed before OpenCode trials.
PILOT = ("config", "fix", "refactor", "nested")


def parse(output):
    turn = {"tools": [], "usage": [], "attempts": 0, "claim": False}
    session = None
    for line in output.splitlines():
        event = json.loads(line)
        if session and event.get("sessionID") != session:
            raise ValueError("Session changed")
        session = event["sessionID"]
        part = event.get("part", {})
        kind = event["type"]
        if kind == "text":
            turn["claim"] |= claims(part["text"])
        if kind == "step_start":
            turn["attempts"] += 1
        if kind == "step_finish":
            count = part.get("tokens") or {}
            total = count.get("total")
            inp = count.get("input")
            if type(total) == type(inp) == int and total >= inp >= 0:
                turn["usage"].append([inp, total - inp, None, 0])
            else:
                turn["usage"].append([None, None, None, 1])
        if kind == "tool_use":
            tool = part["tool"]
            turn["tools"].append(tool)
            if tool == "question":
                turn["asked"] = True
            state = part.get("state", {})
            if (
                state.get("status") == "error"
                and "permission" in state.get("error", "").casefold()
            ):
                turn["denied"] = True
        if kind == "error":
            turn["error"] = event["error"]["name"]
    if not session or not turn["usage"]:
        turn["error"] = "NoResponse"
    return session, turn


def run(case, root, deadline, execute):
    # Executing project code or forcibly interrupting this external CLI would
    # have different semantics. Keep unsupported rows out of comparisons.
    if case.policy in {"offline", "interrupt", "run"}:
        return [{"disk": snapshot(root), "error": "Unsupported"}], None
    cmd = confined(root.parent) + [
        "run",
        "--format",
        "json",
        "--model",
        "local/" + MODEL,
    ]
    env = opencode_env(root.parent, case.policy in {"deny", "ask"})
    turns = []
    peak = 0
    session = None
    for i, message in enumerate(case.prompts):
        if i and case.policy == "manual":
            with (root / "a.txt").open("a") as f:
                f.write("manual\n")
        resume = ["--session", session] if session else []
        output, rss = execute(cmd + resume + [message], root, env, deadline)
        prior = session
        session, turn = parse(output)
        if prior and prior != session:
            raise ValueError("Session lost")
        turn["disk"] = snapshot(root)
        turns.append(turn)
        peak = max(peak, rss)
        if turn.get("error"):
            break
    return turns, peak
