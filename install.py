"""Build or install the interactive macOS zipapp. No network or pip required."""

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


def build(path):
    with path.open("wb") as out:
        # Pin the interpreter used to install, even with another python3 first on PATH.
        interpreter = os.path.abspath(sys.executable)
        if any(c in interpreter for c in ("\n", "\r", "\x00")):
            raise ValueError("Invalid Python path.")

        out.write(
            (
                "#!/bin/sh\nexec "
                + shlex.quote(interpreter)
                + ' -I "$0" "$@"\nexit 1\n'
            ).encode()
        )
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.comment = MARKER
            for name in MODULES:
                archive.write(SOURCE / (name + ".py"), name + ".py")
            archive.writestr(
                "__main__.py", "from continuum import main\nraise SystemExit(main())\n"
            )
    path.chmod(0o755)


def install(path, remove=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        if path.resolve() != SOURCE / "continuum.py":
            raise ValueError("Unrelated installation link already exists.")
    elif path.exists():
        if not zipfile.is_zipfile(path):
            raise ValueError("Another executable already has this name.")
        with zipfile.ZipFile(path) as archive:
            if archive.comment != MARKER:
                raise ValueError("Unrecognized installation.")
    if remove:
        path.unlink(missing_ok=True)
        print("Command removed. Sessions and backups preserved.")
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "continuum"
        build(temp)
        os.replace(temp, path)
    print("Ready ·", path)


if __name__ == "__main__":
    if sys.platform != "darwin" or sys.version_info < (3, 12):
        raise SystemExit("Requires macOS and Python 3.12 or later.")
    if sys.argv[1:] not in ([], ["--remove"]):
        raise SystemExit("Use python3 install.py or python3 install.py --remove")
    target = Path.home() / ".local/bin/continuum"
    try:
        install(target, "--remove" in sys.argv)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"Could not update Continuum · {exc}") from exc
    if "--remove" not in sys.argv:
        if str(target.parent) not in os.get_exec_path():
            print(
                'To use the command in this terminal, run \nexport PATH="$HOME/.local/bin:$PATH"'
            )
        print("Open continuum, choose a folder and run /setup or /doctor.")
