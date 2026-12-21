"""Build or install the interactive macOS zipapp. No network or pip required."""

import os
import sys
import tempfile
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
MODULES = (
    "continuum",
    "storage",
    "runner",
    "workspace",
    "providers",
    "terminal_ui",
    "web_assets",
    "context_window",
)
MARKER = b"Continuum Code local CLI"


def build(path):
    with path.open("wb") as out:
        out.write(b"#!/usr/bin/env -S python3 -I\n")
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
    install(Path.home() / ".local/bin/continuum", "--remove" in sys.argv)
