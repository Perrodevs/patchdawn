"""Check the suite, package and clean install in an isolated home directory."""

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from install import MODULES, SOURCE
from package_macos import CONTENTS, NAME, package


def verify(root, skip_mcp=False):
    user = root / "Cuenta de prueba"
    user.mkdir()
    env = {
        "HOME": str(user),
        "PATH": os.environ["PATH"],
        "LANG": "en_US.UTF-8",
        "NO_COLOR": "1",
    }
    tests = ["discover"]
    if skip_mcp:
        print("Pruebas MCP omitidas.", flush=True)
        tests = sorted(
            p.stem
            for p in SOURCE.glob("test_*.py")
            if not p.stem.startswith("test_mcp")
        )
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", *tests, "-q"],
        cwd=SOURCE,
        env=env,
        check=True,
    )
    archive_path = package(root / "a")
    if archive_path.read_bytes() != package(root / "b").read_bytes():
        raise ValueError("Los paquetes difieren entre compilaciones.")
    with zipfile.ZipFile(archive_path) as z:
        if z.testzip() or set(z.namelist()) != {f"{NAME}/{item}" for item in CONTENTS}:
            raise ValueError("Paquete inesperado.")
        z.extractall(root)
    installer = [sys.executable, "-I", "install.py"]
    folder = root / NAME
    binary = user / ".local/bin/continuum"
    sessions = user / ".local/share/continuum-code"
    sessions.mkdir(parents=True, mode=0o700)
    marker = sessions / "preservar.txt"
    marker.write_text("sesión")
    for _ in range(2):
        subprocess.run(installer, cwd=folder, env=env, check=True)
        with zipfile.ZipFile(binary) as executable:
            for module in MODULES:
                if (
                    executable.read(module + ".py")
                    != (SOURCE / (module + ".py")).read_bytes()
                ):
                    raise ValueError("Módulo distinto al original.")
        result = subprocess.run(
            [str(binary)],
            cwd=root,
            env=env,
            input=b"",
            capture_output=True,
            check=False,
        )
        if result.returncode != 2 or b"Solo interactivo" not in result.stderr:
            raise ValueError("El comando instalado no arrancó correctamente.")
    subprocess.run([*installer, "--remove"], cwd=folder, env=env, check=True)
    if binary.exists() or marker.read_text() != "sesión":
        raise ValueError("Falló la desinstalación o se perdieron datos.")
    print("OK · pruebas, empaquetado reproducible, instalación, actualización y retiro")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-mcp", action="store_true", help="Omitir todas las pruebas de MCP"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp).resolve(), skip_mcp=args.skip_mcp)
