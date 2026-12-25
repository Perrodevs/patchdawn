import json
import os
import re
import secrets
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from continuum_code.core import activity
from continuum_code.security import sandbox
from continuum_code.security.sandbox import PRIVATE_PROCESSES
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, ends, redact, safe_name

JS_TEST = re.compile(
    r"(?:^|/)(?:test|test-[^/]+|[^/]+[.](?:test|spec))[.](?:js|mjs|cjs)$"
)


def is_python_test(name):
    return name.endswith(".py") and Path(name).name.startswith("test")


TS_TEST = re.compile(
    r"(?:^|/)(?:test|test-[^/]+|[^/]+[.](?:test|spec))[.](?:ts|mts|cts)$"
)


def discover(files):
    found = {key: [] for key in ("unittest", "node", "typescript", "rust", "go")}
    for name, text in files.items():
        if is_python_test(name):
            found["unittest"].append(name)
        elif JS_TEST.search(name):
            found["node"].append(name)
        elif TS_TEST.search(name):
            found["typescript"].append(name)
        elif name.endswith(".rs") and ("#[test]" in text or "#[cfg(test)]" in text):
            found["rust"].append(name)
        elif name.endswith("_test.go"):
            found["go"].append(name)
    return {key: sorted(names) for key, names in found.items() if names}


def scripts(files):
    return {name: files[name] for names in discover(files).values() for name in names}


def suites(files):
    return list(discover(files))


def describe_suites(files):
    labels = []
    for suite, names in discover(files).items():
        if suite == "unittest":
            count = len(names)
            noun = "file" if count == 1 else "files"
            labels.append(f"unittest ({count} {noun} test*.py, including subfolders)")
        else:
            labels.append(
                {
                    "node": "node",
                    "typescript": "TypeScript (Node native)",
                    "rust": "Rust (rustc --test)",
                    "go": "Go (offline go test)",
                }[suite]
            )
    return " and ".join(labels)


class Reached:
    """Optional line coverage and per-test evidence from a restricted copy."""

    def __init__(self, wanted=None, *, compare=False):
        self.compare = compare
        self.cases = None
        self.wanted = {path: lines for path, lines in (wanted or {}).items() if lines}
        self.missed = None

    def take(self, output, token):
        """Strip the bounded report. Incomplete or duplicate cases prove nothing."""
        self.cases = self.missed = None
        head, found, rest = output.rpartition(b"\n" + token.encode() + b" ")
        if not found:
            return output
        line, _, tail = rest.partition(b"\n")
        try:
            report = json.loads(line)
            if self.compare:
                report, rows = report
                if (
                    isinstance(rows, list)
                    and 0 < len(rows) <= 2000
                    and all(
                        isinstance(pair, list)
                        and len(pair) == 2
                        and isinstance(pair[0], str)
                        and 0 < len(pair[0]) <= 300
                        and pair[1] in ("pass", "fail")
                        for pair in rows
                    )
                    and len(dict(rows)) == len(rows)
                ):
                    self.cases = dict(rows)
            self.missed = {
                path: sorted(set(lines).intersection(report[path]))
                for path, lines in self.wanted.items()
            }
        except (ValueError, TypeError, KeyError, RecursionError):
            self.cases = self.missed = None
        return head + b"\n" + tail


def fix_evidence(before, after, passed):
    """Only an unchanged set of completed cases can demonstrate a fix."""
    unknown = "Fix not demonstrated"
    if not passed:
        return unknown + " · proposal failed or incomplete"
    if not before or not before.cases or not after or not after.cases:
        return unknown + " · no comparable before and after results"
    if before.cases.keys() != after.cases.keys():
        return unknown + " · different tests ran"
    if "fail" in after.cases.values():
        return unknown + " · inconsistent results"
    fixed = sorted(name for name, state in before.cases.items() if state == "fail")
    if not fixed:
        return unknown + " · tests already passed before the change"
    label = redact(clean(fixed[0]))[:150]
    others = f" and {len(fixed) - 1} more" if len(fixed) > 1 else ""
    return f"Fix verified · {label}{others} failed before and passed after"


# Line events come from the interpreter, so a tested program pays almost nothing.
# The tests share this process and could forge the report. It never decides
# whether they passed.
PYTHON_REACHED = """
def _reached():
    import json
    import os
    import sys
    import unittest
    from pathlib import Path

    token, wanted, compare = json.loads(sys.argv.pop())
    cases = []

    class Observed(unittest.TextTestResult):
        def record(self, test, state, err=None):
            # Require the actual test method, not a loader or setUp failure.
            if len(cases) >= 2000:
                return
            cls = type(test)
            name = getattr(test, "_testMethodName", "")
            method = getattr(cls, name, None)
            code = getattr(method, "__code__", None)
            if not code or Path(code.co_filename) not in expected:
                return
            if err:
                frame = err[2]
                while frame and frame.tb_frame.f_code is not code:
                    frame = frame.tb_next
                if not frame:
                    return
            label = f"{cls.__module__}.{cls.__qualname__}.{name}"
            if len(label) <= 300:
                cases.append((label, state))

        def addSuccess(self, test):
            super().addSuccess(test)
            self.record(test, "pass")

        def addFailure(self, test, err):
            super().addFailure(test, err)
            self.record(test, "fail", err)

        def addError(self, test, err):
            super().addError(test, err)
            self.record(test, "fail", err)

    write, root = os.write, Path.cwd()
    paths = {str(root / name): name for name in wanted}
    hits = {name: set() for name in wanted}
    watch = sys.monitoring

    def line(code, number):
        name = paths.get(code.co_filename)
        if name is not None:
            hits[name].add(number)
        return watch.DISABLE

    def lines(code):
        yield from (n for _, _, n in code.co_lines() if n)
        for item in code.co_consts:
            if hasattr(item, "co_lines"):
                yield from lines(item)

    def report(result, complete):
        missed = {}
        for path, name in paths.items():
            source = Path(path).read_bytes()
            known = set(lines(compile(source, path, "exec", dont_inherit=True)))
            missed[name] = sorted(known.intersection(wanted[name]) - hits[name])
        data = missed
        if compare:
            failed = sum(state == "fail" for name, state in cases)
            valid = (complete and len(cases) == result.testsRun and not result.skipped
                     and failed == len(result.failures) + len(result.errors)
                     and not result.expectedFailures and not result.unexpectedSuccesses)
            data = [missed, cases if valid and len(json.dumps(cases)) <= 160000 else None]
        write(1, ("\\n" + token + " " + json.dumps(data) + "\\n").encode())

    if wanted:
        watch.use_tool_id(watch.COVERAGE_ID, "patchdawn")
        watch.register_callback(watch.COVERAGE_ID, watch.events.LINE, line)
        watch.set_events(watch.COVERAGE_ID, watch.events.LINE)
    return report, Observed if compare else None


_report, _result_class = _reached()
"""


# Executed only by the isolated interpreter inside the existing sandbox.
# Use one loader per discovery root, preserving package imports and load_tests.
# Paths come from the disposable tree, never from interpolated Python code.
PYTHON_DISCOVERY = """
import os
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

# Python may list every sys.path folder while formatting a missing import. A
# folder denied by the sandbox would then replace the real error.
def readable(entry):
    try:
        os.scandir(entry).close()
    except NotADirectoryError:
        return True
    except OSError:
        return False
    return True

sys.path[:] = filter(readable, sys.path)
sys.path.insert(0, str(root))
suite = unittest.TestSuite()
for start in sorted(starts):
    previous = sys.path.copy()
    try:
        suite.addTests(Loader().discover(str(start)))
    except ImportError as error:
        print("Incomplete discovery. Check imports and duplicate names.", error)
        sys.exit(1)
    finally:
        sys.path[:] = previous

result = unittest.TextTestRunner(resultclass=globals().get("_result_class")).run(suite)
missing = expected - visited
if "_report" in globals():
    _report(result, not missing and not empty)
for paths, reason in ((missing, "not loaded"), (empty, "without unittest cases")):
    if paths:
        print("Incomplete discovery. Files", reason, len(paths))
        for path in sorted(paths)[:5]:
            print("  ", path.relative_to(root))
if not result.testsRun or result.testsRun == len(result.skipped):
    sys.exit("No effective unittest cases ran.")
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


def languages(files, project):
    from continuum_code.execution import compiled_tests

    selected = discover(files)
    node = node_executable(project)
    tools = {
        "unittest": sys.executable,
        "node": node,
        "typescript": node,
        **{name: compiled_tests.executable(name, project) for name in ("rust", "go")},
    }
    print(t("  Test adapters · discovery only · /test asks before running"))
    for suite, tool in tools.items():
        print(
            t(
                "  {suite} · {count} test files · {tool}",
                suite=suite,
                count=len(selected.get(suite, [])),
                tool=clean(tool) if tool else t("tool not found"),
            )
        )
    print(
        t(
            "  TypeScript requires Node with native type stripping. No packages are installed."
        )
    )


def _stopped(reason):
    """A run past its limit is a failed check that the model can still correct."""
    print("  ×", said(reason))
    activity.note("tests failed")
    return False, "FAILED · " + reason + " Check for an endless loop or prints."


def test(files, project=None, *, reached=None):
    runners = suites(files)
    if not runners:
        return False, "No supported tests."
    results = [
        run_suite(
            files,
            runner,
            project,
            **({"reached": reached} if reached and runner == "unittest" else {}),
        )
        for runner in runners
    ]
    return all(passed for passed, _ in results), "\n".join(log for _, log in results)


def arguments(files, runner, exe, reached=None):
    """The fixed command of a built-in suite and the secret that marks its report."""
    if runner != "unittest":
        return [
            exe,
            "--test",
            "--test-isolation=none",
            "--test-reporter=tap",
            *["./" + name for name in discover(files).get(runner, [])],
        ], None
    # Unbuffered, so printed text cannot land after the unittest summary.
    args = [exe, "-I", "-B", "-u", "-c", PYTHON_DISCOVERY]
    if not reached:
        return args, None
    token = "reached-" + secrets.token_hex(16)
    request = json.dumps([token, reached.wanted, reached.compare])
    script = PYTHON_REACHED + PYTHON_DISCOVERY
    return [*args[:-1], script, request], token


def verdict(runner, code, text):
    """Trust a zero exit status only when at least one test ran."""
    out = text[-1800:]
    unittest = r"(?m)^Ran [1-9]"
    pattern = unittest if runner == "unittest" else r"(?m)^# pass [1-9]"
    passed = code == 0 and bool(re.search(pattern, out))
    return passed, out if passed else ends(text, 1800)


WRITTEN = 200_000_000  # bytes a program may leave in its copy


def _size(root):
    """Bytes under a folder, without following links."""
    total = 0
    for folder, _, names in os.walk(root):
        for name in names:
            try:
                total += os.lstat(os.path.join(folder, name)).st_blocks * 512
            except OSError:
                pass
    return total


def restricted(files, args, exe, label, *, writable=False, seconds=20, after=None):
    """Run one program on a disposable copy, offline and without the user's files.

    Return its exit status, its output and why it was stopped, if it was. With
    `writable` it may write inside the copy, and `after` can look at the result.
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for name, s in files.items():
            if not safe_name(name):
                raise ValueError("Invalid test path.")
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
            + (
                "(allow file-write* (subpath " + json.dumps(str(root)) + "))"
                if writable
                else ""
            )
            + PRIVATE_PROCESSES
        )
        command, env = sandbox.wrap(
            profile,
            args,
            {"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
            read=paths[1:4] if writable else paths[:4],
            **({"write": [str(root)]} if writable else {}),
        )
        stopped = ""
        output = bytearray()
        with (
            subprocess.Popen(
                command,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=writable,
            ) as proc,
            console_view.working(label),
        ):
            deadline = time.monotonic() + seconds
            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        stopped = f"Stopped after {seconds} seconds."
                        break
                    if writable and _size(root) > WRITTEN:
                        stopped = "Stopped after writing 200 MB."
                        break
                    # A program that writes is looked at often. The others wait.
                    pause = min(remaining, 0.2) if writable else remaining
                    if not select.select([proc.stdout], [], [], pause)[0]:
                        if writable and proc.poll() is not None:
                            break  # A background child still holds the output.
                        continue
                    chunk = os.read(proc.stdout.fileno(), 8192)
                    if not chunk:
                        break
                    output.extend(chunk)
                    if len(output) > 1024 * 1024:
                        stopped = "Stopped after 1 MiB of output."
                        break
                if not stopped:
                    proc.wait(timeout=max(0, deadline - time.monotonic()))
            finally:
                # The profile lets no program start another, so this is the only one.
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        if after:
            after(root)
        return proc.returncode, bytes(output), stopped


def run_suite(files, runner, project=None, *, reached=None):
    if found := sandbox.problem():
        return False, "No tests ran. " + found
    if runner in ("rust", "go"):
        from continuum_code.execution import compiled_tests

        return compiled_tests.run(files, runner, project)
    if runner not in ("unittest", "node", "typescript"):
        raise ValueError("Unsupported test adapter.")
    js = runner in ("node", "typescript")
    if js:
        node = node_executable(project)
        if not node:
            return False, "Node is not installed."
        exe = os.path.realpath(node)
    else:
        exe = os.path.realpath(sys.executable)
    args, token = arguments(files, runner, exe, reached)
    print("  ›", runner, t("· restricted temporary copy"), flush=True)
    code, output, stopped = restricted(files, args, exe, "Test suite")
    if stopped:
        return _stopped(stopped)
    if token:
        output = reached.take(output, token)
    text = redact(clean(output.decode(errors="replace")))
    out = text[-1800:]
    if not console_view.active():
        print(out)
    elif code:
        print(out[-350:])
    passed, log = verdict(runner, code, text)
    if token and reached.cases:
        failed = "fail" in reached.cases.values()
        if code != int(failed) or passed == failed:
            reached.cases = None
    activity.note("tests passed" if passed else "tests failed")
    return passed, log
