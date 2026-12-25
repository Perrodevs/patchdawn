"""Optional tests inside Apple's container tool, one small Linux VM per run.

PatchDawn never installs the tool, starts its service or downloads an image.
Once a project uses a container, its tests never fall back to another method.
"""

import json
import os
import platform
import re
import secrets
import shlex
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from continuum_code.core import activity
from continuum_code.execution import project_tests, runner
from continuum_code.security.network import CONTAINERS, WATCH
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, ends, redact, safe_name

USAGE = "Use /container, /container use IMAGE [-- COMMAND] or /container off."
IMAGE = re.compile(r"[a-z0-9][A-Za-z0-9._/:@-]{0,254}")
WORK = "/work"
CPUS, MEMORY = "2", "2G"
LIMIT = 600
PROGRAMS = {"unittest": "python3", "node": "node", "typescript": "node"}


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS test_containers(
        project TEXT PRIMARY KEY, created REAL NOT NULL, image TEXT NOT NULL,
        digest TEXT NOT NULL, command TEXT NOT NULL,
        tests INTEGER, scripts TEXT)""")


def choice(store):
    return store.db.execute(
        "SELECT * FROM test_containers WHERE project=?", (store.key,)
    ).fetchone()


def tool():
    """Only the places where its installers put it, never a project's PATH."""
    return next((p for p in CONTAINERS if os.access(p, os.X_OK)), None)


def _environment():
    # The tool keeps its settings in the home folder. None of this enters the VM.
    return {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}


def _ask(*args, limit=20):
    path = tool()
    if not path:
        raise ValueError("Apple's container tool is not installed. Nothing ran.")
    try:
        return subprocess.run(
            [path, *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=_environment(),
            timeout=limit,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("The container tool did not answer. Nothing ran.") from None


def running():
    return _ask("system", "status").returncode == 0


def digest(image):
    """Identify the exact downloaded Linux image for this Mac."""
    if not running():
        raise ValueError(
            "The container service is stopped. Start it yourself with "
            "container system start. Nothing ran."
        )
    result = _ask("image", "inspect", image)
    if result.returncode:
        raise ValueError(
            f"Image {image} is not on this Mac. PatchDawn never downloads one. Get it "
            f"yourself with container image pull {image}. Nothing ran."
        )
    wanted = {"arm64": "arm64", "x86_64": "amd64"}.get(platform.machine())
    try:
        found = [
            variant["digest"]
            for item in json.loads(result.stdout)
            for variant in item["variants"]
            if variant["platform"]["os"] == "linux"
            and variant["platform"]["architecture"] == wanted
        ]
    except (ValueError, TypeError, KeyError):
        found = []
    if len(found) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(found[0])):
        raise ValueError(f"Could not identify image {image} for this Mac. Nothing ran.")
    return found[0]


def current(store):
    row = choice(store)
    if digest(row["image"]) != row["digest"]:
        raise ValueError(
            f"Image {row['image']} changed since you approved it. Nothing ran. "
            "Review it with /container use, or stop with /container off."
        )
    return row


# Command ----------------------------------------------------------------------


def _command_text(row):
    return clean(redact(shlex.join(json.loads(row["command"]))))


def status(session):
    row = choice(session.store)
    path = tool()
    yield t("Container tests · ") + (
        t("on · {image}", image=row["image"]) if row else t("off")
    )
    yield t("  Tool      ") + (path or t("not installed. It is optional, from Apple"))
    if path:
        yield t("  Service   ") + (t("running") if running() else t("stopped"))
    if row:
        yield t("  Command   ") + (_command_text(row) or t("the built-in test runner"))
        yield t("  Image     ") + row["digest"]
    yield "  " + said(USAGE).removeprefix("Use ").removeprefix("Usa ")


def use(session, text, yes):
    image, separator, tail = text.partition(" -- ")
    image = image.strip()
    try:
        argv = shlex.split(tail)
    except ValueError:
        raise ValueError(USAGE) from None
    if not IMAGE.fullmatch(image) or (separator and not argv):
        raise ValueError(USAGE)
    found = digest(image)
    lines = [
        t("Container for this project's tests"),
        t("  Project   ") + str(session.root),
        t("  Tool      ") + str(tool()),
        t("  Image     ") + image,
        f"            {found}",
        t("  Command   ") + (shlex.join(argv) or t("the built-in test runner")),
        t(
            "  Limits    {cpus} processors, {memory} memory, {value} minutes",
            cpus=CPUS,
            memory=MEMORY,
            value=LIMIT // 60,
        ),
        "",
        t("  Each run gets its own Linux virtual machine without a network."),
        t("  It sees a temporary copy of the project's text files and nothing"),
        t("  else on this Mac. The machine is deleted at the end."),
        "",
        t("  The image must already contain the language and its packages."),
        t("  Programs built for macOS do not work inside it."),
    ]
    console_view.details([clean(redact(line)) for line in lines])
    if not yes(t("Run this project's tests in this container? Each task still asks.")):
        print(t("  Not approved. Nothing changed."))
        return
    if digest(image) != found:
        raise ValueError("Image changed during confirmation. Nothing approved.")
    with session.store.exclusive(), session.store.db as db:
        db.execute(
            "INSERT OR REPLACE INTO test_containers VALUES(?,?,?,?,?,NULL,NULL)",
            (session.store.key, time.time(), image, found, json.dumps(argv)),
        )
    # An earlier permission named another way to run the tests.
    session.verified = None
    print(t("  ✓ Container on. Try it with /test"))


def command(session, text, yes):
    action, _, value = text.partition(" ")
    if not text:
        for line in status(session):
            print("  " + clean(line))
    elif action == "use" and value.strip():
        use(session, value.strip(), yes)
    elif text == "off":
        if not choice(session.store):
            print(t("  Container tests are already off."))
        elif yes(t("Stop using the container? Tests go back to the macOS sandbox.")):
            with session.store.exclusive(), session.store.db as db:
                db.execute(
                    "DELETE FROM test_containers WHERE project=?", (session.store.key,)
                )
            session.verified = None
            print(t("  Container off."))
    else:
        raise ValueError(USAGE)


# Run --------------------------------------------------------------------------


def arguments(path, name, row, argv, project, cidfile):
    return [
        path,
        # The offline guard accepts a run only when it starts like this.
        "run",
        "--network",
        "none",
        "--rm",
        "--name",
        name,
        "--cidfile",
        str(cidfile),
        "--progress",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp",
        "--cap-drop",
        "ALL",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--cpus",
        CPUS,
        "--memory",
        MEMORY,
        *(
            part
            for pair in (
                "CI=1",
                "NO_COLOR=1",
                "HOME=/tmp",
                "PYTHONDONTWRITEBYTECODE=1",
            )
            for part in ("--env", pair)
        ),
        "--mount",
        f"type=bind,source={project},target={WORK}",
        "--workdir",
        WORK,
        "--entrypoint",
        argv[0],
        row["image"],
        *argv[1:],
    ]


def _copy(files, project):
    project.mkdir()
    for name, text in files.items():
        if not safe_name(name):
            raise ValueError("Invalid test path.")
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    # The folder above stays private. Inside the VM another user id may read it.
    for folder, _, names in os.walk(project):
        os.chmod(folder, 0o777)
        for name in names:
            os.chmod(Path(folder, name), 0o666)


@contextmanager
def _watched(path, name):
    """Delete the machine even when PatchDawn is killed or its window closes."""
    with subprocess.Popen(
        ["/bin/sh", "-c", WATCH, path, name],
        env=_environment(),
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as watcher:
        try:
            yield
        finally:
            try:
                watcher.stdin.write(b"done\n")
                watcher.stdin.close()
            except OSError:
                pass


def execute(row, files, argv, limit):
    """Return the exit status and raw output of one run in its own machine."""
    path, name = tool(), "patchdawn-" + secrets.token_hex(8)
    with (
        tempfile.TemporaryDirectory(
            prefix="continuum-tests-", ignore_cleanup_errors=True
        ) as temp,
        console_view.working(t("Container tests")),
        _watched(path, name),
    ):
        base = Path(temp).resolve()
        if "," in str(base):
            raise ValueError("The temporary folder name is not supported.")
        project, cidfile = base / "project", base / "started"
        _copy(files, project)
        with subprocess.Popen(
            arguments(path, name, row, argv, project, cidfile),
            env=_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as proc:
            finished = False
            try:
                output = project_tests._collect(
                    proc, time.monotonic() + limit, lambda: None
                )
                finished = True
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                # Stopping the tool does not stop the machine it started.
                gone = finished
                try:
                    _ask("delete", "--force", name)
                    if not finished:
                        gone = _ask("inspect", name).returncode != 0
                except ValueError:
                    gone = False
                if not gone:
                    print(
                        t(
                            "  ▲ Could not confirm that {name} stopped. Check it with container list --all",
                            name=name,
                        )
                    )
        if not cidfile.exists():
            reason = ends(redact(clean(output.decode(errors="replace"))), 400).strip()
            raise ValueError(f"The container did not start. No tests ran. {reason}")
        return proc.returncode, bytes(output)


def count(text):
    """The command can use any test tool, so accept the one that is recognized."""
    found = [project_tests.count(kind, text) for kind in ("python", "node", "cargo")]
    return max((n for n in found if n is not None), default=None)


def _suite(row, files, name, reached, limit):
    argv, token = runner.arguments(files, name, PROGRAMS[name], reached)
    code, output = execute(row, files, argv, limit)
    if token:
        output = reached.take(output, token)
    text = project_tests.ANSI.sub("", output.decode(errors="replace"))
    return runner.verdict(name, code, redact(clean(text)))


def run(session, files, *, reached=None, limit=LIMIT):
    row = current(session.store)
    argv = json.loads(row["command"])
    names = [project_tests.LABEL] if argv else runner.suites(files)
    unsupported = [n for n in names if not argv and n not in PROGRAMS]
    if unsupported:
        raise ValueError(
            f"{', '.join(unsupported)} tests need a command in a container, such as "
            "/container use IMAGE -- cargo test --offline. Nothing ran."
        )
    if not names:
        return False, "No supported tests."
    results = []
    for name in names:
        print(
            t(
                "  › {name} · container {image} · no network",
                name=name,
                image=row["image"],
            ),
            flush=True,
        )
        try:
            if argv:
                code, output = execute(row, files, argv, limit)
                text = project_tests.ANSI.sub("", output.decode(errors="replace"))
                text = redact(clean(text))
                passed, reason = project_tests.judge(
                    session, files, row, "test_containers", code, count(text)
                )
                summary = f"{project_tests.LABEL} · {reason}"
                log = (ends(text, 1700) + "\n" + summary).strip()
            else:
                passed, log = _suite(row, files, name, reached, limit)
                summary = ""
        except project_tests.LimitReached as exc:
            passed, log = False, f"FAILED · {name} · {exc}"
            summary = str(exc)
        if not console_view.active():
            print(log)
        elif not passed:
            print(log[-350:])
        if summary and console_view.active():
            print("  " + summary)
        results.append((passed, log))
    passed = all(ok for ok, _ in results)
    activity.note("tests passed" if passed else "tests failed")
    return passed, "\n".join(log for _, log in results)
