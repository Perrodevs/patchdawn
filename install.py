"""Build or install the interactive macOS zipapp. No network or pip required."""

import io
import os
import shlex
import sys
import tempfile
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
MODULES = (
    "continuum",
    "storage",
    "session_schema",
    "tasks",
    "usage",
    "activity",
    "task_resources",
    "telemetry",
    "runner",
    "compiled_tests",
    "workspace",
    "project_index",
    "source_symbols",
    "providers",
    "terminal_ui",
    "singularity",
    "ton618",
    "sky_ui",
    "settings",
    "preferences",
    "console_view",
    "transcript",
    "web_assets",
    "web_check",
    "context_window",
    "project_memory",
    "onboarding",
    "exclusions",
    "procedures",
    "plugins",
    "subagents",
    "review",
    "parallel_edits",
    "team",
    "mcp_client",
    "mcp_schema",
    "mcp_commands",
    "mcp_demo",
)
MARKER = b"Continuum Code local CLI"


def payload():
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
            if name == "__main__":
                data = b"from continuum import main\nraise SystemExit(main())\n"
            else:
                source = SOURCE / file
                if not source.is_file() or source.resolve() != source:
                    raise ValueError(f"Missing or linked source module: {file}")
                data = source.read_bytes()
                try:
                    compile(data, file, "exec", dont_inherit=True)
                except (SyntaxError, ValueError, OverflowError) as exc:
                    raise ValueError(f"Invalid source module: {file}") from exc
            info = zipfile.ZipInfo(file, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return out.getvalue()


def build(path):
    data = payload()
    with path.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    if path.read_bytes() != data:
        raise ValueError("Launcher verification failed.")
    path.chmod(0o755)


def check(path):
    """Check without executing anything from the installed command."""
    if (
        path.is_symlink()
        or not path.is_file()
        or not os.access(path, os.X_OK)
        or path.read_bytes() != payload()
    ):
        raise ValueError("Installed command differs from this package or interpreter.")
    print("Verified ·", path)


def identity(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def install(path, remove=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    original = identity(path)
    if path.is_symlink():
        if path.resolve() != SOURCE / "continuum.py":
            raise ValueError("Unrelated installation link already exists.")
    elif original is not None:
        if not path.is_file() or not zipfile.is_zipfile(path):
            raise ValueError("Another executable already has this name.")
        with zipfile.ZipFile(path) as archive:
            if archive.comment != MARKER or not {
                "continuum.py",
                "__main__.py",
            }.issubset(archive.namelist()):
                raise ValueError("Unrecognized installation.")
    if remove:
        if identity(path) != original:
            raise ValueError("Command changed during removal.")
        path.unlink(missing_ok=True)
        print("Command removed. Sessions and backups preserved.")
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "continuum"
        build(temp)
        if identity(path) != original:
            raise ValueError("Command changed during installation.")
        os.replace(temp, path)
    print("Ready ·", path)


if __name__ == "__main__":
    if sys.platform != "darwin" or sys.version_info < (3, 12):
        raise SystemExit("Requires macOS and Python 3.12 or later.")
    if sys.argv[1:] not in ([], ["--remove"], ["--check"]):
        raise SystemExit("Use python3 -I install.py [--check | --remove]")
    target = Path.home() / ".local/bin/continuum"
    try:
        if "--check" in sys.argv:
            check(target)
        else:
            install(target, "--remove" in sys.argv)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"Could not update Continuum · {exc}") from exc
    if not sys.argv[1:]:
        if str(target.parent) not in os.get_exec_path():
            print(
                'To use the command in this terminal, run \nexport PATH="$HOME/.local/bin:$PATH"'
            )
        print("Open continuum, choose a folder and run /setup or /doctor.")
