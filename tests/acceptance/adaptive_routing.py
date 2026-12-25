"""How /router auto chooses with real /eval results. It calls no model.

    python3 -B -m tests.acceptance.adaptive_routing

The results are the published ones of EVALUATION.md, December 24, 2026: 30 tasks,
three rounds and two models. For each task the router sees one round without that task,
and its choice is scored with the task it did not see. The names are also exchanged,
because the earlier router broke ties by the alphabet and one order favored it.
"""

import json
import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path

TABLE = {  # Passed rounds of three. Every other task passed in the three.
    "calculator": (0, 0),
    "build-order": (1, 0),
    "quoted-fields": (2, 0),
    "two-files": (2, 3),
    "extract": (3, 1),
    "signature-change": (3, 1),
    "locate-message": (3, 2),
}
MODELS = ("qwen/qwen3.5-9b", "qwen2.5-coder-7b-instruct")


def run():
    from continuum_code.memory.storage import Store
    from continuum_code.models import adaptive
    from continuum_code.models.eval_tasks import SUITE, TASKS
    from continuum_code.models.model_rank import Candidate, choose
    from continuum_code.models.providers import Model

    passed = {t.name: TABLE.get(t.name, (3, 3)) for t in TASKS}
    folder = Path(tempfile.mkdtemp()).resolve()
    store = Store(folder)
    scores = {}
    for names in (MODELS, MODELS[::-1]):
        for loaded in (0, 1):
            for task in TASKS:
                for turn in range(3):
                    with store.db:
                        store.db.execute("DELETE FROM evaluations")
                        for index in (0, 1):
                            seen = {
                                name: ["pass" if turn < good[index] else "wrong", 1]
                                for name, good in passed.items()
                                if name != task.name
                            }
                            store.db.execute(
                                """INSERT INTO evaluations(created,version,suite,
                                   provider,model,seconds,calls,settings,results)
                                   VALUES(?,'published',?,'LM Studio',?,1,1,'{}',?)""",
                                (time.time(), SUITE, names[index], json.dumps(seen)),
                            )
                    known = adaptive.seen(store, adaptive.kind(task.prompt))
                    new = [
                        Candidate(
                            Model("LM Studio", name),
                            4808,
                            latency=0.002,
                            cost=0,
                            rate=known["LM Studio", name].rate,
                            loaded=index == loaded,
                        )
                        for index, name in enumerate(names)
                    ]
                    old = [replace(c, rate=None, loaded=None) for c in new]
                    # The model of the chat is the loaded one.
                    new = adaptive.compare(new, known, new[loaded].model, 400)
                    for label, items in (("before", old), ("now", new)):
                        picked = names.index(
                            choose(items, task.prompt, 400, "auto").model.name
                        )
                        row = scores.setdefault(
                            (label, names == MODELS, loaded), [0, 0]
                        )
                        row[0] += passed[task.name][picked]
                        row[1] += picked != loaded
                    row = scores.setdefault(("stay", names == MODELS, loaded), [0, 0])
                    row[0] += passed[task.name][loaded]
    store.db.close()
    return scores


def main():
    os.environ["CONTINUUM_HOME"] = tempfile.mkdtemp()
    scores = run()
    print("policy | names | loaded model | solved of 90 | loads another model, of 90")
    for (label, order, loaded), (good, loads) in sorted(scores.items()):
        print(
            f"{label:6} | {'as they are' if order else 'exchanged  '} | "
            f"{('9B', '7B')[loaded]} | {good / 3:5.1f} | {loads}"
        )
    for label in ("before", "now", "stay"):
        rows = [value for key, value in scores.items() if key[0] == label]
        print(
            f"{label:6} | total of the four cases | {sum(r[0] for r in rows) / 3:.1f} "
            f"of 360 | {sum(r[1] for r in rows)} loads of 360"
        )


if __name__ == "__main__":
    main()
