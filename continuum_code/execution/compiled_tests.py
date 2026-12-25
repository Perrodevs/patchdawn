"""Standalone offline Rust and Go tests. Build and test have distinct sandbox profiles."""

import json
import os
import platform
import re
import select
import subprocess
import tempfile
import time
from pathlib import Path

from continuum_code.core import activity
from continuum_code.execution import owned
from continuum_code.security import sandbox
from continuum_code.security.sandbox import PRIVATE_PROCESSES
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, ends, redact, safe_name

CLT = Path("/Library/Developer/CommandLineTools")
TARGET = "unknown-linux-gnu" if sandbox.LINUX else "apple-darwin"
TIMEOUT = 60
LIMIT = 1024 * 1024


def executable(suite, project=None):
    """Find an installed compiler without invoking a project-selected toolchain."""
    name = {"rust": "rustc", "go": "go"}[suite]
    paths = [
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
        Path("/usr/local/go/bin"),
    ]
    arch = {"arm64": "aarch64", "x86_64": "x86_64"}.get(platform.machine())
    if suite == "rust" and arch:
        paths.insert(
            0,
            Path.home() / ".rustup/toolchains" / f"stable-{arch}-{TARGET}" / "bin",
        )
    paths.extend(Path(p) for p in os.get_exec_path() if os.path.isabs(p))
    for directory in paths:
        candidate = directory / name
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        resolved = candidate.resolve()
        if resolved.name != name or resolved.parent.name != "bin":
            continue
        if project and (
            resolved.is_relative_to(project) or candidate.is_relative_to(project)
        ):
            continue
        return str(resolved)
    return None


def _path(rule, path):
    return f"({rule} {json.dumps(str(path), ensure_ascii=False)})"


def _profile(root, exe, scratch=None, suite=None):
    read = [
        root,
        "/System",
        "/usr/lib",
        "/usr/share",
        "/dev/null",
        "/dev/random",
        "/dev/urandom",
    ]
    allowed = [_path("literal", exe)]
    rules = "(version 1)(deny default)(allow sysctl-read)(allow file-read-metadata)"
    # dyld opens the root directory before locating the system cache. This
    # exact directory rule does not grant access to its descendant files.
    rules += '(allow file-read-data (require-all (literal "/") (vnode-type DIRECTORY)))'
    if scratch:
        home = Path(exe).parent.parent
        rules += (
            "(allow process-fork)(allow file-write* "
            + _path("subpath", scratch)
            + ' (literal "/dev/null"))'
        )
        if suite == "rust":
            read.extend([home / "lib", home / "bin", CLT])
            allowed.extend(
                _path("literal", CLT / "usr/bin" / tool) for tool in ("clang", "ld")
            )
        else:
            read.extend(home / d for d in ("lib", "pkg", "src", "VERSION", "go.env"))
            allowed.append(_path("subpath", home / "pkg/tool"))
    return (
        rules
        + "(allow process-exec "
        + " ".join(allowed)
        + ")(allow file-read* "
        + _path("literal", exe)
        + " "
        + " ".join(_path("subpath", p) for p in read)
        + ")"
        + PRIVATE_PROCESSES
    )


def _invoke(args, limits, cwd, env, deadline):
    root, exe, *build = limits
    grants = {"read": [root, exe]}
    if build:
        # The compiler's own folder. The copy stays readable and only build is not.
        grants = {"read": [root, Path(exe).parent.parent], "write": build[:1]}
    command, env = sandbox.wrap(_profile(*limits), args, env, **grants)
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as proc:
        family = owned.Family(proc)
        output = bytearray()
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([proc.stdout], [], [], left)[0]:
                    raise ValueError("Compilation or test timed out.")
                block = os.read(proc.stdout.fileno(), 8192)
                if not block:
                    break
                output.extend(block)
                if len(output) > LIMIT:
                    raise ValueError("Compiler or test output exceeded 1 MiB.")
            owned.wait(proc, max(0, deadline - time.monotonic()))
        finally:
            family.stop()
    if proc.returncode and not output:
        output.extend(
            f"Sandboxed process stopped with code {proc.returncode}.".encode()
        )
    return proc.returncode == 0, redact(clean(output.decode(errors="replace")))


def _commands(suite, files, source, scratch, exe):
    tools = Path("/usr/bin") if sandbox.LINUX else CLT / "usr/bin"
    linker = tools / ("cc" if sandbox.LINUX else "clang")
    env = {"TMPDIR": str(scratch), "HOME": str(scratch), "PATH": str(tools)}
    if suite == "rust":
        if not sandbox.LINUX:
            env["SDKROOT"] = str(CLT / "SDKs/MacOSX.sdk")
        for name, text in sorted(files.items()):
            if name.endswith(".rs") and ("#[test]" in text or "#[cfg(test)]" in text):
                yield (
                    source,
                    name,
                    env,
                    [
                        exe,
                        "--edition=2021",
                        "--test",
                        "--crate-name",
                        "continuum_test",
                        "-C",
                        "linker=" + str(linker),
                        "./" + name,
                    ],
                )
    else:
        env.update(
            GOROOT=str(Path(exe).parent.parent),
            GOPATH=str(scratch / "gopath"),
            GOCACHE=str(scratch / "cache"),
            GO111MODULE="off",
            GOTOOLCHAIN="local",
            GOFLAGS="",
            GOENV="off",
            GOTELEMETRY="off",
            CGO_ENABLED="0",
            GOPROXY="off",
            GOSUMDB="off",
            GOMAXPROCS="2",
        )
        for path in sorted(
            {Path(name).parent for name in files if name.endswith("_test.go")}
        ):
            yield source / path, str(path), env, [exe, "test", "-c"]


def run(files, suite, project=None):
    exe = executable(suite, project)
    if not exe:
        return False, f"{suite} compiler unavailable. Check /doctor."
    if found := sandbox.problem():
        return False, "No tests ran. " + found
    if suite == "rust" and sandbox.LINUX and not Path("/usr/bin/cc").is_file():
        return False, "Rust requires a C compiler in /usr/bin/cc."
    if suite == "rust" and not sandbox.LINUX and not (CLT / "usr/bin/clang").is_file():
        return False, "Rust requires the installed Apple Command Line Tools."
    with (
        tempfile.TemporaryDirectory(prefix="continuum-build-") as d,
        console_view.working(t("Test suite")),
    ):
        root = Path(d).resolve()
        source = root / "source"
        scratch = root / "build"
        source.mkdir()
        scratch.mkdir()
        for name, text in files.items():
            if not safe_name(name):
                return False, "Invalid test path."
            if name.endswith(".rs" if suite == "rust" else ".go"):
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
        jobs = list(_commands(suite, files, source, scratch, exe))
        if not 1 <= len(jobs) <= 32:
            return False, "Select one to 32 standalone test targets."
        deadline = time.monotonic() + TIMEOUT
        logs = []
        for i, (cwd, label, env, args) in enumerate(jobs):
            stage = "build"
            binary = scratch / f"suite-{i}"
            try:
                ok, out = _invoke(
                    [*args, "-o", str(binary)],
                    (root, exe, scratch, suite),
                    cwd,
                    env,
                    deadline,
                )
                if ok and binary.is_file() and not binary.is_symlink():
                    stage = "run"
                    args = [
                        str(binary),
                        "--test-threads=1" if suite == "rust" else "-test.v",
                    ]
                    ok, out = _invoke(args, (root, binary), cwd, {"PATH": ""}, deadline)
                    pattern = (
                        r"^test result: ok\. [1-9]"
                        if suite == "rust"
                        else r"^--- PASS: "
                    )
                    ok = ok and bool(re.search(pattern, out, re.MULTILINE))
                else:
                    ok = False
            except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                ok, out = False, redact(clean(error))
            detail = (
                out[-900:] if ok else "Failed or no effective tests. " + ends(out, 900)
            )
            line = f"{suite} · {label} · {stage} · {detail}".replace(
                str(root), "<copy>"
            )
            print(line)
            logs.append(line)
            if not ok:
                activity.note("tests failed")
                return False, line
        activity.note("tests passed")
        return True, "\n".join(logs)[-1800:]
