"""Ask /research easy questions with a loaded local model and the real internet.

Only these questions are sent, to the public services that the program names.
An answer is right when a statement says one of the expected words.

python3 -B -m tests.acceptance.research_basics MODEL [FIRST LAST]
"""

import json
import os
import sys
import tempfile
import time

CASES = [
    ("¿Qué es la inteligencia artificial?", ("maquinas", "sistemas informaticos")),
    ("¿Quién pintó la Mona Lisa?", ("leonardo",)),
    ("¿Cuántos huesos tiene el cuerpo humano?", ("206",)),
    ("¿Por qué el cielo es azul?", ("rayleigh", "dispers")),
    ("¿Cuál es la capital de Australia?", ("canberra",)),
    ("¿Qué es la fotosíntesis?", ("luz", "energia")),
    ("¿Cuándo terminó la Segunda Guerra Mundial?", ("1945",)),
    ("¿Para qué sirve Docker?", ("contenedor", "container")),
    ("What is a black hole?", ("gravity", "light", "gravitational")),
    ("How far is the Moon from Earth?", ("384", "238")),
    ("¿Cómo se hace el pan?", ("harina", "masa", "horn")),
    ("¿Qué causa las mareas?", ("luna", "gravit")),
]


def main(model, first=1, last=99):
    with tempfile.TemporaryDirectory() as home:
        os.environ["CONTINUUM_HOME"] = home
        from continuum_code.core import app, profiles
        from continuum_code.knowledge import library, research
        from continuum_code.models.providers import Model

        app.yes = lambda *_: True
        session = app.Session(None, profile=profiles.Profile("Companion", "Companion"))
        session.model = Model("LM Studio", model)
        right = 0
        chosen = CASES[int(first) - 1 : int(last)]
        for question, words in chosen:
            start = time.monotonic()
            report = research.run(session, "quick", question, [], app.yes)
            texts = [s["text"] for s in report["statements"]]
            good = any(w in library.plain(" ".join(texts)) for w in words)
            right += good
            took = time.monotonic() - start
            print(f"{'ok ' if good else 'NO '} {question} · {took:.0f} s")
            shown = texts or [c["quote"] for c in report["closest"]] or ["nothing"]
            for note in report["notes"]:
                if "429" in note or "wait" in note:
                    # The service is busy, so this result says nothing of the program.
                    print("    busy · " + note)
            print("    → " + json.dumps(shown[0], ensure_ascii=False)[:240])
        print(f"{right} of {len(chosen)}")
        session.store.db.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
