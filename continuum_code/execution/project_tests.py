"""One approved test command per project, run offline with installed dependencies.

The command runs in a disposable copy. Dependency folders are linked and stay
read-only. The approval covers an exact identity. Any change asks again.
"""

import ctypes
import json
import os
import re
import select
import shlex
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from continuum_code.core import activity
from continuum_code.execution import compiled_tests, dependencies, runner
from continuum_code.security import sandbox
from continuum_code.security.sandbox import PRIVATE_PROCESSES
from continuum_code.terminal import console_view
from continuum_code.workspace.workspace import clean, ends, redact, safe_name

ACTIONS = ("setup", "show", "forget")
USAGE = "Use /test, /test setup [COMMAND], /test show or /test forget."
LABEL = "approved command"
LIMIT = 600
OUTPUT = 4 * 1024 * 1024
SYSTEM = (
    "/System",
    "/usr/lib",
    "/usr/share",
    "/private/var/db/timezone",
    # Cargo's system TLS library stops at startup without its public settings.
    "/private/etc/ssl/openssl.cnf",
    "/dev/null",
    "/dev/random",
    "/dev/urandom",
)
# Changing one of these can change which tests run, so it needs a fresh approval.
CONFIG = re.compile(
    r"(?:^|/)(?:package\.json|pyproject\.toml|Cargo\.toml|conftest\.py|tsconfig[^/]*\.json"
    r"|(?:jest|vitest|vite|vitest\.workspace|babel|ava|tap|karma|playwright)[^/]*\.config\.\w+"
    r"|(?:jest|vitest)\.(?:setup|workspace)\.\w+|build\.rs)$"
)
# Vite looks up localhost before any test. The sandbox has no DNS, so answer that
# one fixed name in the process. Connections to it stay blocked.
LOCALHOST = """"use strict";
const dns = require("node:dns");
const { lookup, promises } = dns;
const later = promises.lookup;
const answer = (options) => {
  const family = typeof options === "number" ? options : options?.family;
  const six = family === 6 || family === "IPv6";
  const found = { address: six ? "::1" : "127.0.0.1", family: six ? 6 : 4 };
  return options?.all ? [found] : found;
};
dns.lookup = function (name, options, done) {
  if (name !== "localhost") return lookup.apply(this, arguments);
  if (typeof options === "function") [options, done] = [undefined, options];
  const found = answer(options);
  process.nextTick(() =>
    options?.all ? done(null, found) : done(null, found.address, found.family),
  );
};
promises.lookup = async (name, options) =>
  name === "localhost" ? answer(options) : later(name, options);
require("node:module").syncBuiltinESMExports();
"""
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class LimitReached(ValueError):
    """The run was stopped early, so its result is unknown."""


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS test_commands(
        project TEXT PRIMARY KEY, created REAL NOT NULL, request TEXT NOT NULL,
        command TEXT NOT NULL, identity TEXT NOT NULL,
        tests INTEGER, scripts TEXT)""")


# Approval ---------------------------------------------------------------------


def approved(store):
    return store.db.execute(
        "SELECT * FROM test_commands WHERE project=?", (store.key,)
    ).fetchone()


def _identity(plan):
    return {name: dependencies.digest(value) for name, value in plan.identity.items()}


def current(session, files):
    """Resolve the approved command again and refuse anything that changed."""
    row = approved(session.store)
    if not row:
        raise ValueError("No approved test command. Use /test setup.")
    again = " Review it with /test setup, or remove it with /test forget."
    try:
        plan = dependencies.resolve(session.root, files, json.loads(row["request"]))
        saved = json.loads(row["identity"])
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f"Approved test command unavailable. {exc}{again}") from None
    now = _identity(plan)
    changed = sorted(k for k in now.keys() | saved.keys() if now.get(k) != saved.get(k))
    if changed:
        raise ValueError(
            f"Approved test command changed · {', '.join(changed)}. Nothing ran.{again}"
        )
    return plan


def command_text(plan):
    prefix = [f"{name}={value}" for name, value in plan.env.items()]
    return clean(redact(shlex.join([*prefix, *plan.argv])))


def details(session, plan):
    """Say exactly what one command is and what it may read."""

    def folder(path):
        path = Path(path)
        if path.is_relative_to(session.root):
            return str(path.relative_to(session.root)) + " (project)"
        return str(path)

    lines = [
        f"  Command     {command_text(plan)}",
        f"  From        {plan.source}",
        f"  Executable  {plan.executable}",
        "  Shell       "
        + (
            "/bin/sh reads this script, with basic file tools such as cp and rm"
            if plan.shell
            else "none, arguments are passed exactly as shown"
        ),
    ]
    lines += [f"  Read-only   {folder(path)}" for path in plan.folders]
    if plan.crates:
        lines.append(
            f"  Copied      {len(plan.crates)} crates from Cargo's cache, checked "
            "against Cargo.lock"
        )
    if not plan.folders and not plan.crates:
        lines.append("  Read-only   no dependency folders")
    lines += [f"  Runtime     {folder(path)}" for path in plan.runtime]
    if plan.extras:
        lines.append("  Also copied " + ", ".join(sorted(plan.extras)))
    return lines + ["  Note        " + note for note in plan.notes]


def describe(session, plan):
    lines = [
        "Project test command",
        f"  Project     {session.root}",
        *details(session, plan),
        f"  Limits      {LIMIT // 60} minutes and {OUTPUT // 1024**2} MiB of output per run",
        "",
        "  Runs in a temporary copy, the only place it can write. No network, not",
        "  even localhost. No access to the rest of your home folder. Nothing is",
        "  installed. Everything it starts is stopped at the end.",
        "",
        "  This runs the project and its installed packages, including native code,",
        "  under your account and inside the limits above. Approve only packages",
        "  you trust.",
    ]
    return [clean(redact(line)) for line in lines]


def setup(session, text, yes):
    root, files = session.root, session.files
    if text:
        request, others = dependencies.parse(text), []
    else:
        found = dependencies.detect(root, files)
        if not found:
            print("  No test command detected. Type one, such as /test setup pytest -q")
            return
        request, *others = found
    plan = dependencies.resolve(root, files, request)
    console_view.details(describe(session, plan))
    for other in others:
        print("  Also detected ·", clean("/test setup " + shlex.join(other)))
    if not yes(
        "Approve this test command for the project? Each task still asks before running it."
    ):
        print("  Not approved. Nothing ran.")
        return
    again = dependencies.resolve(root, files, request)
    if _identity(again) != _identity(plan):
        raise ValueError("Project changed during confirmation. Nothing approved.")
    with session.store.exclusive(), session.store.db as db:
        db.execute(
            "INSERT OR REPLACE INTO test_commands VALUES(?,?,?,?,?,NULL,NULL)",
            (
                session.store.key,
                time.time(),
                json.dumps(request),
                command_text(plan),
                json.dumps(_identity(plan)),
            ),
        )
    # An earlier permission named other tests.
    session.verified = None
    print("  ✓ Approved. Run it with /test.")


def forget(session, yes):
    row = approved(session.store)
    if not row:
        print("  No approved test command.")
    elif yes(f"Forget {clean(row['command'])}? Built-in tests are used again."):
        with session.store.exclusive(), session.store.db as db:
            db.execute(
                "DELETE FROM test_commands WHERE project=?", (session.store.key,)
            )
        session.verified = None
        print("  Forgotten. Project files unchanged.")


def command(session, text, yes):
    action, _, value = text.partition(" ")
    value = value.strip()
    if action == "setup":
        setup(session, value, yes)
    elif action == "show" and not value:
        if approved(session.store):
            console_view.details(describe(session, current(session, session.files)))
        else:
            print("  No approved test command. Use /test setup.")
    elif action == "forget" and not value:
        forget(session, yes)
    else:
        raise ValueError(USAGE)


# Selection --------------------------------------------------------------------


def suites(session, files):
    if row := container.choice(session.store):
        return [LABEL] if json.loads(row["command"]) else runner.suites(files)
    return [LABEL] if approved(session.store) else runner.suites(files)


def scripts(session, files):
    """Tests, plus the configuration that selects them for an approved command."""
    found = runner.scripts(files)
    if approved(session.store) or container.choice(session.store):
        found.update({n: t for n, t in files.items() if CONFIG.search(n)})
    return found


def comparable(session, before, after):
    """Only the built-in Python runner reports individual case outcomes."""
    return (
        not approved(session.store)
        and not container.choice(session.store)
        and runner.suites(before) == runner.suites(after) == ["unittest"]
        and runner.scripts(before) == runner.scripts(after)
    )


def baseline(session):
    """Run only the authorized built-in suite, without sending its log to a model."""
    result = runner.Reached(compare=True)
    runner.test(session.base, session.root, reached=result)
    return result


def describe_suites(session, files):
    if container.choice(session.store):
        row = container.current(session.store)
        what = container._command_text(row) or runner.describe_suites(files)
        return f"{what} in container {row['image']} (no network)"
    if not approved(session.store):
        return runner.describe_suites(files)
    plan = current(session, files)
    return f"{LABEL} {command_text(plan)} (up to {LIMIT // 60} min each, offline)"


def window(session, runs):
    """Extra seconds an authorization stays valid while slower suites run."""
    slow = approved(session.store) or container.choice(session.store)
    return runs * LIMIT if slow else 0


# Sandbox ----------------------------------------------------------------------


def _visible(path):
    """Every folder and link crossed to reach a path. Contents stay private."""
    seen, queue = set(), [Path(path)]
    while queue:
        item = queue.pop()
        for step in (item, *item.parents):
            if step in seen:
                continue
            seen.add(step)
            if step.is_symlink():
                queue.append(step.parent / os.readlink(step))
                queue.append(step.resolve())
    return seen


def _rule(kind, path):
    return f"({kind} {json.dumps(str(path), ensure_ascii=False)})"


def profile(plan, scratch):
    folders = [scratch, *SYSTEM, *plan.folders, *plan.runtime]
    programs = [*plan.executables]
    if plan.kind == "cargo":
        # Cargo runs the build scripts and test programs it has just built.
        folders_run = [*plan.executable_folders, scratch]
    else:
        folders_run = [*plan.executable_folders]
    visible = set()
    for path in [*folders, *programs, "/usr/bin", "/bin", "/tmp", "/var", "/etc"]:
        visible |= _visible(path)
    for name, path in plan.links:
        if isinstance(path, Path):
            visible |= _visible(path)
    if plan.kind == "python":
        visible |= _visible(plan.folders[0] / "bin/python")
    if plan.shell:
        visible |= _visible("/private/var/select/sh")
    # Metadata is limited to the way there. Other files cannot even be probed.
    return (
        "(version 1)(deny default)(allow sysctl-read)(allow process-fork)"
        "(allow signal (target same-sandbox))"
        # dyld opens the root directory before locating the system cache.
        '(allow file-read-data (require-all (literal "/") (vnode-type DIRECTORY)))'
        "(allow file-read-metadata "
        + " ".join(_rule("literal", p) for p in sorted(visible))
        + ")(allow process-exec "
        + " ".join(
            [_rule("literal", p) for p in programs]
            + [_rule("subpath", p) for p in folders_run]
        )
        + ")(allow file-read* "
        + " ".join(
            [_rule("literal", p) for p in programs]
            + [_rule("subpath", p) for p in folders]
        )
        + ")(allow file-write* "
        + _rule("subpath", scratch)
        + ' (literal "/dev/null"))'
        + PRIVATE_PROCESSES
    )


def granted(plan):
    """The folders Linux shows. A link inside a venv needs its own path too."""
    links = [p / "bin/python" for p in plan.folders if (p / "pyvenv.cfg").is_file()]
    return (
        *plan.folders,
        *plan.runtime,
        *plan.executables,
        *plan.executable_folders,
        *links,
    )


def _members(scratch, decoy):
    """Find processes confined to this run, even after they left its group.

    A sandbox is inherited and cannot be dropped. Only this run may write to its
    own random folder while being refused the neighbouring one.
    The check is a private macOS call. Without it only the group is stopped.
    """
    if sandbox.LINUX:
        # The kernel ends all of them together with the first one.
        return []

    def ready():
        return os.path.isdir(scratch) and os.path.isdir(decoy)

    if not ready():
        # Nobody may write to a folder that is missing, so other people's programs
        # and those of the system would look like part of this run.
        return []
    try:
        system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        check, every = system.sandbox_check, system.proc_listallpids
    except (OSError, AttributeError):
        return []
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    every.argtypes = [ctypes.c_void_p, ctypes.c_int]
    pids = (ctypes.c_int * 32768)()
    count = every(pids, ctypes.sizeof(pids))

    def writes(pid, path):
        # 1 selects a path filter. The result is 0 when the action is allowed.
        value = ctypes.c_char_p(os.fsencode(path))
        return check(pid, b"file-write-data", 1, value) == 0

    found = [
        pid
        for pid in pids[: max(0, count)]
        if pid > 1
        and pid != os.getpid()
        and check(pid, None, 0) == 1
        and writes(pid, scratch)
        and not writes(pid, decoy)
    ]
    return found if ready() else []


def _stop(proc, scratch, decoy):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    for _ in range(200):
        found = _members(scratch, decoy)
        if not found:
            break
        for pid in found:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        proc.poll()
        time.sleep(0.01)
    if proc.poll() is None:
        proc.kill()
        proc.wait()


def _collect(proc, deadline, stop):
    output = bytearray()
    descriptor = proc.stdout.fileno()
    os.set_blocking(descriptor, False)
    finished = False
    while True:
        if not finished and proc.poll() is not None:
            # A background child may keep the pipe open. Stop it, then drain.
            stop()
            finished = True
        left = deadline - time.monotonic()
        if left <= 0:
            raise LimitReached("Tests stopped at the time limit. Result unknown.")
        if select.select([descriptor], [], [], 0 if finished else min(left, 0.1))[0]:
            block = os.read(descriptor, 65536)
            output.extend(block)
            if len(output) > OUTPUT:
                raise LimitReached(
                    f"Test output exceeded {OUTPUT // 1024**2} MiB. Result unknown."
                )
            if not block and not finished:
                try:
                    proc.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    continue
            if not block:
                return output
        elif finished:
            return output


# Run --------------------------------------------------------------------------


def _copy(plan, files, scratch):
    project = scratch / "project"
    for name in ("project", "home", "tmp"):
        (scratch / name).mkdir()
    linked = [name + "/" for name, target in plan.links if isinstance(target, Path)]
    for name, text in files.items():
        if not safe_name(name):
            raise ValueError("Invalid test path.")
        if any(name.startswith(folder) for folder in linked):
            continue
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    for name, text in plan.extras.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    for name, target in plan.links:
        link = project / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target if isinstance(target, Path) else project / target)
    if plan.kind == "cargo":
        _cargo_home(plan, scratch, project)
    elif plan.kind == "node":
        (scratch / "localhost.cjs").write_text(LOCALHOST)
    return project


def _cargo_home(plan, scratch, project):
    """Give Cargo a private home with only the locked crates, already verified."""
    home = scratch / "cargo"
    home.mkdir()
    if plan.cargo_config:
        config = plan.cargo_config.replace('"<copy>/', '"' + str(project) + "/")
        (home / "config.toml").write_text(config)
    for registry, crate, path, checksum in plan.crates:
        data = dependencies._bytes(path, 200_000_000)
        if data is None or dependencies.digest(data) != checksum:
            raise ValueError(f"{path.name} does not match Cargo.lock. Nothing ran.")
        cache = home / "registry/cache" / registry
        cache.mkdir(parents=True, exist_ok=True)
        (cache / path.name).write_bytes(data)
    for registry in {crate[0] for crate in plan.crates}:
        source = next(c[2] for c in plan.crates if c[0] == registry).parents[2]
        source = source / "index" / registry
        target = home / "registry/index" / registry
        target.mkdir(parents=True, exist_ok=True)
        names = ["config.json"]
        # Missing crates still need an entry so Cargo can read the whole lock.
        lock = dependencies._toml(project, "Cargo.lock").get("package", [])
        for package in lock:
            if package.get("source") == dependencies.REGISTRY:
                entry = dependencies.index_path(package["name"])
                names.append(".cache/" + entry)
        for name in dict.fromkeys(names):
            data = dependencies._bytes(source / name)
            if data is not None:
                (target / name).parent.mkdir(parents=True, exist_ok=True)
                (target / name).write_bytes(data)


def environment(plan, scratch):
    project = scratch / "project"
    path = ["/usr/bin", "/bin"]
    env = {
        "HOME": str(scratch / "home"),
        "TMPDIR": str(scratch / "tmp"),
        "LANG": "en_US.UTF-8",
        "NO_COLOR": "1",
        "CI": "1",
        "OPENSSL_CONF": "/dev/null",
    }
    if plan.kind == "node":
        path[:0] = [
            str(project / "node_modules/.bin"),
            str(plan.executable.parent),
        ]
    elif plan.kind == "python":
        name = plan.links[0][0]
        path.insert(0, str(project / name / "bin"))
        env.update(
            VIRTUAL_ENV=str(project / name),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONNOUSERSITE="1",
            PYTHONUNBUFFERED="1",
        )
        if plan.python_path:
            env["PYTHONPATH"] = os.pathsep.join(
                str(project / place) for place in plan.python_path
            )
    elif plan.kind == "cargo":
        path.insert(0, str(plan.executable.parent))
        env.update(
            CARGO_HOME=str(scratch / "cargo"),
            CARGO_TARGET_DIR=str(scratch / "target"),
            CARGO_NET_OFFLINE="true",
            CARGO_INCREMENTAL="0",
            CARGO_TERM_COLOR="never",
        )
        if not sandbox.LINUX:
            tools = compiled_tests.CLT
            path.insert(1, str(tools / "usr/bin"))
            env["SDKROOT"] = str(tools / "SDKs/MacOSX.sdk")
    env["PATH"] = os.pathsep.join(path)
    env.update(plan.env)
    if plan.kind == "node":
        # Node accepts quotes here, so a temporary folder with spaces also works.
        shim = "--require " + json.dumps(str(scratch / "localhost.cjs"))
        env["NODE_OPTIONS"] = f"{shim} {env.get('NODE_OPTIONS', '')}".strip()
    return env


def count(kind, text):
    """Return how many tests passed, or None when the output is not recognized."""
    found = []

    def passed(line):
        match = re.search(r"(\d+) passed", line)
        return int(match[1]) if match else 0

    if kind == "cargo":
        found = re.findall(r"(?m)^test result: \w+\. (\d+) passed", text)
        return sum(map(int, found)) if found else None
    if kind == "python":
        lines = re.findall(
            r"(?m)^(?:=+ )?((?:no tests ran|\d+ (?:passed|failed|skipped|deselected|"
            r"errors?|warnings?|xfailed|xpassed)).*?) in [\d.]+s",
            text,
        )
        found = [passed(line) for line in lines[-1:]]
        if ran := re.findall(r"(?m)^Ran (\d+) tests? in ", text):
            result = re.findall(r"(?m)^(?:OK|FAILED) \((.*)\)$", text)
            other = re.findall(
                r"(?<!expected )(?:failures|errors|skipped)=(\d+)", "".join(result[-1:])
            )
            found.append(max(0, int(ran[-1]) - sum(map(int, other))))
    else:
        # Jest and Vitest, then Mocha, then the Node test runner.
        lines = re.findall(
            r"(?m)^\s*Tests:?\s+(.*\d+ (?:passed|failed|skipped|todo).*)$", text
        )
        found = [passed(line) for line in lines[-1:]]
        for pattern in (r"(?m)^\s*(\d+) passing\b", r"(?m)^(?:#|ℹ) pass (\d+)$"):
            if matches := re.findall(pattern, text):
                found.append(int(matches[-1]))
    return sum(found) if found else None


def execute(plan, files, limit=LIMIT, label="Test suite", collect=None):
    """Return the exit status and output of one bounded offline run."""
    if found := sandbox.problem():
        raise ValueError("No tests ran. " + found)
    with (
        tempfile.TemporaryDirectory(
            prefix="continuum-tests-", ignore_cleanup_errors=True
        ) as temp,
        console_view.working(label),
    ):
        base = Path(temp).resolve()
        scratch, decoy = base / "run", base / "outside"
        scratch.mkdir()
        decoy.mkdir()
        project = _copy(plan, files, scratch)
        command, env = sandbox.wrap(
            "" if sandbox.LINUX else profile(plan, scratch),
            plan.argv,
            environment(plan, scratch),
            read=granted(plan),
            write=(scratch,),
        )
        with subprocess.Popen(
            command,
            cwd=project,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as proc:
            try:
                output = _collect(
                    proc,
                    time.monotonic() + limit,
                    lambda: _stop(proc, scratch, decoy),
                )
            finally:
                _stop(proc, scratch, decoy)
        if collect and not proc.returncode:
            # Every program of this run has stopped, so the copy cannot change.
            collect(project)
        text = ANSI.sub("", output.decode(errors="replace"))
        text = text.replace(str(project), "<copy>").replace(str(scratch), "<temporary>")
        return proc.returncode, redact(clean(text))


def judge(session, files, row, table, code, number):
    """Trust a zero exit status only while the expected tests still run."""
    from continuum_code.agents.team import fingerprint

    if code:
        reason = f"exit status {code}"
        return False, reason + (f" · {number} passed" if number is not None else "")
    if number is None:
        return True, "exit status 0 · number of tests unknown, output not recognized"
    noun = "test" if number == 1 else "tests"
    if not number:
        return False, "exit status 0, but no test passed"
    key = fingerprint(runner.scripts(files))
    if files == session.base:
        with session.store.db as db:
            db.execute(
                f"UPDATE {table} SET tests=?,scripts=? WHERE project=?",
                (number, key, session.store.key),
            )
    elif row["scripts"] == key and row["tests"] and number < row["tests"]:
        return False, (
            f"only {number} {noun} passed. The same test files gave {row['tests']} "
            "before this change"
        )
    return True, f"exit status 0 · {number} {noun} passed"


def run(session, files, builtin, *, limit=LIMIT):
    """Use the container or approved command when set, or the built-in runners."""
    if container.choice(session.store):
        options = getattr(builtin, "keywords", {})
        return container.run(
            session, files, reached=options.get("reached"), limit=limit
        )
    if not approved(session.store):
        return builtin(files, session.root)
    plan = current(session, files)
    print("  ›", LABEL, "· restricted temporary copy · offline", flush=True)
    try:
        code, text = execute(plan, files, limit)
    except LimitReached as exc:
        print("  ×", exc)
        activity.note("tests failed")
        return False, f"{LABEL} · {exc}"
    row, number = approved(session.store), count(plan.kind, text)
    passed, reason = judge(session, files, row, "test_commands", code, number)
    summary = f"{LABEL} · {reason}"
    if not console_view.active():
        print(text[-1800:])
    elif not passed:
        print(text[-350:])
    print("  " + summary)
    activity.note("tests passed" if passed else "tests failed")
    return passed, (ends(text, 1700) + "\n" + summary).strip()


# This module needs the shared limits above.
from continuum_code.execution import container
