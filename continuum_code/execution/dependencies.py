"""Resolve one project test command and the installed dependencies it may read.

Nothing here runs project code, installs packages or contacts a registry.
"""

import ast
import hashlib
import json
import os
import re
import shlex
import stat
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from continuum_code.execution import compiled_tests
from continuum_code.execution.runner import node_executable
from continuum_code.security.exclusions import Exclusions
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import has_credential, has_secret

SCRIPT = "package.json"
SUPPORTED = (
    "Use node, a tool from node_modules/.bin, python, a tool from the project's "
    ".venv, or cargo test."
)
INSTALLERS = {"npm", "npx", "pnpm", "yarn", "bun", "bunx", "corepack"}
INSTALLERS |= {"pip", "pip3", "pipx", "uv", "uvx", "poetry", "pdm", "conda"}
VENVS = (".venv", "venv", "env")
# Files the snapshot leaves out because of their name or their heuristics. Tests
# need them, so they are copied when they hold no apparent credential.
EXTRAS = (
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "Cargo.lock",
    "pytest.ini",
    "tox.ini",
    "setup.cfg",
    ".babelrc",
    ".babelrc.json",
    ".swcrc",
    ".mocharc.json",
    ".mocharc.yml",
    ".mocharc.yaml",
    ".mocharc.js",
    ".mocharc.cjs",
    "ruff.toml",
    ".ruff.toml",
)
LOCKS = (
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "Cargo.lock",
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "pylock.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "dev-requirements.txt",
)
URL_LOGIN = re.compile(r"://[^/\s:@]*:[^\s@/]+@")
SHELL_SYNTAX = re.compile(r"[|&;<>()$`*?\[\]{}~!#\\\n]")
ASSIGNMENT = re.compile(r"([A-Z_][A-Z0-9_]*)=(.*)", re.DOTALL)
ALIAS = re.compile(r"(?:npm|pnpm|yarn)(?: run)? ([\w:.-]+)")
# Programs of macOS and Linux.
MACH_O = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\x7fELF")
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
SHELL = ("/bin/sh", "/bin/bash", "/usr/bin/env")
# Enough for common scripts and for the launchers that pnpm writes. None of
# these is setuid. Anything else, including /bin/ps, cannot start.
SHELL_TOOLS = (
    *("/bin/" + n for n in ("cat", "cp", "echo", "ls", "mkdir", "mv", "rm", "test")),
    *("/usr/bin/" + n for n in ("dirname", "false", "sed", "true", "uname")),
)


@dataclass(frozen=True)
class Plan:
    kind: str
    argv: tuple
    executable: Path
    source: str
    identity: dict = field(default_factory=dict)
    # Real folders of the project, readable but never writable.
    folders: tuple = ()
    # (path in the copy, real folder), or a path relative to the copy.
    links: tuple = ()
    runtime: tuple = ()
    executables: tuple = ()
    executable_folders: tuple = ()
    env: dict = field(default_factory=dict)
    python_path: tuple = ()
    extras: dict = field(default_factory=dict)
    # (registry folder, crate file name, real path, SHA-256)
    crates: tuple = ()
    cargo_config: str = ""
    notes: tuple = ()

    @property
    def shell(self):
        return self.argv[0] == "/bin/sh"


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, sort_keys=True).encode()
    return hashlib.sha256(value).hexdigest()


def _bytes(path, limit=20_000_000):
    """Read one regular file without following a final link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        return stream.read(limit)


def _without_dependencies(value):
    """Package names such as jsonwebtoken look like credentials to the filter."""
    if isinstance(value, dict):
        return {
            k: _without_dependencies(v)
            for k, v in value.items()
            if not k.lower().endswith("dependencies")
            and k not in ("overrides", "resolutions")
        }
    return value


def _shareable(name, text):
    if name in ("package.json", "Cargo.toml", "pyproject.toml"):
        try:
            data = (json if name.endswith(".json") else tomllib).loads(text)
        except (ValueError, RecursionError):
            return False
        # Strip the quotes and commas that make a name look like an assignment.
        flat = re.sub(r"[\"',{}\[\]:=]", " ", text)
        return not (
            has_credential(text)
            or URL_LOGIN.search(text)
            or has_secret(flat)
            or has_secret(json.dumps(_without_dependencies(data)))
        )
    return not has_secret(text)


def extras(root, files):
    """Return configuration missing from the snapshot, and names left out."""
    found, omitted = {}, []
    rules = Exclusions(root)
    for name in EXTRAS:
        if name in files:
            continue
        data = _bytes(root / name, 5_000_000)
        if data is None:
            continue
        try:
            text = data.decode()
        except UnicodeDecodeError:
            omitted.append(name)
            continue
        # Libraries often ignore Cargo.lock in Git, yet Cargo cannot work
        # offline without it and it names only public packages.
        ignored = name != "Cargo.lock" and rules.blocked(name)
        if ignored or not _shareable(name, text):
            omitted.append(name)
        else:
            found[name] = text
    return found, omitted


def _locks(root):
    return {
        name: digest(data)
        for name in LOCKS
        if (data := _bytes(root / name, 100_000_000)) is not None
    }


def _program(path):
    info = os.stat(path)
    return [str(path), info.st_size, info.st_mtime_ns]


def _own_folder(root, name):
    path = root / name
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(
            f"{name} is a link. Only a real folder inside the project can be approved."
        )
    return path


def _outside_links(folder):
    """List links that leave an approved folder. The sandbox blocks them anyway."""
    pending, found = [str(folder)], []
    inside = str(folder) + os.sep
    while pending:
        current = pending.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                if entry.is_symlink():
                    real = os.path.realpath(entry.path)
                    if not (real + os.sep).startswith(inside) and os.path.exists(real):
                        found.append((os.path.relpath(entry.path, folder), Path(real)))
                elif entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
    return sorted(found)


def _refuse_links(name, links):
    if links:
        listed = ", ".join(f"{name}/{path} → {real}" for path, real in links[:3])
        raise ValueError(
            f"Dependencies point outside {name}, so they cannot be approved. {listed}. "
            "Install a regular copy of them, then try again."
        )


# Node -------------------------------------------------------------------------


def _manifest(root, files, extra):
    text = files.get("package.json") or extra.get("package.json")
    if text is None:
        return {}
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("package.json is not valid JSON.") from None
    return value if isinstance(value, dict) else {}


def script(manifest):
    """Follow plain aliases such as "npm run unit". Return the script and its trail."""
    scripts = manifest.get("scripts")
    if not isinstance(scripts, dict):
        return "", {}
    trail, name = {}, "test"
    while True:
        text = scripts.get(name)
        if not isinstance(text, str) or not text.strip() or name in trail:
            return "", {}
        text = trail[name] = text.strip()
        alias = ALIAS.fullmatch(text)
        if not alias:
            return ("" if "no test specified" in text else text), trail
        name = alias[1]


def _package_bins(folder):
    """Map each tool to its file, as the package manager does in .bin."""
    bins = {}
    names = []
    for entry in sorted(os.listdir(folder)):
        if entry.startswith("@") and (folder / entry).is_dir():
            names.extend(f"{entry}/{n}" for n in sorted(os.listdir(folder / entry)))
        elif not entry.startswith("."):
            names.append(entry)
    for name in names:
        data = None
        real = (folder / name / "package.json").resolve()
        if real.is_relative_to(folder):
            data = _bytes(real, 2_000_000)
        try:
            value = json.loads(data).get("bin") if data else None
        except (ValueError, AttributeError, RecursionError):
            continue
        if isinstance(value, str):
            value = {name.rpartition("/")[2]: value}
        if isinstance(value, dict):
            for tool, path in value.items():
                if isinstance(path, str):
                    bins.setdefault(tool, []).append(os.path.join(name, path))
    return bins


def _node_tool(folder, tool, node):
    if "/" in tool or tool.startswith("."):
        raise ValueError(SUPPORTED)
    link = folder / ".bin" / tool
    target = link.resolve() if link.is_symlink() else None
    if target is None:
        found = _package_bins(folder).get(tool, [])
        if len(found) != 1:
            raise ValueError(
                f"{tool} was not found in node_modules. Install the project's "
                "dependencies yourself, then try again."
            )
        target = (folder / found[0]).resolve()
    if not target.is_relative_to(folder) or not target.is_file():
        raise ValueError(f"{tool} points outside node_modules and cannot be approved.")
    with target.open("rb") as stream:
        head = stream.read(200)
    relative = "./node_modules/" + target.relative_to(folder).as_posix()
    first = head.split(b"\n", 1)[0]
    if head[:4] in MACH_O:
        return (relative,), target
    if (first.startswith(b"#!") and b"node" in first) or target.suffix in (
        ".js",
        ".cjs",
        ".mjs",
    ):
        return (node, relative), target
    raise ValueError(f"{tool} is not a Node program. " + SUPPORTED)


def _node_folder(root, files):
    """Rebuild node_modules in the copy as links to the approved real folder."""
    if not os.path.lexists(root / "node_modules"):
        return (), (), {}
    folder = _own_folder(root, "node_modules")
    links, listing, local = [], {}, {}

    def add(name):
        path = folder / name
        real = path.resolve()
        if not real.is_relative_to(folder) and real.is_relative_to(root):
            # A workspace package is project code. Test the copy, not the original.
            place = real.relative_to(root).as_posix()
            if place != "." and any(n.startswith(place + "/") for n in files):
                local[name] = place
                links.append((f"node_modules/{name}", place))
                listing[name] = place
                return
        links.append((f"node_modules/{name}", folder / name))
        info = (
            (real / "package.json").stat() if (real / "package.json").is_file() else 0
        )
        listing[name] = info and [str(real), info.st_size, info.st_mtime_ns]

    for entry in sorted(os.listdir(folder)):
        # Tools write here. A link to the real folder would be read-only.
        if entry in (".cache", ".tmp", ".vite", ".vite-temp", ".vitest"):
            continue
        if entry.startswith("@") and not (folder / entry).is_symlink():
            for name in sorted(os.listdir(folder / entry)):
                add(f"{entry}/{name}")
        else:
            add(entry)
    _refuse_links(
        "node_modules",
        [
            (path, real)
            for path, real in _outside_links(folder)
            if path not in local
            and not (path.startswith(".bin/") and real.is_relative_to(root))
        ],
    )
    for name in (".package-lock.json", ".modules.yaml", ".yarn-integrity"):
        listing[name] = digest(_bytes(folder / name, 100_000_000) or b"")
    return (folder,), tuple(links), listing


def _node(root, files, request, extra):
    node = node_executable(root)
    if not node or Path(node).name != "node":
        raise ValueError(
            "Node is not installed, or only a version manager shim exists."
        )
    folders, links, listing = _node_folder(root, files)
    manifest = _manifest(root, files, extra)
    notes, env, trail, target = [], {}, {}, None
    if request is None:
        text, trail = script(manifest)
        if not text:
            raise ValueError("package.json has no test script.")
        source = "package.json scripts.test · " + text
        words = set(re.findall(r"[\w.-]+", text))
        if words & INSTALLERS:
            raise ValueError(
                "The test script calls a package manager, which cannot run here. "
                "Type the underlying command, for example /test setup node --test."
            )
        hooks = [
            hook + name
            for name in trail
            for hook in ("pre", "post")
            if hook + name in manifest.get("scripts", {})
        ]
        if hooks:
            notes.append(t("Hooks not run · ") + ", ".join(hooks))
        argv = None
        if not SHELL_SYNTAX.search(text):
            argv = _split(text)
            while argv and (match := ASSIGNMENT.fullmatch(argv[0])):
                env[match[1]] = match[2]
                argv.pop(0)
        if not argv:
            env = {}
            argv = ("/bin/sh", "-c", text)
    else:
        source, argv = t("typed by you"), list(request)
    if argv[0] == "node":
        argv = (node, *argv[1:])
    elif argv[0] != "/bin/sh":
        if not folders:
            raise ValueError("node_modules is missing. Install it yourself first.")
        prefix, target = _node_tool(folders[0], argv[0], node)
        argv = (*prefix, *argv[1:])
    shell = argv[0] == "/bin/sh"
    return Plan(
        "node",
        tuple(argv),
        Path(node),
        source,
        {
            t("test script"): trail,
            "dependencies": listing,
            "tool": digest(_bytes(target) or b"") if target else "",
        },
        folders=folders,
        links=links,
        runtime=_homebrew(node),
        executables=(node, *(SHELL + SHELL_TOOLS if shell else ("/usr/bin/env",))),
        executable_folders=folders,
        env=env,
        notes=tuple(notes),
    )


# Python -----------------------------------------------------------------------


def _homebrew(exe):
    for prefix in ("/opt/homebrew", "/usr/local"):
        if str(exe).startswith(prefix + "/"):
            return (Path(prefix, "Cellar"), Path(prefix, "opt"))
    return ()


def _venv(root):
    for name in VENVS:
        if (root / name / "pyvenv.cfg").is_file():
            return _own_folder(root, name)
    return None


def _python_runtime(exe):
    if found := _homebrew(exe):
        return found
    base = exe.parent.parent
    if base.is_relative_to(Path.home().resolve()):
        # A prefix such as ~/.local also holds private data. Never open all of it.
        lib = base / "lib"
        found = [
            *(lib.glob("python3.*") if lib.is_dir() else ()),
            *(lib.glob("libpython3*") if lib.is_dir() else ()),
            base / "Python",
            base / "Resources",
        ]
        return tuple(
            sorted(p for p in found if p.exists() and p.resolve().is_relative_to(base))
        )
    if len(base.parts) < 3:
        return ()
    return (base,)


def _inside(root, value):
    path = Path(os.path.normpath(value))
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else None


def _editable(root, folder, sites):
    """Map editable installs of this project to the copy, and refuse others."""
    found = []
    for site in sites:
        for path in sorted(site.glob("*.pth")):
            for line in (_bytes(path) or b"").decode(errors="replace").splitlines():
                line = line.strip()
                if not line or line.startswith(("#", "import ", "import\t")):
                    continue
                target = os.path.normpath(site / line)
                if Path(target).is_relative_to(folder):
                    continue
                place = _inside(root, target)
                if place is None:
                    _refuse_links(folder.name, [(path.name, Path(target))])
                found.append(place)
        for path in sorted(site.glob("__editable__*.py")):
            # setuptools stores {"package": "/path/to/package"} in its finder.
            try:
                tree = ast.parse(_bytes(path) or b"")
            except (SyntaxError, ValueError, RecursionError):
                tree = ast.Module([], [])
            for node in tree.body:
                target = node.target if isinstance(node, ast.AnnAssign) else None
                if isinstance(node, ast.Assign):
                    target = node.targets[0]
                if not isinstance(target, ast.Name) or target.id != "MAPPING":
                    continue
                try:
                    mapping = ast.literal_eval(node.value)
                    places = [(name, str(value)) for name, value in mapping.items()]
                except (ValueError, AttributeError, TypeError):
                    raise ValueError("Unsupported editable install.") from None
                for name, value in places:
                    place = _inside(root, value)
                    if place is None:
                        _refuse_links(folder.name, [(path.name, Path(value))])
                    if Path(value).name != name.rpartition(".")[2]:
                        raise ValueError(
                            f"The editable install renames {name}. That is not supported."
                        )
                    if "." not in name:
                        found.append(Path(place).parent.as_posix())
    return tuple(dict.fromkeys(found))


def _python(root, request):
    folder = _venv(root)
    if folder is None:
        raise ValueError(
            "No virtual environment found in .venv, venv or env inside the project."
        )
    link = folder / "bin/python"
    exe = link.resolve()
    if not exe.is_file() or exe.is_relative_to(root):
        raise ValueError(
            "The virtual environment has no link to an installed Python. "
            "Create it again without copies."
        )
    _refuse_links(
        folder.name,
        [
            (path, real)
            for path, real in _outside_links(folder)
            if not (path.startswith("bin/") and real == exe)
        ],
    )
    sites = sorted((folder / "lib").glob("python3.*/site-packages"))
    if not sites:
        raise ValueError("The virtual environment has no site-packages folder.")
    listing = {"pyvenv.cfg": digest(_bytes(folder / "pyvenv.cfg") or b"")}
    for site in sites:
        for path in sorted(site.iterdir()):
            if path.name == "__pycache__":
                continue
            value = 0
            if path.suffix == ".dist-info" and (path / "RECORD").is_file():
                info = (path / "RECORD").stat()
                value = [info.st_size, info.st_mtime_ns]
            elif path.suffix == ".pth" or path.name.startswith("__editable__"):
                value = digest(_bytes(path) or b"")
            listing[f"{site.parent.name}/{path.name}"] = value
    python = f"./{folder.name}/bin/python"
    tool, rest = request[0], request[1:]
    target = None
    if re.fullmatch(r"python(?:3(?:\.\d+)?)?", tool):
        argv = (python, *rest)
    else:
        target = folder / "bin" / tool
        if "/" in tool or tool.startswith(".") or not target.is_file():
            raise ValueError(f"{tool} was not found in {folder.name}/bin. " + SUPPORTED)
        with target.open("rb") as stream:
            head = stream.read(400)
        relative = f"./{folder.name}/bin/{tool}"
        first = head.split(b"\n", 1)[0]
        if head[:4] in MACH_O:
            argv = (relative, *rest)
        # pip writes a small shell header when the path has spaces.
        elif b"python" in first or b"\n'''exec' " in head:
            argv = (python, relative, *rest)
        else:
            raise ValueError(f"{tool} is not a Python program. " + SUPPORTED)
    stub = exe.parent.parent / "Resources/Python.app/Contents/MacOS/Python"
    return Plan(
        "python",
        argv,
        exe,
        t("project virtual environment"),
        {
            "dependencies": listing,
            "tool": digest(_bytes(target) or b"") if target else "",
        },
        folders=(folder,),
        links=((folder.name, folder),),
        runtime=_python_runtime(exe),
        executables=(exe, *((stub,) if stub.is_file() else ())),
        executable_folders=(folder,),
        python_path=_editable(root, folder, sites),
    )


# Cargo ------------------------------------------------------------------------


def _toml(root, name):
    data = _bytes(root / name, 5_000_000)
    if data is None:
        return {}
    try:
        return tomllib.loads(data.decode())
    except (ValueError, RecursionError):
        raise ValueError(f"{name} is not valid TOML.") from None


def _vendored(root):
    """Read only the source replacement written by cargo vendor."""
    config = _toml(root, ".cargo/config.toml") or _toml(root, ".cargo/config")
    sources = config.get("source")
    if not isinstance(sources, dict):
        return None, ""
    lines, folders = [], []
    for name, source in sources.items():
        if not isinstance(source, dict):
            continue
        lines.append(f"[source.{json.dumps(name)}]")
        for key in ("replace-with", "git", "rev", "branch", "tag", "registry"):
            if isinstance(source.get(key), str):
                lines.append(f"{key} = {json.dumps(source[key])}")
        if isinstance(source.get("directory"), str):
            place = _inside(root, root / source["directory"])
            if place in (None, "."):
                raise ValueError("Cargo's vendored folder is outside the project.")
            folder = _own_folder(root, place)
            if not folder.is_dir():
                raise ValueError(f"{place} is missing. Run cargo vendor yourself.")
            folders.append((place, folder))
            lines.append(f'directory = "<copy>/{place}"')
    if not folders:
        return None, ""
    return folders, "\n".join(lines) + "\n"


def _crates(packages):
    """Find each locked crate in Cargo's download cache and check its SHA-256."""
    home = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    caches = sorted((home / "registry/cache").glob("index.crates.io-*"))
    found, missing = [], []
    for package in packages:
        source = package.get("source")
        if source is None:
            continue
        name = f"{package['name']}-{package['version']}"
        if source != REGISTRY:
            raise ValueError(
                f"{name} does not come from crates.io. Run cargo vendor yourself "
                "to use Git or private registry dependencies."
            )
        for cache in caches:
            path = cache / (name + ".crate")
            if path.is_file():
                found.append((cache.name, package["name"], path, package["checksum"]))
                break
        else:
            missing.append(name)
    return tuple(found), missing


def index_path(name):
    """Return where Cargo keeps the index entry of a crate."""
    name = name.lower()
    if len(name) < 3:
        return f"{len(name)}/{name}"
    if len(name) == 3:
        return f"3/{name[0]}/{name}"
    return f"{name[:2]}/{name[2:4]}/{name}"


def _cargo(root, request):
    if len(request) < 2 or request[1] not in ("test", "check"):
        raise ValueError("Only cargo test is supported.")
    rustc = compiled_tests.executable("rust", root)
    cargo = Path(rustc).with_name("cargo") if rustc else None
    clt = compiled_tests.CLT
    if not cargo or not cargo.is_file() or not (clt / "usr/bin/clang").is_file():
        raise ValueError("Cargo and the Apple Command Line Tools are required.")
    cargo = cargo.resolve()
    lock = _toml(root, "Cargo.lock")
    packages = lock.get("package")
    if not packages:
        raise ValueError("Cargo.lock is missing. Create it yourself, then try again.")
    vendored, config = _vendored(root)
    notes, crates, listing = [], (), {}
    if vendored:
        for place, folder in vendored:
            _refuse_links(place, _outside_links(folder))
            for path in sorted(folder.iterdir()):
                data = _bytes(path / ".cargo-checksum.json")
                listing[f"{place}/{path.name}"] = digest(data or b"")
    else:
        try:
            crates, missing = _crates(packages)
        except (KeyError, TypeError, AttributeError):
            raise ValueError("Unsupported Cargo.lock.") from None
        listing = {path.name: checksum for _, _, path, checksum in crates}
        if missing:
            notes.append(
                t(
                    "{missing} locked crates are not downloaded · {value} · usually for other systems. Cargo stops if one is needed",
                    missing=len(missing),
                    value=missing[0],
                )
            )
    toolchain = cargo.parent.parent
    runtime = _homebrew(cargo) or (toolchain / "bin", toolchain / "lib")
    return Plan(
        "cargo",
        (str(cargo), request[1], "--locked", "--offline", *request[2:]),
        cargo,
        "Cargo.lock",
        {"dependencies": listing, "vendoring": config},
        folders=tuple(folder for _, folder in vendored or ()),
        links=tuple(vendored or ()),
        runtime=(*runtime, clt),
        executables=(cargo, Path(rustc)),
        executable_folders=(
            toolchain / "bin",
            toolchain / "lib/rustlib",
            clt / "usr/bin",
        ),
        crates=crates,
        cargo_config=config,
        notes=tuple(notes),
    )


# Entry points -----------------------------------------------------------------


def _split(text):
    try:
        return shlex.split(text)
    except ValueError:
        raise ValueError("Unbalanced quotes in the command.") from None


def parse(text):
    """Split a typed command into arguments. No shell ever reads it."""
    argv = _split(text)
    if argv:
        argv[0] = re.sub(
            r"^(?:\./)?(?:node_modules/\.bin|\.?venv/bin)/(?=[^/]+$)", "", argv[0]
        )
    if not argv or len(argv) > 64 or not text.isprintable():
        raise ValueError(SUPPORTED)
    if has_secret(text):
        raise ValueError("Remove credentials from the command.")
    if argv[:2] == ["cargo", "check"]:
        raise ValueError("cargo check runs no tests. Use /check setup.")
    if argv[0] in INSTALLERS:
        raise ValueError("Package managers cannot run here. " + SUPPORTED)
    return argv


def detect(root, files):
    """Propose commands from the project's own configuration, best match first."""
    extra, _ = extras(root, files)
    found = []
    if script(_manifest(root, files, extra))[0]:
        found.append(None)
    if (folder := _venv(root)) and any(
        n.endswith(".py") and "test" in n.lower() for n in files
    ):
        pytest = (folder / "bin/pytest").is_file()
        found.append(["pytest"] if pytest else ["python", "-m", "unittest"])
    if "Cargo.toml" in files or "Cargo.toml" in extra:
        found.append(["cargo", "test"])
    return found


def resolve(root, files, request):
    """Describe exactly what would run now. The caller compares its identity."""
    extra, omitted = extras(root, files)
    if request is None:
        plan = _node(root, files, None, extra)
    elif request[0] == "cargo":
        plan = _cargo(root, request)
    elif request[0] == "node" or (
        (root / "node_modules").is_dir()
        and not re.fullmatch(r"python[\d.]*", request[0])
        and not ((v := _venv(root)) and (v / "bin" / request[0]).is_file())
    ):
        plan = _node(root, files, request, extra)
    else:
        plan = _python(root, request)
    notes = plan.notes
    if omitted:
        notes += (
            t("Not copied, excluded or possibly sensitive · ") + ", ".join(omitted),
        )
    if missing := [p for p in plan.runtime if not p.exists()]:
        plan = replace(plan, runtime=tuple(p for p in plan.runtime if p not in missing))
    return replace(
        plan,
        extras=extra,
        notes=notes,
        source=plan.source if request is None else t("typed or detected command"),
        identity={
            "command": [list(plan.argv), sorted(plan.env.items())],
            "executable": _program(plan.executable),
            t("readable folders"): [str(p) for p in (*plan.folders, *plan.runtime)],
            "lockfiles": _locks(root),
            **plan.identity,
        },
    )
