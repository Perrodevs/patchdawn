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
    "usage",
    "runner",
    "workspace",
    "providers",
    "terminal_ui",
    "console_view",
    "web_assets",
    "web_check",
    "context_window",
    "onboarding",
    "exclusions",
    "procedures",
    "plugins",
    "subagents",
    "review",
    "parallel_edits",
    "team",
    "mcp_client",
    "mcp_commands",
    "mcp_demo",
)
MARKER = b"Continuum Code local CLI"


def build(path):
    with path.open("wb") as out:
        # Pin the interpreter used to install, even with another python3 first on PATH.
        interpreter = os.path.abspath(sys.executable)
        if any(c in interpreter for c in ("\n", "\r", "\x00")):
            raise ValueError("Ruta de Python no válida.")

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
            raise ValueError("Existe un enlace ajeno a esta instalación.")
    elif path.exists():
        if not zipfile.is_zipfile(path):
            raise ValueError("Ya existe otro ejecutable con ese nombre.")
        with zipfile.ZipFile(path) as archive:
            if archive.comment != MARKER:
                raise ValueError("No se reconoce la instalación.")
    if remove:
        path.unlink(missing_ok=True)
        print("Comando desinstalado. Se conservan sesiones y respaldos.")
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "continuum"
        build(temp)
        os.replace(temp, path)
    print("Listo ·", path)


if __name__ == "__main__":
    if sys.platform != "darwin" or sys.version_info < (3, 12):
        raise SystemExit("Se requiere macOS y Python 3.12 o posterior.")
    if sys.argv[1:] not in ([], ["--remove"]):
        raise SystemExit("Usa python3 install.py o python3 install.py --remove")
    target = Path.home() / ".local/bin/continuum"
    try:
        install(target, "--remove" in sys.argv)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"No se pudo actualizar Continuum · {exc}") from exc
    if "--remove" not in sys.argv:
        if str(target.parent) not in os.get_exec_path():
            print(
                'Para usar el comando en esta terminal, ejecuta \nexport PATH="$HOME/.local/bin:$PATH"'
            )
        print("Abre continuum, elige una carpeta y usa /setup o /doctor.")
