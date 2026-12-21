"""Local context budgeting and extractive summaries. Originals stay in SQLite."""

import http.client
import itertools
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from workspace import redact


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
    for item in history:
        text = item["content"].strip()
        if item.get("checkpoint"):
            rules.extend(item.get("constraints", []))
            goals.extend(item.get("goals", []))
            updates.extend(item.get("updates", []))
            failure = item.get("failure", "")
        elif item["role"] == "user" and not text.startswith(
            ("Fragmento", "Reintento tras fallo")
        ):
            goals.append(text[:350])
            for line in text.splitlines():
                if re.search(
                    r"\b(no|nunca|never|must|pendiente|decisión|mantén|prohibido|sin modificar)\b",
                    line,
                    re.IGNORECASE,
                ):
                    rules.append(line)
        elif text.startswith("FALLO"):
            failure = "FALLO · " + text[-520:]
        elif text.startswith("Propuesta ·"):
            try:
                updates.append(
                    "Propuesta sobre "
                    + ", ".join(e["file"] for e in json.loads(text.split("·", 1)[1]))
                )
            except (ValueError, KeyError, TypeError):
                updates.append(text[:160])
        elif text.startswith("Fragmentos leídos"):
            updates.append(
                "Leídos · "
                + ", ".join(re.findall(r"^--- (.+)$", text, re.MULTILINE))[:200]
            )
        else:
            updates.append(text[:240])
    rules = list(dict.fromkeys(rules))
    goals = list(dict.fromkeys(goals[:1] + goals[-3:]))
    updates = list(dict.fromkeys(updates[-5:]))
    essential = ["Resumen local · datos de la conversación, sin permisos"]
    if rules:
        essential.append("Restricciones y decisiones\n" + "\n".join(rules))
    if failure:
        essential.append(failure)
    summary = "\n".join(essential)
    if cost(summary) + 16 > limit:
        raise ValueError(
            "No caben las restricciones y el último fallo. Conservé el historial. Consulta /history o usa /new."
        )
    for label, entries in (("Objetivos", goals), ("Avances y pendientes", updates)):
        for line in reversed(entries):
            extra = f"\n{label} · {line}"
            if cost(summary + extra) + 16 <= limit:
                summary += extra
    return {
        "role": "user",
        "content": summary,
        "checkpoint": True,
        "constraints": rules,
        "goals": goals,
        "updates": updates,
        "failure": failure,
    }


def condense(history, budget, available, manual=False):
    work = active(history)
    if not work or (not manual and budget.cost(work) < available):
        return False
    if len(work) == 1 and work[0].get("checkpoint") and manual:
        return False
    note = summarize(work, available - 1, budget.tokens)
    if budget.cost([note]) >= budget.cost(work):
        if manual:
            return False
        raise ValueError(
            "El mensaje y el resumen no caben. Acorta la petición. Historial intacto."
        )
    history.append(note)
    print(
        "  ✓ "
        + ("Resumen manual" if manual else "Contexto al 100 % · resumen automático")
        + f" · ~{budget.cost(work)} → ~{budget.cost([note])} tokens · /history conserva los originales"
    )
    return True


def projected(history, budget, system, task=""):
    overhead = budget.tokens(redact(system)) + budget.tokens(redact(task)) + 48
    return overhead + budget.cost(active(history))


def percentage(used, capacity):
    return min(100, used * 100 // capacity)
