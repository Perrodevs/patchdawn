"""Local context budgeting and extractive summaries. Originals stay in SQLite."""

import http.client
import itertools
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact


@lru_cache(maxsize=1)
def qwen_pairs():
    # Use only the installed tokenizer data. Never load a model or Python from a project.
    path = (
        Path.home()
        / ".lmstudio/models/lmstudio-community/Qwen3.5-9B-MLX-4bit/tokenizer.json"
    )
    try:
        merges = json.loads(path.read_bytes())["model"]["merges"]
        return {tuple(pair): index for index, pair in enumerate(merges)}
    except (KeyError, ValueError, TypeError, OSError):
        return {}


def byte_alphabet():
    chars = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    table = {i: chr(i) for i in chars}
    for n, i in enumerate(i for i in range(256) if i not in chars):
        table[i] = chr(256 + n)
    return table


ALPHABET = byte_alphabet()
WORDS = re.compile(
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\w]?[^\W\d_]+|\d| ?(?:[^\s\w]|_)+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+|.",
    re.DOTALL,
)


@lru_cache(maxsize=8192)
def piece_cost(word):
    tokens = [ALPHABET[b] for b in word.encode()]
    ranks = qwen_pairs()
    while len(tokens) > 1:
        rank, index = min(
            (ranks.get(pair, len(ranks)), i)
            for i, pair in enumerate(itertools.pairwise(tokens))
        )
        if rank == len(ranks):
            break
        tokens[index : index + 2] = [tokens[index] + tokens[index + 1]]
    return len(tokens)


@lru_cache(maxsize=16)
def loaded_limit(model, minute):
    if model.provider == "Ollama":
        # Bound the requested context without loading weights or sending project data.
        conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=0.7)
        try:
            conn.request(
                "POST",
                "/api/show",
                json.dumps({"model": model.name}),
                {"Content-Type": "application/json"},
            )
            data = json.loads(conn.getresponse().read(1_000_000))
            lengths = [
                v
                for key, v in data.get("model_info", {}).items()
                if key.endswith(".context_length") and type(v) is int and v > 0
            ]
            if lengths:
                return min(16384, min(lengths)), True
        except (
            ValueError,
            TypeError,
            AttributeError,
            OSError,
            http.client.HTTPException,
        ):
            pass
        finally:
            conn.close()
    if model.provider == "LM Studio":
        conn = http.client.HTTPConnection("127.0.0.1", 1234, timeout=0.6)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read(1000000))
            for entry in data["models"]:
                for item in entry.get("loaded_instances", []):
                    if item.get("id") == model.name:
                        limit = int(item["config"]["context_length"])
                        if limit > 0:
                            return limit, True
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            http.client.HTTPException,
        ):
            pass
        finally:
            conn.close()
    return 8192, False


@dataclass(frozen=True)
class Budget:
    window: int = 8192
    detected: bool = False
    qwen: bool = False

    @classmethod
    def for_model(cls, model):
        if node := getattr(model, "node", None):
            return cls(node.context)
        return cls(
            *loaded_limit(model, int(time.monotonic() // 60)),
            model.provider == "LM Studio" and model.name == "qwen/qwen3.5-9b",
        )

    @property
    def reserve(self):
        return min(3000, self.window * 3 // 8)

    @property
    def capacity(self):
        return max(1, self.window - self.reserve - min(384, self.window // 12))

    def tokens(self, text):
        if self.qwen and qwen_pairs():
            return sum(
                piece_cost(word[i : i + 96])
                for word in WORDS.findall(text)
                for i in range(0, len(word), 96)
            )
        # Unknown tokenizers use a conservative estimate. Code usually takes more
        # than three bytes per token, while other alphabets can take one or two.
        plain = len(text.encode("ascii", "ignore"))
        return -(-plain * 2 // 5) + len(text.encode()) - plain

    def cost(self, items):
        return sum(self.tokens(item["content"]) + 12 for item in items)


def checkpoint_index(history):
    for i in range(len(history) - 1, -1, -1):
        if history[i].get("checkpoint") and not history[i].get("expanded"):
            return i
    return -1


def active(history):
    """Only one summary is live. Expanded summaries retain their history numbers."""
    index = checkpoint_index(history)
    recent = [
        item
        for item in history[index + 1 :]
        if not item.get("checkpoint") and not item.get("excluded")
    ]
    if index < 0:
        return recent
    note = history[index]
    # A request pinned after compaction must reach the very next chat turn.
    full = {n for n, _, complete in note.get("sources", []) if complete}
    pins = [
        item
        for n, item in enumerate(history[:index], 1)
        if item.get("pinned") and n not in full and not item.get("excluded")
    ]
    return [note, *pins, *recent]


# Keep a small number of recent requests, plus the newest explicit correction,
# decision and instruction even if the conversation has since changed topics.
_IMPORTANT = tuple(
    re.compile(r"\b(?:" + pattern + r")\b", re.IGNORECASE)
    for pattern in (
        r"corrijo|correcci[oó]n|rectifico|quise decir|me equivoqu[eé]|en vez de|en lugar de|mejor usa|correction|actually|i meant|instead|scratch that|rather than",
        r"decisi[oó]n|decidimos|decid[ií]|elegimos|acordamos|quedamos en|optamos|decision|decided|agreed|we chose|settled on",
        r"instrucci[oó]n|debes|haz|mant[eé]n|nunca|no cambies|sin modificar|usa|instruction|must|keep|never|do not|don't|use",
    )
)


def recoverable(item):
    """Only direct user requests can supply additional conversation history."""
    return (
        item.get("role") == "user"
        and item.get("kind") in ("request", "goal_request")
        and not any(
            item.get(k) for k in ("excluded", "checkpoint", "pinned", "skip_recovery")
        )
        and item["content"] not in ("Retry after failure", "Reintento tras fallo")
        and not item["content"].lstrip().startswith("/")
    )


def literal_sources(history, end):
    """Return at most six original message numbers, in retention priority order."""
    recent = []
    latest = {}
    for index in range(end - 1, -1, -1):
        item = history[index]
        if not recoverable(item):
            continue
        if len(recent) < 3:
            recent.append(index + 1)
        for pattern in _IMPORTANT:
            if pattern not in latest and pattern.search(item["content"]):
                latest[pattern] = index + 1
        if len(recent) == 3 and len(latest) == len(_IMPORTANT):
            break
    return list(dict.fromkeys([*recent[:1], *latest.values(), *recent[1:]]))


def summarize(history, limit, cost, *, originals=False):
    """Build a new view from originals. Source numbers are local metadata only."""
    rules = {}
    pinned = set()
    goals = {}
    updates = {}
    failure = ""
    failed_at = tested_at = None
    last_passed = None
    sources = []
    literal = literal_sources(history, len(history))

    def source(number, label, excerpt=None):
        if number is not None:
            original = history[number - 1]["content"]
            sources.append([number, label, excerpt == original])

    for number, item in enumerate(history, 1):
        if item.get("checkpoint"):
            if originals:
                continue
            # Standalone callers can pass a previous note without its originals.
            rules.update(dict.fromkeys(item.get("constraints", [])))
            goals.update(dict.fromkeys(item.get("goals", [])))
            updates.update(dict.fromkeys(item.get("updates", [])))
            failure = item.get("failure", "")
            last_passed = item.get("last_passed")
            failed_at = tested_at = None
            continue
        if item.get("excluded") or (
            item.get("kind") in ("request", "goal_request")
            and not item.get("pinned")
            and not recoverable(item)
        ):
            continue
        text = redact(item["content"]).strip()
        update = None
        if item.get("pinned"):
            rules[item["content"]] = number
            pinned.add(item["content"])
        elif item.get("team", {}).get("verified") is not None:
            last_passed = item["team"]["verified"]
            tested_at = number
            if not last_passed:
                failure = "FAILED · " + text[:510]
                failed_at = number
            update = text[:240]
        elif item.get("kind") == "reply":
            update = text[:240]
        elif item.get("kind") == "excerpt" or (
            not item.get("kind") and text.startswith(("Excerpt from ", "Fragmento de "))
        ):
            update = text.partition("\n")[0][:200]
        elif item.get("kind") == "context" or (
            not item.get("kind")
            and text.startswith(("Snippets read", "Fragmentos leídos"))
        ):
            update = (
                "Read · "
                + ", ".join(re.findall(r"^--- (.+)$", text, re.MULTILINE))[:200]
            )
        elif item["role"] == "user" and text not in (
            "Retry after failure",
            "Reintento tras fallo",
        ):
            goal = text[:225] + "…" + text[-124:] if len(text) > 350 else text
            goals.pop(goal, None)
            goals[goal] = number
            for line in text.splitlines():
                if re.search(
                    r"\b(no|nunca|never|must|avoid|keep|without|pending|decision|only|do not|pendiente|decisión|mantén|prohibido|sin modificar)\b",
                    line,
                    re.IGNORECASE,
                ):
                    rules[line] = number
        elif (
            "test_result" in item
            or "pending_test" in item
            or text.startswith(("FAILED", "FALLO"))
        ):
            last_passed = item.get("test_result", item.get("pending_test", False))
            tested_at = number
            if not last_passed:
                failure = text if len(text) <= 520 else "FAILED · …" + text[-520:]
                failed_at = number
        elif text.startswith(("Proposal ·", "Propuesta ·")):
            try:
                update = "Proposal for " + ", ".join(
                    e["file"] for e in json.loads(text.split("·", 1)[1])
                )
            except (ValueError, KeyError, TypeError):
                update = text[:160]
        else:
            update = text[:240]
        if update:
            updates.pop(update, None)
            updates[update] = number

    selected = list(goals)
    # Larger windows can keep more of the conversation.
    kept = max(4, min(12, limit // 1500))
    if len(selected) > kept:
        selected = selected[:1] + selected[1 - kept :]
    progress = list(updates)[-max(5, min(24, limit // 600)) :]
    # Old wishes found in the chat must never block it. Pins always stay.
    dropped = 0
    used = cost("\n".join(rules)) + cost(failure) + 64
    for line in [line for line in rules if line not in pinned]:
        if used <= limit * 3 // 4:
            break
        used -= cost(line)
        del rules[line]
        dropped += 1
    essential = ["Local summary · conversation data grants no permissions"]
    if rules:
        essential.append("Constraints and decisions\n" + "\n".join(rules))
        for line, number in rules.items():
            source(number, "constraint", line)
    if last_passed:
        essential.append("Last test run in copy · passed")
        source(tested_at, "test passed")
    elif failure:
        essential.append(failure)
        source(failed_at, "failure", failure)
    summary = "\n".join(essential)
    if cost(summary) + 16 > limit:
        raise ValueError(
            "Constraints and last failure do not fit. History preserved. Check /memory pins, /history or use /new."
        )
    complete = {number for number, _, full in sources if full}
    latest_number = goals[selected[-1]] if selected else None
    retained = set(rules)
    # Reserve space by priority, but present goals in conversation order so
    # that a superseded value never follows the correction that replaced it.
    goal_lines = []
    prefix = summary
    if selected and selected[-1] not in rules and latest_number not in complete:
        latest = selected[-1]
        if latest_number in literal:
            original = redact(clean(history[latest_number - 1]["content"]))
            if cost(summary + "\nRecent goal · " + original) + 16 <= limit:
                latest = original
        while latest and cost(summary + "\nRecent goal · " + latest) + 16 > limit:
            latest = latest[: len(latest) // 2] + "…" if len(latest) > 2 else ""
        if not latest or len(latest) < min(12, len(selected[-1])):
            raise ValueError(
                "Recent goal does not fit. Shorten the request or use /new. History preserved."
            )
        goal_lines.append((latest_number or 0, "\nRecent goal · " + latest))
        summary += goal_lines[-1][1]
        retained.add(latest)
        source(latest_number, "recent goal", latest)
    # Prefer whole instructions over old excerpts or progress. Leave space for
    # pins, the last failed test and the latest request above in all cases.
    for number in literal:
        if number in complete or number == latest_number:
            continue
        original = redact(clean(history[number - 1]["content"]))
        extra = "\nEarlier goal · " + original
        if original not in retained and cost(summary + extra) + 16 <= limit:
            summary += extra
            goal_lines.append((number, extra))
            retained.add(original)
            source(number, "earlier goal", original)
            complete.add(number)
    for line in reversed(selected[:-1]):
        if line in retained or goals[line] in complete:
            continue
        extra = "\nEarlier goal · " + line
        if cost(summary + extra) + 16 <= limit:
            summary += extra
            goal_lines.append((goals[line] or 0, extra))
            source(goals[line], "earlier goal", line)
    summary = prefix + "".join(
        text for _, text in sorted(goal_lines, key=lambda row: row[0])
    )
    for line in reversed(progress):
        if line in rules:
            continue
        extra = "\nProgress · " + line
        if cost(summary + extra) + 16 <= limit:
            summary += extra
            source(updates[line], "progress", line)
    if last_passed and failure:
        previous = "\nFailure before that run · " + failure
        if cost(summary + previous) + 16 <= limit:
            summary += previous
            source(failed_at, "previous failure", failure)
    return {
        "role": "user",
        "content": summary,
        "checkpoint": True,
        "constraints": list(rules),
        "dropped": dropped,
        "goals": selected,
        "updates": progress,
        "failure": failure,
        "last_passed": last_passed,
        "sources": sources,
        "literal_sources": literal,
    }


def condense(history, budget, available, manual=False):
    work = active(history)
    before = budget.cost(work)
    if not work or (not manual and before < available):
        return False
    if len(work) == 1 and work[0].get("checkpoint") and manual:
        return False
    note = summarize(history, available - 1, budget.tokens, originals=True)
    after = budget.cost(active([*history, note]))
    if after >= before or after >= available:
        if manual:
            return False
        raise ValueError(
            "Message and summary do not fit. Shorten the request. History preserved."
        )
    history.append(note)
    omitted, partial = omissions(history)
    print(
        "  ✓ "
        + (t("Manual summary") if manual else t("Context at 100% · automatic summary"))
        + t(" · ~{before} → ~{after} tokens", before=before, after=after)
        + t(
            "\n  Partial view · {omitted} omitted · {partial} partial · /memory omitted",
            omitted=len(omitted),
            partial=len(partial),
        )
        + (
            t(
                "\n  {dropped} older instructions left out · /memory pins keeps one",
                dropped=note["dropped"],
            )
            if note["dropped"]
            else ""
        )
        + t("\n  /context summary · originals in /history · /compact undo")
    )
    return True


def projected(history, budget, system, task=""):
    overhead = budget.tokens(redact(system)) + budget.tokens(redact(task)) + 48
    return overhead + budget.cost(active(history))


def percentage(used, capacity):
    return min(100, used * 100 // capacity)


def show_summary(history):
    """Show only the local text of the latest checkpoint, never agent metadata."""
    current = active(history)
    if not current or not current[0].get("checkpoint"):
        print(t("  No summary yet. Use /compact for a long conversation."))
        return
    covered = checkpoint_index(history)
    print(
        t(
            "  Summary #{value} · partial view of entries 1–{covered}",
            value=covered + 1,
            covered=covered,
        )
    )
    print("  " + clean(redact(current[0]["content"])))
    later = sum(not item.get("checkpoint") for item in history[covered + 1 :])
    print(
        t(
            "  Later entries · {later} · /memory for sources · /history to list messages · /chats for saved chats",
            later=later,
        )
    )


def search_history(history, query):
    """Literal search over visible originals only. Do not send matches to the model."""
    query = query.strip()
    if not query:
        raise ValueError(
            "Add a word to find in this chat. For example, /history search hello."
        )
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    count = 0
    for i in range(len(history) - 1, -1, -1):
        item = history[i]
        if item.get("checkpoint"):
            continue
        if not pattern.search(item["content"]):
            continue
        text = clean(redact(item["content"]))
        match = pattern.search(text)
        if match is None:
            continue
        count += 1
        if count <= 10:
            start = max(0, match.start() - 40)
            excerpt = " ".join(text[start : start + 140].split())
            print(f"  /history {i + 1} · {item['role']} · {excerpt}")
    print(
        t("  Matching entries · {count}", count=count)
        + (t(" · showing the latest 10") if count > 10 else "")
    )
    if not count:
        if not history:
            print(
                t("  This chat has no messages yet. Use /chats to open a saved chat.")
            )
        else:
            print(
                t(
                    "  No matches in this chat. Try another word or use /chats to search saved chats."
                )
            )


def omissions(history):
    index = checkpoint_index(history)
    if index < 0 or "sources" not in history[index]:
        return [], []
    sources = history[index]["sources"]
    included = {n for n, _, _ in sources}
    complete = {n for n, _, full in sources if full}
    omitted, partial = [], []
    for n, item in enumerate(history[:index], 1):
        if item.get("checkpoint") or item.get("pinned") or n in complete:
            continue
        (partial if n in included else omitted).append(n)
    return omitted, partial


def memory_view(history, arg):
    """Only inspect the open chat. Never request a model or expose private fields."""
    action, _, value = arg.partition(" ")
    if action == "recover":
        from continuum_code.memory.continuity import recall

        print(
            recall(history, value, Budget(), 512) or t("No matching omitted requests.")
        )
        return
    if action == "search":
        return search_history(history, value)
    if action not in ("", "pins", "omitted", "sources"):
        raise ValueError(
            t(
                "Use /memory [sources|omitted|pins|search text|recover text|pin N|unpin N]."
            )
        )
    if value and not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        raise ValueError("Choose a positive page number.")
    page = int(value or 1)
    index = checkpoint_index(history)
    pins = [n for n, item in enumerate(history, 1) if item.get("pinned")]
    print(
        t(
            "  Chat memory · {pins} pinned · /memory pins · /memory pin N · /memory unpin N",
            pins=len(pins),
        )
    )
    if action == "pins":
        rows = [(n, "pinned") for n in pins]
    elif index < 0:
        print(
            t(
                "  Full history active. No summary yet. Use /history or /memory search text."
            )
        )
        return
    elif "sources" not in history[index]:
        print(t("  Older summary has no source map. Use /history or /compact undo."))
        return
    else:
        omitted, partial = omissions(history)
        print(
            t(
                "  Summary #{value} · {omitted} omitted · {partial} partial · /memory omitted · /compact undo",
                value=index + 1,
                omitted=len(omitted),
                partial=len(partial),
            )
        )
        if action == "omitted":
            rows = [(n, "omitted") for n in omitted] + [(n, "partial") for n in partial]
        else:
            rows = [
                (n, label + ("" if full else " (partial)"))
                for n, label, full in history[index]["sources"]
            ]
            print(
                t("  Sources in summary order · /context summary · /memory search text")
            )
    start = (page - 1) * 10
    if start >= len(rows):
        print(t("  No entries on this page."))
    for n, label in rows[start : start + 10]:
        item = history[n - 1]
        text = " ".join(clean(redact(item["content"])).split())
        print(f"  /history {n} · {label} · {item['role']} · {text[:90]}")
    if len(rows) > start + 10:
        print(
            t(
                "  /memory {value} {value2} for more",
                value=action or "sources",
                value2=page + 1,
            )
        )


def memory_change(history, action, value=""):
    """Prepare a copy-on-write change without shifting history or task numbers."""
    if action == "undo":
        index = checkpoint_index(history)
        if index < 0:
            raise ValueError("No active summary to undo.")
        updated = dict(history[index], expanded=True)
        notice = t(
            "Expanded summary #{value}. Originals restored. The next request may need a new summary.",
            value=index + 1,
        )
    else:
        if not re.fullmatch(r"[1-9][0-9]{0,8}", value) or int(value) > len(history):
            raise ValueError(
                "Choose an original request with /memory pin N or /memory unpin N."
            )
        index = int(value) - 1
        item = history[index]
        if action == "pin":
            if (
                item.get("checkpoint")
                or item.get("role") != "user"
                or item.get("kind") != "request"
                or item["content"] in ("Retry after failure", "Reintento tras fallo")
            ):
                raise ValueError("Only your original chat requests can be pinned.")
            text = item["content"]
            if not text.strip() or redact(text) != text or "[REDACTED]" in text:
                raise ValueError("Sensitive or empty requests cannot be pinned.")
            if item.get("pinned"):
                raise ValueError("That request is already pinned.")
            updated = dict(item, pinned=True)
            notice = t(
                "Pinned /history {value} for this chat. No permissions granted.",
                value=value,
            )
        else:
            if not item.get("pinned"):
                raise ValueError("That request is not pinned.")
            updated = item.copy()
            del updated["pinned"]
            notice = t(
                "Unpinned /history {value}. Existing history and summaries are unchanged.",
                value=value,
            )
    result = history.copy()
    result[index] = updated
    return result, notice
