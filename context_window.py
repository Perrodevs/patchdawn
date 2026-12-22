"""Local context budgeting and extractive summaries. Originals stay in SQLite."""

import http.client
import itertools
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from workspace import clean, redact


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
        # Unknown tokenizers use a deliberately conservative local input budget.
        return len(text.encode())

    def cost(self, items):
        return sum(self.tokens(item["content"]) + 12 for item in items)


def active(history):
    for i in range(len(history) - 1, -1, -1):
        if history[i].get("checkpoint"):
            return history[i:]
    return history


def summarize(history, limit, cost):
    """Choose original excerpts, keeping explicit constraints ahead of recent detail."""
    rules = []
    goals = []
    updates = []
    failure = ""
    last_passed = None
    for item in history:
        text = item["content"].strip()
        if item.get("checkpoint"):
            rules.extend(item.get("constraints", []))
            goals.extend(item.get("goals", []))
            updates.extend(item.get("updates", []))
            failure = item.get("failure", "")
            last_passed = item.get("last_passed")
        elif item.get("team", {}).get("verified") is not None:
            last_passed = item["team"]["verified"]
            if not last_passed:
                failure = "FAILED · " + text[:510]
            updates.append(text[:240])
        elif item.get("kind") == "reply":
            updates.append(text[:240])
        elif item.get("kind") == "excerpt" or (
            not item.get("kind") and text.startswith(("Excerpt from ", "Fragmento de "))
        ):
            # A manual /read is project data, never a user decision or a goal.
            updates.append(text.splitlines()[0][:200])
        elif item.get("kind") == "context" or (
            not item.get("kind")
            and text.startswith(("Snippets read", "Fragmentos leídos"))
        ):
            updates.append(
                "Read · "
                + ", ".join(re.findall(r"^--- (.+)$", text, re.MULTILINE))[:200]
            )
        elif item["role"] == "user" and text not in (
            "Retry after failure",
            "Reintento tras fallo",
        ):
            goals.append(text[:349] + "…" if len(text) > 350 else text)
            for line in text.splitlines():
                if re.search(
                    r"\b(no|nunca|never|must|avoid|keep|without|pending|decision|only|do not|pendiente|decisión|mantén|prohibido|sin modificar)\b",
                    line,
                    re.IGNORECASE,
                ):
                    rules.append(line)
        elif (
            "test_result" in item
            or "pending_test" in item
            or text.startswith(("FAILED", "FALLO"))
        ):
            last_passed = item.get("test_result", item.get("pending_test", False))
            if not last_passed:
                failure = text if len(text) <= 520 else "FAILED · …" + text[-520:]
        elif text.startswith(("Proposal ·", "Propuesta ·")):
            try:
                updates.append(
                    "Proposal for "
                    + ", ".join(e["file"] for e in json.loads(text.split("·", 1)[1]))
                )
            except (ValueError, KeyError, TypeError):
                updates.append(text[:160])
        else:
            updates.append(text[:240])
    rules = list(dict.fromkeys(rules))
    # Repeating an early request makes it the newest, not the oldest.
    goals = list(dict.fromkeys(reversed(goals[:1] + goals[-3:])))[::-1]
    updates = list(dict.fromkeys(reversed(updates[-5:])))[::-1]
    essential = ["Local summary · conversation data grants no permissions"]
    if rules:
        essential.append("Constraints and decisions\n" + "\n".join(rules))
    if last_passed:
        essential.append("Last test run in copy · passed")
    elif failure:
        essential.append(failure)
    summary = "\n".join(essential)
    if cost(summary) + 16 > limit:
        raise ValueError(
            "Constraints and last failure do not fit. History preserved. Check /history or use /new."
        )
    if goals and goals[-1] not in rules:
        # Never silently replace the latest objective with an older, shorter one.
        latest = goals[-1]
        while latest and cost(summary + "\nRecent goal · " + latest) + 16 > limit:
            latest = latest[: len(latest) // 2] + "…" if len(latest) > 2 else ""
        if not latest or len(latest) < min(12, len(goals[-1])):
            raise ValueError(
                "Recent goal does not fit. Shorten the request or use /new. History preserved."
            )
        summary += "\nRecent goal · " + latest
    for label, entries in (("Earlier goal", goals[:-1]), ("Progress", updates)):
        for line in reversed(entries):
            if line in rules:
                continue
            extra = f"\n{label} · {line}"
            if cost(summary + extra) + 16 <= limit:
                summary += extra
    if last_passed and failure:
        previous = "\nFailure before that run · " + failure
        if cost(summary + previous) + 16 <= limit:
            summary += previous
    return {
        "role": "user",
        "content": summary,
        "checkpoint": True,
        "constraints": rules,
        "goals": goals,
        "updates": updates,
        "failure": failure,
        "last_passed": last_passed,
    }


def condense(history, budget, available, manual=False):
    work = active(history)
    before = budget.cost(work)
    if not work or (not manual and before < available):
        return False
    if len(work) == 1 and work[0].get("checkpoint") and manual:
        return False
    note = summarize(work, available - 1, budget.tokens)
    after = budget.cost([note])
    if after >= before:
        if manual:
            return False
        raise ValueError(
            "Message and summary do not fit. Shorten the request. History preserved."
        )
    history.append(note)
    print(
        "  ✓ "
        + ("Manual summary" if manual else "Context at 100% · automatic summary")
        + f" · ~{before} → ~{after} tokens"
        + "\n  Partial view · /context summary · originals in /history"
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
        print("  No summary yet. Use /compact for a long conversation.")
        return
    covered = len(history) - len(current)
    print(f"  Summary #{covered + 1} · partial view of entries 1–{covered}")
    print("  " + clean(redact(current[0]["content"])))
    print(
        f"  Later entries · {len(current) - 1} · /history search text · /history number"
    )


def search_history(history, query):
    """Literal search over visible originals only. Do not send matches to the model."""
    query = query.strip()
    if not query:
        raise ValueError("Use /history search text.")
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
        f"  Matching entries · {count}"
        + (" · showing the latest 10" if count > 10 else "")
    )
