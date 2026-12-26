"""Build or install the interactive zipapp on macOS or Linux. No network or pip required."""

import fcntl
import hashlib
import importlib.util
import io
import os
import platform
import re
import secrets
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
# Paths relative to the source tree and zipapp, without the .py suffix.
# Never discover runtime files by walking a user-controlled directory.
NATIVE_MODULE = "continuum_code/workspace/native_index"
RUST_SOURCE = "native/rust/native_index.rs"
MODULES = (
    "continuum",
    "continuum_code/__init__",
    "continuum_code/__main__",
    "continuum_code/agents/__init__",
    "continuum_code/agents/fleet",
    "continuum_code/agents/fleet_machines",
    "continuum_code/agents/fleet_queue",
    "continuum_code/agents/fleet_workers",
    "continuum_code/agents/away",
    "continuum_code/agents/goal_auto",
    "continuum_code/agents/goal_templates",
    "continuum_code/agents/goals",
    "continuum_code/agents/parallel_edits",
    "continuum_code/agents/review",
    "continuum_code/agents/subagents",
    "continuum_code/agents/team",
    "continuum_code/core/__init__",
    "continuum_code/core/activity",
    "continuum_code/core/app",
    "continuum_code/core/studio",
    "continuum_code/core/monitor",
    "continuum_code/core/checkup",
    "continuum_code/core/selftest",
    "continuum_code/core/assistant",
    "continuum_code/core/onboarding",
    "continuum_code/core/claims",
    "continuum_code/core/outcome",
    "continuum_code/core/proof",
    "continuum_code/core/witness",
    "continuum_code/core/returning",
    "continuum_code/core/previous",
    "continuum_code/core/profiles",
    "continuum_code/core/task_resources",
    "continuum_code/core/tasks",
    "continuum_code/core/telemetry",
    "continuum_code/core/updates",
    "continuum_code/core/usage",
    "continuum_code/execution/__init__",
    "continuum_code/execution/compiled_tests",
    "continuum_code/execution/container",
    "continuum_code/execution/dependencies",
    "continuum_code/execution/diagnostics",
    "continuum_code/execution/owned",
    "continuum_code/execution/project_tests",
    "continuum_code/execution/runner",
    "continuum_code/execution/run_file",
    "continuum_code/execution/web_assets",
    "continuum_code/execution/web_check",
    "continuum_code/integrations/__init__",
    "continuum_code/integrations/mcp/__init__",
    "continuum_code/integrations/mcp/mcp_client",
    "continuum_code/integrations/mcp/mcp_commands",
    "continuum_code/integrations/mcp/mcp_demo",
    "continuum_code/integrations/mcp/mcp_schema",
    "continuum_code/integrations/mcp/mcp_servers",
    "continuum_code/integrations/nodes/__init__",
    "continuum_code/integrations/nodes/infrastructure",
    "continuum_code/integrations/nodes/node_agent",
    "continuum_code/integrations/nodes/node_registry",
    "continuum_code/integrations/nodes/node_stream",
    "continuum_code/integrations/nodes/node_transport",
    "continuum_code/integrations/nodes/nodes",
    "continuum_code/integrations/plugins",
    "continuum_code/integrations/editor",
    "continuum_code/integrations/open_skills",
    "continuum_code/integrations/procedures",
    "continuum_code/knowledge/__init__",
    "continuum_code/knowledge/answers",
    "continuum_code/knowledge/documents",
    "continuum_code/knowledge/evidence",
    "continuum_code/knowledge/library",
    "continuum_code/knowledge/research",
    "continuum_code/knowledge/sources",
    "continuum_code/knowledge/study",
    "continuum_code/knowledge/web",
    "continuum_code/knowledge/web_cache",
    "continuum_code/memory/__init__",
    "continuum_code/memory/chat_library",
    "continuum_code/memory/context_panel",
    "continuum_code/memory/context_window",
    "continuum_code/memory/continuity",
    "continuum_code/memory/observations",
    "continuum_code/memory/origins",
    "continuum_code/memory/personal_memory",
    "continuum_code/memory/project_memory",
    "continuum_code/memory/rewind",
    "continuum_code/memory/semantic_memory",
    "continuum_code/memory/session_schema",
    "continuum_code/memory/storage",
    "continuum_code/memory/timeline",
    "continuum_code/memory/traces",
    "continuum_code/models/__init__",
    "continuum_code/models/eval_tasks",
    "continuum_code/models/evaluation",
    "continuum_code/models/eval_cases",
    "continuum_code/models/performance",
    "continuum_code/models/model_fit",
    "continuum_code/models/adaptive",
    "continuum_code/models/model_rank",
    "continuum_code/models/model_router",
    "continuum_code/models/providers",
    "continuum_code/security/__init__",
    "continuum_code/security/exclusions",
    "continuum_code/security/network",
    "continuum_code/core/desktop",
    "continuum_code/core/intents",
    "continuum_code/security/linux_sandbox",
    "continuum_code/security/sandbox",
    "continuum_code/terminal/__init__",
    "continuum_code/terminal/accessibility",
    "continuum_code/terminal/banner",
    "continuum_code/terminal/console_view",
    "continuum_code/terminal/discovery",
    "continuum_code/terminal/easy",
    "continuum_code/terminal/help_topics",
    "continuum_code/terminal/phrases",
    "continuum_code/terminal/picker",
    "continuum_code/terminal/preferences",
    "continuum_code/locales/__init__",
    "continuum_code/locales/es",
    "continuum_code/locales/es_errors",
    "continuum_code/terminal/language",
    "continuum_code/terminal/experience",
    "continuum_code/terminal/settings",
    "continuum_code/terminal/sky_ui",
    "continuum_code/terminal/terminal_ui",
    "continuum_code/terminal/transcript",
    "continuum_code/workspace/__init__",
    "continuum_code/workspace/edits",
    "continuum_code/workspace/file_ops",
    "continuum_code/workspace/git_work",
    "continuum_code/workspace/hooks",
    "continuum_code/workspace/learn",
    "continuum_code/workspace/multi_workspace",
    NATIVE_MODULE,
    "continuum_code/workspace/partial",
    "continuum_code/workspace/placing",
    "continuum_code/workspace/project_index",
    "continuum_code/workspace/project_map",
    "continuum_code/workspace/project_rules",
    "continuum_code/workspace/restore",
    "continuum_code/workspace/review_export",
    "continuum_code/workspace/source_symbols",
    "continuum_code/workspace/time_machine",
    "continuum_code/workspace/workspace",
    "continuum_code/workspace/workspace_plan",
    "continuum_code/worlds/__init__",
    "continuum_code/worlds/engine/__init__",
    "continuum_code/worlds/engine/cell_color",
    "continuum_code/worlds/engine/singularity",
    "continuum_code/worlds/gallery/__init__",
    "continuum_code/worlds/gallery/canvas",
    "continuum_code/worlds/gallery/catalog",
    "continuum_code/worlds/gallery/horizons",
    "continuum_code/worlds/gallery/nature",
    "continuum_code/worlds/gallery/originals",
    "continuum_code/worlds/gallery/places",
    "continuum_code/worlds/gallery/space",
    "continuum_code/worlds/milky_way/__init__",
    "continuum_code/worlds/milky_way/galactic_field",
    "continuum_code/worlds/milky_way/milky_way",
    "continuum_code/worlds/ton618",
    "continuum_code/worlds/winter/__init__",
    "continuum_code/worlds/winter/winter",
    "continuum_code/worlds/winter/winter_light",
    "continuum_code/worlds/wr124/__init__",
    "continuum_code/worlds/wr124/stellar_field",
    "continuum_code/worlds/wr124/wr124",
)
MARKER = b"PatchDawn local CLI"
PREVIOUS_MARKER = b"Continuum Code local CLI"
PINNED = b"session-snapshot-v1"


def _previous():
    # Isolated mode leaves this folder out of the import path.
    path = SOURCE / "continuum_code/core/previous.py"
    spec = importlib.util.spec_from_file_location("patchdawn_previous", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous_command = _previous()


def payload(digest=""):
    """One interpreter path and one source tree produce one byte sequence."""
    interpreter = os.path.abspath(sys.executable)
    if any(c in interpreter for c in ("\n", "\r", "\x00")):
        raise ValueError("Invalid Python path.")
    out = io.BytesIO()
    out.write(
        (
            "#!/bin/sh\nexec " + shlex.quote(interpreter) + ' -I "$0" "$@"\nexit 1\n'
        ).encode()
    )
    with zipfile.ZipFile(out, "w") as archive:
        archive.comment = MARKER
        for name in (*MODULES, "__main__"):
            file = name + ".py"
            source = SOURCE / (
                "continuum_code/__main__.py" if name == "__main__" else file
            )
            if not source.is_file() or source.resolve() != source:
                raise ValueError(f"Missing or linked source module: {file}")
            data = source.read_bytes()
            if name == NATIVE_MODULE and digest:
                marker = b'NATIVE_SHA256 = ""'
                if data.count(marker) != 1:
                    raise ValueError("Missing native index marker.")
                data = data.replace(marker, f'NATIVE_SHA256 = "{digest}"'.encode())
            try:
                compile(data, file, "exec", dont_inherit=True)
            except (SyntaxError, ValueError, OverflowError) as exc:
                raise ValueError(f"Invalid source module: {file}") from exc
            info = zipfile.ZipInfo(file, date_time=(2026, 1, 1, 0, 0, 0))
            if name == "__main__":
                info.comment = PINNED
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return out.getvalue()


def build(path, digest=""):
    data = payload(digest)
    with path.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    if path.read_bytes() != data:
        raise ValueError("Launcher verification failed.")
    path.chmod(0o755)


def _native(path):
    if path.is_symlink() or not path.is_file() or not zipfile.is_zipfile(path):
        return ""
    with zipfile.ZipFile(path) as z:
        # A pre-3.13.3 launcher stores the pinned digest at the archive root.
        for filename in (NATIVE_MODULE + ".py", "native_index.py"):
            if filename not in z.namelist():
                continue
            with z.open(filename) as f:
                match = re.search(
                    rb'^NATIVE_SHA256 = "([a-f0-9]{64})"$',
                    f.read(100_000),
                    re.MULTILINE,
                )
                if match:
                    return match[1].decode()
    return ""


SUFFIX = ".dylib" if sys.platform == "darwin" else ".so"


def library(path, digest):
    return path.with_name(f"continuum-index-{digest}{SUFFIX}")


def intact(lib, digest):
    return (
        not lib.is_symlink()
        and lib.is_file()
        and lib.parent.stat().st_uid == os.getuid()
        and not lib.parent.stat().st_mode & 0o022
        and lib.stat().st_uid == os.getuid()
        and not lib.stat().st_mode & 0o022
        and lib.stat().st_nlink == 1
        and lib.stat().st_size <= 8_000_000
        and hashlib.sha256(lib.read_bytes()).hexdigest() == digest
    )


def compile_index(temp, compiler="rustc"):
    source = SOURCE / RUST_SOURCE
    if source.resolve() != source or not source.is_file():
        raise ValueError("Missing or linked Rust source.")
    output = temp.with_suffix(SUFFIX)
    # Python loads it, so it needs the same processor. A Mac can run both kinds.
    kind = platform.machine().replace("arm64", "aarch64")
    target = [f"--target={kind}-apple-darwin"] if sys.platform == "darwin" else []
    subprocess.run(
        [
            compiler,
            *target,
            "--edition=2021",
            "--crate-type=cdylib",
            "-C",
            "opt-level=3",
            "-C",
            "panic=abort",
            str(source),
            "-o",
            # macOS embeds the output name in the library's install ID.
            # Keep the random staging directory out of the pinned bytes.
            output.name,
        ],
        cwd=temp.parent,
        check=True,
        timeout=90,
    )
    output.chmod(0o755)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    return output, digest


def check(path):
    """Check without executing anything from the installed command."""
    digest = _native(path)
    if digest and not intact(library(path, digest), digest):
        raise ValueError("Missing or modified Rust index library.")
    if (
        path.is_symlink()
        or not path.is_file()
        or not os.access(path, os.X_OK)
        or path.read_bytes() != payload(digest)
    ):
        raise ValueError("Installed command differs from this package or interpreter.")
    print("Verified ·", path)


def identity(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def _guard_legacy_session():
    """Older launchers reopen the installed path for every lazy import."""
    root = Path(
        os.environ.get("CONTINUUM_HOME", Path.home() / ".local/share/continuum-code")
    ).expanduser()
    try:
        fd = os.open(root / "schema.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        yield
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(
                "Close all older PatchDawn and Continuum sessions before updating or removing the command."
            ) from exc
        yield
    finally:
        os.close(fd)


def _launcher(path):
    """Identify our zipapp without executing it. Return whether it needs a lock."""
    if path.is_symlink() or not path.is_file() or not zipfile.is_zipfile(path):
        return None
    with zipfile.ZipFile(path) as archive:
        if archive.comment not in (MARKER, PREVIOUS_MARKER) or not {
            "continuum.py",
            "__main__.py",
        }.issubset(archive.namelist()):
            return None
        return archive.getinfo("__main__.py").comment != PINNED


def _short_command(short, shortcut):
    """Offer the shorter spelling without shadowing a program elsewhere on PATH."""
    try:
        if short.is_symlink() and os.readlink(short) == shortcut:
            return
        if shutil.which(short.name):
            raise FileExistsError
        # symlink creation also refuses a dangling link or a concurrent occupant.
        short.symlink_to(shortcut)
    except FileExistsError:
        print("Skipped pd · name in use. Run patchdawn instead.", file=sys.stderr)
    except OSError as exc:
        print(f"Could not create pd · {exc}. Run patchdawn instead.", file=sys.stderr)
    else:
        print("Shortcut · pd")


def command_directory(path, *, created=None):
    """Create private-write directories even on Linux with umask 0002.

    Return the folder that others can change, or None. The previous command is not
    kept there. The person hears it, and permissions of existing folders stay.
    """
    folder = path.parent
    folders = [folder]
    if folder == Path.home() / ".local/bin":
        folders.insert(0, folder.parent)
    shared = None
    for directory in folders:
        try:
            directory.mkdir(mode=0o755, parents=True)
        except FileExistsError:
            pass
        else:
            if created is not None:
                created.append((directory, directory.lstat()))
        # A link to a private folder, as with dotfiles, is as good as the folder.
        info = directory.stat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o022
        ):
            shared = directory
    return shared


def rollback_note(folder):
    return f"'patchdawn rollback' will not work · others can change {folder}"


def installed_native(path):
    """Tell whether the command that is there now uses the Rust helper."""
    return bool(os.path.lexists(path) and _native(path))


def install(path, remove=False, *, native=False):
    if remove and not os.path.lexists(path.parent):
        print("Command already absent. Sessions and backups preserved.")
        return
    shared = None if remove else command_directory(path)
    original = identity(path)
    legacy = False
    previous = path.with_name("continuum")
    short = path.with_name("pd")
    prior = identity(previous) if path.name == "patchdawn" else None
    # Preserve the exact relative spelling so removal can distinguish a user's
    # ordinary "continuum -> patchdawn" link from the installer shortcut.
    shortcut = "./" + path.name
    migrate = False
    if path.is_symlink():
        if path.resolve() != SOURCE / "continuum.py":
            raise ValueError("Unrelated installation link already exists.")
    elif original is not None:
        legacy = _launcher(path)
        if legacy is None:
            raise ValueError("Another executable already has this name.")
    elif prior and not remove:
        # Only an identifiable old installation gets a compatibility link.
        locked = _launcher(previous)
        if locked is not None:
            migrate = True
            legacy = locked
    if legacy:
        print(
            "Older launcher detected. Close all PatchDawn and Continuum sessions, including those using other data directories.",
            file=sys.stderr,
        )
    guard = _guard_legacy_session if legacy else nullcontext
    old = _native(previous if migrate else path)

    def retire():
        if (
            old
            and intact(library(path, old), old)
            and not previous_command.used(path, library(path, old))
        ):
            library(path, old).unlink(missing_ok=True)

    if remove:
        with guard():
            if identity(path) != original:
                raise ValueError("Command changed during removal.")
            shortcuts = {}
            if original and path.name == "patchdawn":
                for link in (previous, short):
                    before = identity(link)
                    if before and link.is_symlink() and os.readlink(link) == shortcut:
                        shortcuts[link] = before
            previous_command.forget(path)
            path.unlink(missing_ok=True)
            for link, before in shortcuts.items():
                if identity(link) == before:
                    link.unlink()
        retire()
        print("Command removed. Sessions and backups preserved.")
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "continuum"
        digest = ""
        if native:
            output, digest = compile_index(temp)
            lib = library(path, digest)
            build(temp, digest)
        else:
            build(temp)
        created = None
        try:
            if native and not intact(lib, digest):
                staged = output.stat()
                os.link(output, lib)
                created = staged
                output.unlink()
                if not intact(lib, digest):
                    raise ValueError("Unsafe Rust index library or directory.")
            with guard():
                if identity(path) != original:
                    raise ValueError("Command changed during installation.")
                if migrate:
                    alias = Path(directory) / "legacy"
                    alias.symlink_to(shortcut)
                    # Publish without clobbering a new occupant. If switching the
                    # old command fails, leave the original launcher usable.
                    os.link(temp, path)
                    try:
                        if identity(previous) != prior:
                            raise ValueError("Previous command changed during upgrade.")
                        os.replace(alias, previous)
                    except BaseException:
                        if os.path.samestat(temp.stat(), path.lstat()):
                            path.unlink()
                        raise
                else:
                    previous_command.keep(path, temp)
                    os.replace(temp, path)
        except BaseException:
            # Never remove a reused library or a concurrent replacement.
            if created is not None:
                try:
                    if os.path.samestat(created, lib.lstat()):
                        lib.unlink()
                except FileNotFoundError:
                    pass
            raise
        if digest != old:
            retire()
    print("Ready ·", path)
    if shared:
        print(rollback_note(shared))
    if path.name == "patchdawn":
        _short_command(short, shortcut)


# Deliberately leave user exports, plugins, custom stores and unknown files alone.
_DATA = re.compile(
    r"sessions\.sqlite3(?:-shm|-wal|-journal)?|sessions-v\d+-[a-z0-9_]{8}\.sqlite3"
    r"|settings(?:-[0-9a-f]{64})?\.json|model\.json|profiles\.json|project\.txt"
    r"|offline|language|experience|doctor-start|writes\.lock|schema\.lock|task-\d+\.lock"
)


def _data_identity(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _data_files(folder):
    found = {}
    for name in os.listdir(folder):
        if not _DATA.fullmatch(name):
            continue
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
        ):
            raise ValueError(
                "Unexpected data file. Keep this folder for manual review."
            )
        found[name] = _data_identity(info)
    return found


def _retire_entry(folder, private, name, expected):
    # Pin the inode so that rapid reuse cannot impersonate the entry.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    try:
        if expected != _data_identity(os.fstat(fd)):
            raise ValueError("Data changed. Stopped erasing. Inspect this folder.")
        os.rename(name, name, src_dir_fd=folder, dst_dir_fd=private)
        try:
            os.stat(name, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("Data changed during removal.")
        moved = os.stat(name, dir_fd=private, follow_symlinks=False)
        # A rename may change ctime even when the bytes have not changed.
        if expected[:-1] != _data_identity(moved)[:-1]:
            raise ValueError("Data changed during removal.")
        os.unlink(name, dir_fd=private)
    finally:
        os.close(fd)


def _retire_data(folder, root, files):
    """Capture the actual entry first. Never unlink a public filename after a check."""
    stage = ".removal-" + secrets.token_hex(16)
    os.mkdir(stage, 0o700, dir_fd=folder)
    try:
        private = os.open(
            stage, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW, dir_fd=folder
        )
        try:
            # Chats go last, the main file first of them. A change in any other
            # file, or in the chats, stops before they are touched.
            def order(name):
                return (name == "schema.lock", name.startswith("sessions."), name)

            for name in sorted(files, key=order):
                _retire_entry(folder, private, name, files[name])
        finally:
            os.close(private)
    finally:
        # Never recursively clean an unexpected or replaced object.
        try:
            os.rmdir(stage, dir_fd=folder)
        except OSError as exc:
            raise ValueError(
                f"Data changed or cleanup stopped. Keep {root / stage} for review."
            ) from exc


def _session_database(path):
    # Ignore unrelated or damaged stores. Read-only, no recovery or migration.
    try:
        url = path.as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(url, uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            if not db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='chats'"
            ).fetchone():
                return False
            db.execute("SELECT id,project,updated,history,pending FROM chats LIMIT 0")
            return True
    except sqlite3.Error:
        return False


def offer_delete_data(ask=input):
    """Optional second step of --remove. Never recursively delete a directory."""
    root = Path.home() / ".local/share/continuum-code"
    if "CONTINUUM_HOME" in os.environ:
        print("Custom data folder preserved.")
        return
    if not os.path.lexists(root):
        return
    if root.resolve(strict=True) != root:
        raise ValueError("Linked data folder preserved.")
    folder = os.open(root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(folder)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Data folder is not private. Files preserved.")
        files = _data_files(folder)
        if "sessions.sqlite3" not in files or "schema.lock" not in files:
            print("No recognizable session store. Preserved.")
            return
        fd = os.open(
            "schema.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder
        )
        with os.fdopen(fd, "rb"):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("Close PatchDawn first. Data kept.") from exc
            if not _session_database(root / "sessions.sqlite3"):
                print("Unrecognized session database. Files preserved.")
                return
            print("Chats, settings and backups in", root)
            print("Projects and exported files will stay. This cannot be undone.")
            try:
                answer = ask(
                    "Also erase PatchDawn data? Type DELETE or press Enter to keep it › "
                )
            except (EOFError, KeyboardInterrupt):
                answer = ""
            if answer.strip() != "DELETE":
                return
            if files != _data_files(folder) or not os.path.samestat(info, root.lstat()):
                raise ValueError("Data changed during confirmation. Files preserved.")
            _retire_data(folder, root, files)
            print("Session files removed. Other files and folders were kept.")
    finally:
        os.close(folder)


if __name__ == "__main__":
    if sys.platform not in ("darwin", "linux") or sys.version_info < (3, 12):
        raise SystemExit("Requires macOS or Linux and Python 3.12 or later.")
    if sys.argv[1:] not in (
        [],
        ["--remove"],
        ["--check"],
        ["--native"],
        ["--rollback"],
    ):
        raise SystemExit(
            "Use python3 -I install.py [--native | --check | --rollback | --remove]"
        )
    if "--rollback" in sys.argv:
        raise SystemExit(previous_command.command())
    target = Path.home() / ".local/bin/patchdawn"
    try:
        if "--check" in sys.argv:
            check(target)
        else:
            remove = "--remove" in sys.argv
            existed = os.path.lexists(target)
            install(target, remove, native="--native" in sys.argv)
            if remove and existed and sys.stdin.isatty() and sys.stdout.isatty():
                offer_delete_data()
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Could not update PatchDawn · {exc}") from exc
    if sys.argv[1:] in ([], ["--native"]):
        if str(target.parent) not in os.get_exec_path():
            print(
                'To use the command in this terminal, run \nexport PATH="$HOME/.local/bin:$PATH"'
            )
        print("Open patchdawn, choose a folder and run /setup or /doctor.")
        if sys.stdin.isatty() and sys.stdout.isatty():
            sys.path.insert(0, str(SOURCE))
            from continuum_code.core.onboarding import offer_setup

            offer_setup()
