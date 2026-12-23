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
    user = root / "Test account"
    user.mkdir()
    env = {
        "HOME": str(user),
        "PATH": os.environ["PATH"],
        "LANG": "en_US.UTF-8",
        "NO_COLOR": "1",
    }
    tests = ["discover", "-s", "tests", "-t", "."]
    if skip_mcp:
        print("MCP tests skipped.", flush=True)
        tests = sorted(
            ".".join(p.relative_to(SOURCE).with_suffix("").parts)
            for p in (SOURCE / "tests").rglob("test_*.py")
            if not p.stem.startswith("test_mcp")
        )
        if not tests:
            raise ValueError("No test modules found.")
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", *tests, "-q"],
        cwd=SOURCE,
        env=env,
        check=True,
    )
    archive_path = package(root / "a")
    if archive_path.read_bytes() != package(root / "b").read_bytes():
        raise ValueError("Packages differ between builds.")
    with zipfile.ZipFile(archive_path) as z:
        if z.testzip() or set(z.namelist()) != {f"{NAME}/{item}" for item in CONTENTS}:
            raise ValueError("Unexpected package contents.")
        z.extractall(root)
    installer = [sys.executable, "-I", "install.py"]
    folder = root / NAME
    binary = user / ".local/bin/patchdawn"
    sessions = user / ".local/share/continuum-code"
    sessions.mkdir(parents=True, mode=0o700)
    marker = sessions / "preservar.txt"
    marker.write_text("session")
    first = None
    for _ in range(2):
        subprocess.run(installer, cwd=folder, env=env, check=True)
        subprocess.run([*installer, "--check"], cwd=folder, env=env, check=True)
        if first is not None and first != binary.read_bytes():
            raise ValueError("Installed launchers differ.")
        first = binary.read_bytes()
        with zipfile.ZipFile(binary) as executable:
            for module in MODULES:
                if (
                    executable.read(module + ".py")
                    != (SOURCE / (module + ".py")).read_bytes()
                ):
                    raise ValueError("Module differs from source.")
        result = subprocess.run(
            [str(binary)],
            cwd=root,
            env=env,
            input=b"",
            capture_output=True,
            check=False,
        )
        if (
            result.returncode != 2
            or b"Interactive only" not in result.stderr
            or b"type patchdawn." not in result.stderr
            or binary.with_name("continuum").exists()
        ):
            raise ValueError("Installed command failed to start.")
    for _ in range(2):
        subprocess.run([*installer, "--remove"], cwd=folder, env=env, check=True)
    if binary.exists() or marker.read_text() != "session":
        raise ValueError("Uninstall failed or data was lost.")
    print("OK · tests, reproducible package, install, update and removal")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-mcp", action="store_true", help="Skip all MCP tests")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp).resolve(), skip_mcp=args.skip_mcp)
