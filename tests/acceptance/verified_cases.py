"""Six held-out cases for the 10.2 comparison. Not part of /eval or its score."""

from continuum_code.models.eval_tasks import TASKS, Task


def variant(family, name, requirement, assertions, stub):
    reference = next(t for t in TASKS if t.name == family)
    signature = reference.files["app.py"].splitlines()[0]
    old = signature.split("(")[0].split()[-1]
    signature = signature.replace(old, name, 1)
    source = f"{signature}\n    {stub}\n"
    # Keep the original constraint on imports and builtins, change the examples.
    constraint = ""
    if family == "calculator":
        constraint = """
names = {n.id for n in ast.walk(ast.parse(open('app.py').read())) if isinstance(n, ast.Name)}
self.assertFalse(names & {'eval', 'exec'})""".rstrip()
    elif family == "quoted-fields":
        constraint = """
found = [n for n in ast.walk(ast.parse(open('app.py').read())) if isinstance(n, (ast.Import, ast.ImportFrom))]
self.assertNotIn('csv', [a.name for n in found for a in n.names] + [getattr(n, 'module', '') for n in found])""".rstrip()
    return Task(
        name,
        family,
        f"Implement {signature[4:-1]} in app.py. {requirement}",
        {"app.py": source},
        f"import ast\nfrom app import {name}\n{assertions.strip()}{constraint}",
        (("app.py", "    " + stub, reference.answer[0][2]),),
    )


def cases():
    return (
        variant(
            "calculator",
            "bill",
            "Compute an integer formula with spaces, +, -, * and nested parentheses. "
            "Use normal precedence and left associativity. No eval or exec.",
            """
self.assertEqual(bill('20 - 2 * (3 + 1)'), 12)
self.assertEqual(bill('19 - 6 - 5'), 8)
self.assertEqual(bill('2*(10-(2*4))+30'), 34)
self.assertEqual(bill(' 100 '), 100)
""",
            "raise NotImplementedError",
        ),
        variant(
            "calculator",
            "score",
            "Read a score made of nonnegative integers and +, - and * with optional "
            "spaces and parentheses. Multiply before adding or subtracting, going "
            "from left to right at the same priority. Do not call eval or exec.",
            """
self.assertEqual(score('8-15+4'), -3)
self.assertEqual(score('1 + 20 * 3 - 2'), 59)
self.assertEqual(score('3*(2+(3-8))'), -9)
self.assertEqual(score('0'), 0)
""",
            "return None",
        ),
        variant(
            "build-order",
            "jobs",
            "Map job names to lists of prerequisites. Include prerequisite-only "
            "names. Repeatedly take the smallest eligible name in alphabetical order, "
            "once each. Return the list or raise ValueError for cycles.",
            """
self.assertEqual(jobs({'b': ['c'], 'd': [], 'a': ['b']}), ['c', 'b', 'a', 'd'])
self.assertEqual(jobs({'y': ['x'], 'z': ['x']}), ['x', 'y', 'z'])
with self.assertRaises(ValueError):
    jobs({'x': ['x']})
""",
            "raise NotImplementedError",
        ),
        variant(
            "build-order",
            "courses",
            "Given a dictionary of courses and the courses required first, return "
            "all names once including those only listed as requirements. After each "
            "choice pick the alphabetically earliest available course. A cycle raises ValueError.",
            """
self.assertEqual(courses({'lab': ['math', 'art'], 'zoo': [], 'bio': ['lab']}),
                 ['art', 'math', 'lab', 'bio', 'zoo'])
self.assertEqual(courses({}), [])
with self.assertRaises(ValueError):
    courses({'p': [], 'q': ['r'], 'r': ['q']})
""",
            "return None",
        ),
        variant(
            "quoted-fields",
            "cells",
            "Return all cells from a comma-separated row. A field can be surrounded "
            "by double quotes. Inside it, commas are literal and doubled quotes mean "
            "one quote. Keep empty cells. Do not import csv.",
            """
self.assertEqual(cells(',"Hi, Jay",'), ['', 'Hi, Jay', ''])
self.assertEqual(cells('"a""b",,"c,d"'), ['a"b', '', 'c,d'])
self.assertEqual(cells('""'), [''])
""",
            "raise NotImplementedError",
        ),
        variant(
            "quoted-fields",
            "columns",
            "Parse one CSV record into a list without the csv module. Preserve empty "
            "fields, strip surrounding double quotes, and treat two consecutive double "
            "quotes inside a quoted field as one. Only commas outside fields in quotes split.",
            """
self.assertEqual(columns('\"\"\"OK\"\"\",end'), ['"OK"', 'end'])
self.assertEqual(columns('left,"x,y","",'), ['left', 'x,y', '', ''])
self.assertEqual(columns(',,'), ['', '', ''])
""",
            "return None",
        ),
    )


def measure(identifier):
    """Opt-in replay with a model already loaded by LM Studio on this Mac."""
    import io
    import json
    import time
    from contextlib import redirect_stdout

    from continuum_code.core import task_resources, usage
    from continuum_code.memory.context_window import Budget
    from continuum_code.models import evaluation, providers

    model = providers.Model(name=identifier)
    limit = Budget.for_model(model)
    if not limit.detected or limit.window != 8192:
        raise SystemExit("Load this model in LM Studio with an 8192-token context.")
    for task in cases():
        meter = task_resources.Meter(12, 3000, 300, 0, started=time.monotonic())
        token = task_resources.current.set(meter)
        try:
            with redirect_stdout(io.StringIO()), usage.capture():
                result = evaluation.solve(model, task, 3)
        finally:
            task_resources.current.reset(token)
        row = {
            "model": identifier,
            "task": task.name,
            "result": result,
            "calls": meter.used,
        }
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=measure.__doc__)
    parser.add_argument("identifier", help="Local LM Studio model ID")
    measure(parser.parse_args().identifier)
