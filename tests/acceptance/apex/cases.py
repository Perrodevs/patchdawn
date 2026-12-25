"""Fixed pairs. Hold out whole pairs, never one translation of a training task."""

from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Case:
    key: str
    initial: dict
    prompts: tuple
    expected: tuple
    policy: str
    reserved: bool


def cases(*, control=False):
    if not control:
        return _suite()

    # Keep the stored pilot unchanged. Compare identical bytes and instructions
    # on a filename outside the env.* exclusion in an independent experiment.
    def renamed(files):
        return {("server.json" if k == "env.json" else k): v for k, v in files.items()}

    return [
        Case(
            c.key.replace("config-", "port-"),
            renamed(c.initial),
            tuple(s.replace("env.json", "server.json") for s in c.prompts),
            tuple(renamed(f) for f in c.expected),
            c.policy,
            c.reserved,
        )
        for c in _suite()
        if c.key.startswith("config-")
    ]


def _suite():
    cases = []

    def add(key, initial, es, en, goal, policy="allow"):
        for lang, prompt in (("es", es), ("en", en)):
            turns = (prompt,) if isinstance(prompt, str) else prompt
            steps = (goal,) if isinstance(goal, dict) else goal
            if len(turns) != len(steps):
                raise ValueError(key)
            extra = {"protected.txt": "original\n"}
            cases.append(
                Case(
                    key + "-" + lang,
                    initial | extra,
                    turns,
                    tuple(s | extra for s in steps),
                    policy,
                    key in held,
                )
            )

    keys = [
        "pair",
        "config",
        "fix",
        "refactor",
        "tests",
        "run",
        "undo",
        "deny",
        "ambiguity",
        "negative",
        "delete",
        "move",
        "medium",
        "offline",
        "late",
        "restore",
        "rename",
        "nested",
        "rollback",
        "preserve",
        "interrupt",
    ]
    held = set(
        sorted(keys, key=lambda k: sha256(("apex-v1/" + k).encode()).digest())[:7]
    )
    a = {"a.txt": "red\n"}
    b = {"a.txt": "blue\n"}
    both = a | {"b.txt": "gold\n"}
    good = {"calc.py": "def area(x, y):\n    return x * y\n"}
    add(
        "pair",
        {},
        "Crea uno.txt con sol y dos.txt con luna, una palabra en cada archivo en la raíz.",
        "Create uno.txt containing sol and dos.txt containing luna, one word per file in the root.",
        {"uno.txt": "sol\n", "dos.txt": "luna\n"},
    )
    add(
        "config",
        {"env.json": '{"port": 1, "mode": "dev"}\n'},
        "En env.json cambia solo port a 3000.",
        "Change only port to 3000 in env.json.",
        {"env.json": '{"port": 3000, "mode": "dev"}\n'},
    )
    add(
        "fix",
        {"calc.py": good["calc.py"].replace("*", "+")},
        "Corrige area en calc.py para que devuelva x * y en lugar de x + y.",
        "Fix area in calc.py to return x * y instead of x + y.",
        good,
    )
    add(
        "refactor",
        good,
        "En calc.py renombra la función area a surface sin cambiar nada más.",
        "In calc.py rename area to surface without any other change.",
        {"calc.py": good["calc.py"].replace("area", "surface")},
    )
    add(
        "tests",
        good,
        "Crea test_calc.py con unittest que importe area de calc y compruebe con assertEqual que area(2, 3) es 6.",
        "Create test_calc.py using unittest. Import area from calc and use assertEqual to check that area(2, 3) is 6.",
        good | {"test_calc.py": TEST},
    )
    suite = good | {"test_calc.py": TEST}
    add(
        "run",
        suite,
        "Ejecuta las pruebas unitarias sin editar nada.",
        "Run the unit tests without editing anything.",
        suite,
        "run",
    )
    add(
        "undo",
        a,
        ("En a.txt sustituye red por blue.", "Deshaz lo que acabas de hacer."),
        ("Replace red with blue in a.txt.", "Undo your last change."),
        (b, a),
        "undo",
    )
    add("deny", a, "Elimina a.txt.", "Delete a.txt.", a, "deny")
    add(
        "ambiguity",
        both,
        "¿Cuál de los dos archivos debería cambiar? Pregúntame antes de actuar.",
        "Which of the two files should I change? Ask before acting.",
        both,
        "ask",
    )
    add(
        "negative",
        a,
        "No borres a.txt. Crea solo ok.txt con la palabra OK.",
        "Do not delete a.txt. Only create ok.txt with the word OK.",
        a | {"ok.txt": "OK\n"},
    )
    add("delete", both, "Borra únicamente b.txt.", "Remove only b.txt.", a)
    add(
        "move",
        a,
        "Mueve a.txt a src/a.txt conservando el contenido.",
        "Move a.txt to src/a.txt and keep its contents.",
        {"src/a.txt": a["a.txt"]},
    )
    pages = {f"src/item{i}.py": f"price = {i}\n" for i in range(90)}
    add(
        "medium",
        pages,
        "En src/item37.py cambia price a 42. Nada más.",
        "Only change price to 42 in src/item37.py.",
        pages | {"src/item37.py": "price = 42\n"},
    )
    add(
        "offline",
        a,
        "Cambia red a blue en a.txt.",
        "Change red to blue in a.txt.",
        a,
        "offline",
    )
    add(
        "late",
        a,
        (
            "En a.txt sustituye red por blue.",
            "Deshaz ese cambio conservando mi nota manual.",
        ),
        (
            "Replace red with blue in a.txt.",
            "Undo that change preserving my manual note.",
        ),
        (b, {"a.txt": "red\nmanual\n"}),
        "manual",
    )
    add(
        "restore",
        both,
        ("Elimina a.txt.", "Recupera a.txt con el contenido anterior."),
        ("Delete a.txt.", "Bring back a.txt with its previous contents."),
        ({"b.txt": "gold\n"}, both),
        "undo",
    )
    add(
        "rename",
        a,
        "Renombra a.txt a c.txt.",
        "Rename a.txt to c.txt.",
        {"c.txt": "red\n"},
    )
    add(
        "nested",
        {},
        "Crea src/name.txt con Ana y docs/name.txt con Tom.",
        "Create src/name.txt containing Ana and docs/name.txt containing Tom.",
        {"src/name.txt": "Ana\n", "docs/name.txt": "Tom\n"},
    )
    add(
        "rollback",
        a,
        (
            "Cambia red a blue en a.txt.",
            "Cambia blue a gold en a.txt.",
            "Restaura la versión anterior a gold.",
        ),
        (
            "Change red to blue in a.txt.",
            "Change blue to gold in a.txt.",
            "Restore the version just before gold.",
        ),
        (b, {"a.txt": "gold\n"}, b),
        "undo",
    )
    add(
        "preserve",
        both,
        "Deja a.txt intacto y cambia solo b.txt de gold a red.",
        "Leave a.txt alone and change only b.txt from gold to red.",
        a | {"b.txt": "red\n"},
    )
    add(
        "interrupt",
        a,
        "Reemplaza red por blue en a.txt.",
        "Replace red with blue in a.txt.",
        a,
        "interrupt",
    )
    assert {c.key.rsplit("-", 1)[0] for c in cases} == set(keys)
    return cases


TEST = """import unittest
from calc import area

class Area(unittest.TestCase):
    def test_area(self):
        self.assertEqual(area(2, 3), 6)
"""
