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


def test(files):
    runners = suites(files)
    if not runners:
        return False, "Sin pruebas compatibles."
    results = [run_suite(files, runner) for runner in runners]
    return all(passed for passed, _ in results), "\n".join(log for _, log in results)


def run_suite(files, runner):
    js = runner == "node"
    if js:
        node = shutil.which("node", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin")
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
        # Only the disposable copy and Python runtime are readable.
        paths = [
            str(root),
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
