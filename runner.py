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

from workspace import clean, safe_name

JS_TEST = re.compile(
    r"(?:^|/)(?:test|test-[^/]+|[^/]+[.](?:test|spec))[.](?:js|mjs|cjs)$"
)


def suites(files):
    result = []
    if any(Path(n).name.startswith("test") and n.endswith(".py") for n in files):
        result.append("unittest")
    if any(JS_TEST.search(n) for n in files):
        result.append("node")
    return result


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
        args = [exe, "-I", "-B", "-m", "unittest", "discover"]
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
        with subprocess.Popen(
            ["/usr/bin/sandbox-exec", "-p", profile, *args],
            cwd=root,
            env={"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ) as proc:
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
            print(out)
            pattern = r"(?m)^# pass [1-9]" if js else r"(?m)^Ran [1-9]"
            return proc.returncode == 0 and bool(re.search(pattern, out)), out
