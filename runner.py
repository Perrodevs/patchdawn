import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import console_view
from workspace import clean, safe_name

JS_TEST = re.compile(
    r"(?:^|/)(?:test|test-[^/]+|[^/]+[.](?:test|spec))[.](?:js|mjs|cjs)$"
)


def is_python_test(name):
    return name.endswith(".py") and Path(name).name.startswith("test")


def suites(files):
    result = []
    if any(is_python_test(n) for n in files):
        result.append("unittest")
    if any(JS_TEST.search(n) for n in files):
        result.append("node")
    return result


def describe_suites(files):
    labels = []
    for suite in suites(files):
        if suite == "unittest":
            count = sum(is_python_test(n) for n in files)
            noun = "archivo" if count == 1 else "archivos"
            labels.append(f"unittest ({count} {noun} test*.py, incluidas subcarpetas)")
        else:
            labels.append(suite)
    return " y ".join(labels)


# Executed only by the isolated interpreter inside the existing sandbox.
# Use one loader per discovery root, preserving package imports and load_tests.
# Paths come from the disposable tree, never from interpolated Python code.
PYTHON_DISCOVERY = """
import sys
import unittest
from pathlib import Path

root = Path.cwd()
expected = {p for p in root.rglob("test*.py") if p.is_file()}
starts = set()
packages = set()
for path in expected:
    folder = path.parent
    while folder != root and (folder / "__init__.py").is_file():
        packages.add(folder)
        folder = folder.parent
    starts.add(folder)

visited = set()
empty = set()
class Loader(unittest.TestLoader):
    # unittest otherwise imports every package, even ones unrelated to tests.
    # Keep discovery and load_tests hooks along the paths to candidate files.
    def _find_test_path(self, full_path, *args, **kwargs):
        path = Path(full_path)
        if path.is_dir() and path not in packages:
            return None, False
        return super()._find_test_path(full_path, *args, **kwargs)

    def loadTestsFromModule(self, module, *args, **kwargs):
        source = getattr(module, "__file__", None)
        tests = super().loadTestsFromModule(module, *args, **kwargs)
        if source:
            path = Path(source).resolve()
            visited.add(path)
            if path in expected and not tests.countTestCases():
                empty.add(path)
        return tests

sys.path.insert(0, str(root))
suite = unittest.TestSuite()
for start in sorted(starts):
    previous = sys.path.copy()
    try:
        suite.addTests(Loader().discover(str(start)))
    except ImportError as error:
        print("Descubrimiento incompleto. Revisa importaciones y nombres repetidos.", error)
        sys.exit(1)
    finally:
        sys.path[:] = previous

result = unittest.TextTestRunner().run(suite)
missing = expected - visited
for paths, reason in ((missing, "sin cargar"), (empty, "sin casos de unittest")):
    if paths:
        print("Descubrimiento incompleto. Archivos", reason, len(paths))
        for path in sorted(paths)[:5]:
            print("  ", path.relative_to(root))
if not result.testsRun or result.testsRun == len(result.skipped):
    sys.exit("No se ejecutó ninguna prueba efectiva de unittest.")
if missing or empty:
    sys.exit(1)
sys.exit(0 if result.wasSuccessful() else 1)
"""


def node_executable(project=None):
    # Do not search relative paths or execute a Node supplied by the workspace.
    for directory in dict.fromkeys(
        [*os.get_exec_path(), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    ):
        if not os.path.isabs(directory):
            continue
        node = shutil.which("node", path=directory)
        if node:
            resolved = Path(node).resolve()
            if project and (
                resolved.is_relative_to(project) or Path(node).is_relative_to(project)
            ):
                continue
            return str(resolved)
    return None


def test(files, project=None):
    runners = suites(files)
    if not runners:
        return False, "Sin pruebas compatibles."
    results = [run_suite(files, runner, project) for runner in runners]
    return all(passed for passed, _ in results), "\n".join(log for _, log in results)


def run_suite(files, runner, project=None):
    if not os.access("/usr/bin/sandbox-exec", os.X_OK):
        return False, "No se ejecutaron pruebas. Falta sandbox-exec en esta Mac."
    js = runner == "node"
    if js:
        node = node_executable(project)
        if not node:
            return False, "Node no está instalado."
        exe = os.path.realpath(node)
        args = [
            exe,
            "--test",
            "--test-isolation=none",
            "--test-reporter=tap",
            *["./" + name for name in files if JS_TEST.search(name)],
        ]
    else:
        exe = os.path.realpath(sys.executable)
        args = [exe, "-I", "-B", "-c", PYTHON_DISCOVERY]
    print("  ›", runner, "· copia temporal restringida", flush=True)
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for name, s in files.items():
            if not safe_name(name):
                raise ValueError("Ruta de prueba no válida.")
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(s)
        # Restrict reads to the disposable copy, runtimes and system dependencies.
        paths = [
            str(root),
            exe,
            sys.base_prefix,
            os.path.realpath(sys.prefix),
            "/System",
            "/usr/lib",
            "/usr/share",
            "/dev/null",
            "/dev/urandom",
            "/dev/random",
            "/usr/libexec",
            "/opt/homebrew/Cellar",
            "/opt/homebrew/opt",
            "/usr/local/Cellar",
            "/usr/local/opt",
        ]
        profile = (
            "(version 1)(deny default)(allow process-exec (literal "
            + json.dumps(exe)
            + " "
            + json.dumps(
                os.path.realpath(sys.base_prefix)
                + "/Resources/Python.app/Contents/MacOS/Python"
            )
            + '))(allow sysctl-read)(allow file-read-metadata)(allow file-read* (literal "/"))(allow file-read* '
            + "".join("(subpath " + json.dumps(p) + ")" for p in paths)
            + ")"
        )
        with (
            subprocess.Popen(
                ["/usr/bin/sandbox-exec", "-p", profile, *args],
                cwd=root,
                env={"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            ) as proc,
            console_view.working(),
        ):
            deadline = time.monotonic() + 20
            tail = b""
            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if (
                        remaining <= 0
                        or not select.select([proc.stdout], [], [], remaining)[0]
                    ):
                        raise ValueError(
                            "La verificación superó 20 segundos y se detuvo."
                        )
                    chunk = os.read(proc.stdout.fileno(), 8192)
                    if not chunk:
                        break
                    tail = (tail + chunk)[-1800:]
                proc.wait(timeout=max(0, deadline - time.monotonic()))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            out = clean(tail.decode(errors="replace"))
            if not console_view.active():
                print(out)
            elif proc.returncode:
                print(out[-350:])
            pattern = r"(?m)^# pass [1-9]" if js else r"(?m)^Ran [1-9]"
            return proc.returncode == 0 and bool(re.search(pattern, out)), out
