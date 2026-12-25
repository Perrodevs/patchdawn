"""Third-party MCP servers that are already installed, each with its own limits.

PatchDawn never installs or updates one. The user names the command and grants
folders, a network or variables one by one. Any change in the code asks again.
"""

import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from continuum_code.execution import dependencies, owned, project_tests
from continuum_code.security import network, sandbox
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact

NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
VARIABLE = re.compile(r"[A-Z_][A-Z0-9_]{0,63}")
FILES, SIZE = 60_000, 600_000_000
LAUNCHERS = {"npx", "uvx", "bunx", "pnpx", "docker", "podman", "sh", "bash", "zsh"}
USAGE = (
    "Use /mcp add NAME [--read FOLDER] [--write FOLDER] [--network] [--env NAME] "
    "-- COMMAND [ARGUMENTS]"
)


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS mcp_servers(
        project TEXT NOT NULL, name TEXT NOT NULL, created REAL NOT NULL,
        request TEXT NOT NULL, identity TEXT NOT NULL, PRIMARY KEY(project,name))""")


def find(store, name):
    return store.db.execute(
        "SELECT * FROM mcp_servers WHERE project=? AND name=?", (store.key, name)
    ).fetchone()


def names(store):
    return [
        row[0]
        for row in store.db.execute(
            "SELECT name FROM mcp_servers WHERE project=? ORDER BY name", (store.key,)
        )
    ]


# Request ----------------------------------------------------------------------


def parse(text):
    try:
        words = shlex.split(text)
    except ValueError:
        raise ValueError(USAGE) from None
    if "--" not in words:
        raise ValueError(USAGE)
    split = words.index("--")
    options, argv = words[:split], words[split + 1 :]
    request = {"argv": argv, "read": [], "write": [], "env": [], "network": False}
    if not options or not NAME.fullmatch(options[0]) or not argv:
        raise ValueError(USAGE)
    name, rest = options[0], options[1:]
    while rest:
        option = rest.pop(0)
        if option == "--network":
            request["network"] = True
        elif option in ("--read", "--write", "--env") and rest:
            request[option[2:]].append(rest.pop(0))
        else:
            raise ValueError(USAGE)
    if any(not VARIABLE.fullmatch(v) for v in request["env"]):
        raise ValueError("Variable names use capital letters, digits and _.")
    return name, request


def _shared(value):
    """A folder the user names. Broad or private ones are never shared."""
    path = Path(os.path.expanduser(value))
    if not path.is_absolute() or path.resolve() != path or not path.is_dir():
        raise ValueError(f"{clean(value)} must be a full path to a real folder.")
    home = Path.home().resolve()
    if home.is_relative_to(path) or any(
        part.startswith(".") for part in path.relative_to(path.anchor).parts
    ):
        raise ValueError("Choose a project folder, not your home or a hidden folder.")
    if path.is_relative_to(home / "Library") or path.is_relative_to("/System"):
        raise ValueError("System folders cannot be shared.")
    return path


def _package(entry):
    """The installed folder that holds this program and what it imports."""
    for folder in reversed(entry.parents):
        if folder.name == "node_modules" or (folder / "pyvenv.cfg").is_file():
            return folder
    for folder in entry.parents:
        if (folder / "package.json").is_file():
            return folder
    return entry.parent


def digest(folder):
    """Hash every name and file, so an update cannot replace approved code."""
    total, count, size = hashlib.sha256(), 0, 0
    for root, folders, files in os.walk(folder):
        folders.sort()
        links = [f for f in folders if os.path.islink(os.path.join(root, f))]
        for name in sorted([*files, *links]):
            path = os.path.join(root, name)
            relative = os.path.relpath(path, folder)
            if "__pycache__" in relative.split(os.sep):
                continue
            info = os.lstat(path)
            count += 1
            size += info.st_size
            if count > FILES or size > SIZE:
                raise ValueError("The installed package is too large to verify.")
            if stat.S_ISLNK(info.st_mode):
                content = b"link " + os.fsencode(os.readlink(path))
            elif stat.S_ISREG(info.st_mode):
                with open(path, "rb") as stream:
                    content = hashlib.file_digest(stream, "sha256").digest()
            else:
                raise ValueError("The package has a special file.")
            total.update(os.fsencode(relative) + b"\0" + content + b"\n")
    return total.hexdigest()


def _python(entry):
    """The interpreter of a virtual environment script, and its real program."""
    with entry.open("rb") as stream:
        first = stream.readline(500).decode(errors="replace").strip()
    interpreter = Path(first.removeprefix("#!").strip().split(" ")[0])
    if not first.startswith("#!") or "python" not in first or not interpreter.is_file():
        raise ValueError(f"{entry.name} is not a program that can run here.")
    return interpreter


def plan(root, request):
    """Describe what would run now. The caller compares its identity."""
    argv = list(request["argv"])
    first = os.path.expanduser(argv[0])
    if Path(first).name in LAUNCHERS:
        raise ValueError(
            f"{Path(first).name} can download or start other programs. Install the "
            "server yourself and name its program, such as node /path/to/index.js."
        )
    found = first if os.path.isabs(first) else shutil.which(first, path=_path())
    if not found or not os.path.isfile(found):
        raise ValueError(f"{clean(argv[0])} was not found on this Mac.")
    entry = Path(found)
    if entry.resolve().is_relative_to(root) or entry.is_relative_to(root):
        raise ValueError("A server cannot come from the project it will read.")
    rest = argv[1:]
    program = entry.resolve()
    with program.open("rb") as stream:
        binary = stream.read(4) in dependencies.MACH_O
    # /path/venv/bin/python is a link to a shared interpreter. Keep the link.
    launch = [str(entry)]
    if binary:
        script = next((a for a in rest if not a.startswith("-")), "")
        path = Path(os.path.expanduser(script))
        if path.is_absolute() and path.is_file():
            path = path.resolve()
            rest[rest.index(script)] = str(path)
            folder = _package(path)
        elif re.fullmatch(r"(?:node|python[\d.]*)", program.name):
            if (entry.parent.parent / "pyvenv.cfg").is_file():
                folder = entry.parent.parent
            else:
                raise ValueError("Name the full path of the server file.")
        else:
            folder = program.parent if program.parent.name != "bin" else None
    else:
        head = program.read_bytes()[:200].split(b"\n", 1)[0]
        folder = _package(program)
        if head.startswith(b"#!") and b"node" in head:
            node = shutil.which("node", path=_path())
            if not node:
                raise ValueError("Node is not installed.")
            launch = [os.path.realpath(node), str(program)]
        else:
            launch = [str(_python(entry)), str(entry)]
        program = Path(launch[0]).resolve()
    if folder and (
        Path.home().resolve().is_relative_to(folder) or len(folder.parts) < 3
    ):
        raise ValueError("The server needs its own folder.")
    if folder and folder.resolve().is_relative_to(root):
        raise ValueError("A server cannot come from the project it will read.")
    python = "python" in program.name.lower()
    stub = program.parent.parent / "Resources/Python.app/Contents/MacOS/Python"
    runtime = (
        dependencies._python_runtime(program)
        if python
        else dependencies._homebrew(program)
    )
    shared = [_shared(v) for v in request["read"]]
    writable = [_shared(v) for v in request["write"]]
    identity = {
        "command": [launch, rest],
        "program": dependencies._program(program),
        "code": digest(folder) if folder else "",
    }
    return dependencies.Plan(
        kind="server",
        argv=(*launch, *rest),
        executable=program,
        source=str(folder or program),
        identity=identity,
        folders=tuple(p for p in (folder, *shared, *writable) if p),
        links=(),
        runtime=tuple(runtime),
        executables=(
            program,
            Path(launch[0]),
            *((stub,) if python and stub.is_file() else ()),
        ),
    )


def _path():
    return os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"])


# Approval ---------------------------------------------------------------------


def describe(name, request, found):
    def listed(values, none):
        return ", ".join(values) or none

    values = [
        f"Server {name}",
        "  Command   " + shlex.join(found.argv),
        f"  Code      {found.source}",
        t("  Version   {value}", value=(found.identity["code"] or "one program")[:16]),
        t("  Reads     its own code, ")
        + listed(request["read"] + request["write"], t("no other folder")),
        "  Writes    " + listed(request["write"], "nothing"),
        "  Network   "
        + (
            t("any internet address, but no other program on this Mac")
            if request["network"]
            else "none"
        ),
        "  Variables " + listed(request["env"], "none"),
        "",
        t("  This is code from someone else. It runs with these limits only"),
        t("  while connected. You approve each call and see the exact data."),
    ]
    if request["network"] and (request["read"] or request["write"]):
        values.append(t("  ▲ It could send what it reads to the internet."))
    if request["network"] and request["env"]:
        values.append(t("  ▲ It could send the values of those variables anywhere."))
    return [clean(redact(v)) for v in values]


def add(session, text, yes):
    name, request = parse(text)
    if request["network"] and sandbox.LINUX:
        raise ValueError(
            "On Linux, a server with a network could also reach programs on this "
            "computer. Add it without --network."
        )
    if find(session.store, name):
        raise ValueError(f"{name} already exists. Use /mcp remove {name} first.")
    if missing := [v for v in request["env"] if v not in os.environ]:
        print(t("  ▲ Not set in this terminal ·"), ", ".join(missing))
    found = plan(session.root, request)
    console_view.details(describe(name, request, found))
    if not yes(t("Allow {name} with exactly these limits in this project?", name=name)):
        print(t("  Not added. Nothing ran."))
        return
    again = plan(session.root, request)
    if again.identity != found.identity:
        raise ValueError("The server changed during confirmation. Nothing approved.")
    with session.store.exclusive(), session.store.db as db:
        db.execute(
            "INSERT INTO mcp_servers VALUES(?,?,?,?,?)",
            (
                session.store.key,
                name,
                time.time(),
                json.dumps(request),
                json.dumps(found.identity),
            ),
        )
    print(t("  ✓ Added · /mcp start {name}", name=name))


def remove(session, name, yes):
    if not find(session.store, name):
        raise ValueError("Unknown server. See /mcp servers.")
    if yes(t("Remove {name} and its limits? The installed files stay.", name=name)):
        if session.mcp.source == name:
            session.mcp.close()
        with session.store.exclusive(), session.store.db as db:
            db.execute(
                "DELETE FROM mcp_servers WHERE project=? AND name=?",
                (session.store.key, name),
            )
        print(t("  Removed."))


def listing(store):
    for name in names(store):
        request = json.loads(find(store, name)["request"])
        limits = [
            *("reads " + v for v in request["read"]),
            *("writes " + v for v in request["write"]),
            *(["network"] if request["network"] else []),
            *("variable " + v for v in request["env"]),
        ]
        yield f"{name} · {', '.join(limits) or 'no extra access'}"


# Run --------------------------------------------------------------------------

# Name lookups go through a macOS service. Local programs, such as a model
# server or a database, stay out of reach.
CONNECT = (
    "(allow network-outbound)(allow system-socket)"
    '(deny network-outbound (remote ip "localhost:*"))'
    '(allow network-outbound (literal "/private/var/run/mDNSResponder"))'
    '(allow mach-lookup (global-name "com.apple.dnssd.service")'
    ' (global-name "com.apple.trustd.agent") (global-name "com.apple.trustd")'
    ' (global-name "com.apple.SystemConfiguration.configd"))'
    '(allow file-read* (literal "/private/etc/resolv.conf")'
    ' (literal "/private/etc/hosts") (subpath "/private/etc/ssl")'
    ' (subpath "/Library/Keychains"))'
)


def profile(found, scratch, request):
    text = project_tests.profile(found, scratch)
    for folder in request["write"]:
        text += "(allow file-write* " + project_tests._rule("subpath", folder) + ")"
    return text + (CONNECT if request["network"] else "")


def approved(session, name):
    row = find(session.store, name)
    if not row:
        raise ValueError("Unknown server. See /mcp servers.")
    request = json.loads(row["request"])
    found = plan(session.root, request)
    if json.loads(json.dumps(found.identity)) != json.loads(row["identity"]):
        raise ValueError(
            f"{name} changed since you approved it. Nothing ran. Check the update, then "
            f"use /mcp remove {name} and /mcp add again."
        )
    if request["network"]:
        network.require(f"MCP server {name}")
    return request, found


def launch(found, request, base):
    """Start in a private folder that is deleted on disconnect."""
    scratch = base / "run"
    for folder in (scratch, scratch / "home", scratch / "tmp"):
        folder.mkdir()
    env = {
        "HOME": str(scratch / "home"),
        "TMPDIR": str(scratch / "tmp"),
        "PATH": os.pathsep.join([str(found.executable.parent), "/usr/bin", "/bin"]),
        "LANG": "en_US.UTF-8",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        **({} if request["network"] else {"OPENSSL_CONF": "/dev/null"}),
        **{name: os.environ[name] for name in request["env"] if name in os.environ},
    }
    command, env = sandbox.wrap(
        "" if sandbox.LINUX else profile(found, scratch, request),
        found.argv,
        env,
        read=project_tests.granted(found),
        write=(scratch, *request["write"]),
    )
    proc = subprocess.Popen(
        command,
        cwd=scratch,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
        start_new_session=True,
    )
    return proc, owned.Family(proc).stop


def start(session, name):
    if problem := sandbox.problem():
        raise ValueError("MCP needs isolation. " + problem)
    request, found = approved(session, name)
    directory = tempfile.TemporaryDirectory(
        prefix="continuum-mcp-", ignore_cleanup_errors=True
    )
    session.mcp.open(
        name, directory, lambda: launch(found, request, Path(directory.name).resolve())
    )
