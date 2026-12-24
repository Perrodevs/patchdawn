"""Run python3 -m tools.benchmark_chats on a disposable 1,000-chat store."""

import json
import os
import tempfile
from contextlib import closing
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

from continuum_code.memory.storage import Store


def populate(store):
    with store.db:
        for i in range(1000):
            history = [
                {
                    "role": role,
                    "content": f"Conversación {i} sobre los planetas y sus órbitas {j}",
                }
                for j in range(10)
                for role in ("user", "assistant")
            ]
            store.db.execute(
                "INSERT INTO chats(project,updated,history,pending) VALUES(?,?,?,'{}')",
                (store.key, i, json.dumps(history, ensure_ascii=False)),
            )


def measure(store, query, expected):
    times = []
    for _ in range(41):
        start = perf_counter()
        rows = store.chat_rows(query, limit=10)
        times.append((perf_counter() - start) * 1000)
        if [row.number for row in rows] != expected:
            raise AssertionError(f"Wrong search results for {query!r}")
    first, *repeat = times
    print(
        f"{query or '(recent)':<24} {first:9.2f} {median(repeat):9.2f} "
        f"{sorted(repeat)[ceil(0.95 * len(repeat)) - 1]:9.2f}",
        flush=True,
    )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with patch.dict(os.environ, CONTINUUM_HOME=str(root / "data")):
            store = Store(root)
            with closing(store.db):
                populate(store)
            print("Milliseconds · first call, then 40 repeats")
            print(f"{'Filter':<24} {'First':>9} {'Median':>9} {'p95':>9}")
            recent = list(range(1000, 990, -1))
            for query, expected in [
                ("", recent),
                ("planetas", recent),
                ("conversacion 0 sobre", [1]),
                ("sincoincidencias", []),
            ]:
                store = Store(root)
                with closing(store.db):
                    measure(store, query, expected)


if __name__ == "__main__":
    main()
