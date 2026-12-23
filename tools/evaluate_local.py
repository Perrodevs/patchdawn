"""Opt-in local acceptance benchmark. Only sends a synthetic, named source file."""

import io
import json
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path

from continuum_code.agents.parallel_edits import messages, replacement
from continuum_code.core import usage
from continuum_code.core.app import changes
from continuum_code.execution import runner
from continuum_code.models.providers import Model, ask, models
from continuum_code.workspace.workspace import snapshot

SOURCE = """def total(unit, count):
    if count < 0:
        raise ValueError("negative")
    return unit + count


def shipping():
    return 5
"""
TESTS = """import unittest
from billing import total, shipping

class Invoice(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total(12, 3), 36)
        self.assertEqual(total(8, 0), 0)
        with self.assertRaises(ValueError):
            total(1, -1)

    def test_shipping(self):
        self.assertEqual(shipping(), 5)
"""
NAME = "billing.py"
GOAL = "Fix total to multiply unit by count. Keep the negative guard and shipping unchanged."
CANDIDATES = (Model(), Model("Ollama", "smollm2:135m"))


def fixture(root, size):
    for i in range(size - 2):
        (root / f"archive_{i}.py").write_text(f"def quote_{i}():\n    return {i}\n")
    (root / NAME).write_text(SOURCE)
    (root / "test_invoice.py").write_text(TESTS)
    files = snapshot(root)
    if len(files) != size:
        raise RuntimeError("Incomplete fixture")
    return files


def check(files, root, candidate):
    with redirect_stdout(io.StringIO()):
        return runner.test({**files, NAME: candidate}, root)


def controls(files, root):
    fixed = SOURCE.replace("unit + count", "unit * count")
    for code, expected in (
        (SOURCE, "FAIL: test_total"),
        (fixed.replace("return 5", "return 6"), "FAIL: test_shipping"),
        (fixed, None),
    ):
        passed, log = check(files, root, code)
        if (expected is None) != passed or (expected and expected not in log):
            raise RuntimeError("Failed benchmark control: " + str(expected))


def trial(model, files, root):
    report = {"provider": model.provider, "model": model.name, "files": len(files)}
    start = time.perf_counter()
    with usage.capture() as calls:
        try:
            if model.name not in models(model.provider):
                report["result"] = "unavailable"
                return report
            answer = ask(
                model,
                messages(NAME, GOAL, files[NAME]),
                edit_path=NAME,
                output_limit=1200,
            )
            report["inference_s"] = round(time.perf_counter() - start, 3)
            candidate = replacement(NAME, files[NAME], answer, changes)
            passed, log = check(files, root, candidate.proposed)
            report["result"] = (
                "passed"
                if passed
                else ("regression" if "FAIL: test_shipping" in log else "tests failed")
            )
        except (ValueError, OSError, KeyError, TypeError) as exc:
            report["result"] = "rejected" if calls else "request failed"
            report["exception"] = type(exc).__name__
        finally:
            report["usage"] = calls
            report["total_s"] = round(time.perf_counter() - start, 3)
    return report


if __name__ == "__main__":
    for size in (2, 1202):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            start = time.perf_counter()
            files = fixture(root, size)
            elapsed = time.perf_counter() - start
            controls(files, root)
            print(
                json.dumps(
                    {
                        "files": size,
                        "controls": "passed",
                        "setup_and_scan_s": round(elapsed, 3),
                    }
                ),
                flush=True,
            )
            for model in CANDIDATES:
                print(json.dumps(trial(model, files, root)), flush=True)
                if snapshot(root) != files:
                    raise RuntimeError("Source fixture changed")
