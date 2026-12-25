"""Download the version named in this checkout. Never run code from an unchecked ZIP."""

import http.client
import os
import subprocess
import sys
import tempfile
import zipfile
import zlib
from contextlib import suppress
from pathlib import Path

if __name__ == "__main__":
    # -I leaves the source checkout off sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from continuum_code.core import onboarding, updates
from continuum_code.terminal.terminal_ui import VERSION
from install import command_directory, installed_native, rollback_note


def bootstrap():
    target = Path.home() / ".local/bin/patchdawn"
    with tempfile.TemporaryDirectory(prefix="patchdawn-") as staging:
        source = Path(staging)
        print(f"Checking PatchDawn {VERSION} · {updates.REPO} · SHA-256", flush=True)
        updates.download_version(VERSION, source)
        # Avoid the group-writable bin directory created by older installers
        # on Debian. Remove only newly created, still empty folders on failure.
        created = []
        try:
            shared = command_directory(target, created=created)
            native = installed_native(target)
            if not os.access(target.parent, os.W_OK | os.X_OK):
                raise PermissionError("Cannot write to the command folder.")
            env = {
                key: os.environ[key]
                for key in ("HOME", "PATH", "LANG", "CONTINUUM_HOME")
                if key in os.environ
            }
            env["PATCHDAWN_NO_UPDATE"] = "1"
            for flags in ([], ["--check"]):
                subprocess.run(
                    [sys.executable, "-I", "-B", "install.py", *flags],
                    cwd=source,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,  # Report success only after both checks.
                    check=True,
                )
            result = subprocess.run(
                [str(target), "--version"],
                cwd=source,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                check=True,
            )
            if result.stdout.strip() != f"PatchDawn {VERSION}".encode():
                raise ValueError("The installed command reports a different version.")
        except BaseException:
            for directory, identity in reversed(created):
                with suppress(OSError):
                    if os.path.samestat(identity, directory.lstat()):
                        directory.rmdir()
            raise
    print(f"Verified · PatchDawn {VERSION} · {target}")
    if shared:
        print(rollback_note(shared))
    if native:
        print(
            "The optional Rust helper is not part of this install · install.py --native"
        )
    if str(target.parent) not in os.get_exec_path():
        print('For this terminal, run\nexport PATH="$HOME/.local/bin:$PATH"')


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Usage: sh tools/bootstrap/install.sh")
    try:
        answer = input(
            f"Download PatchDawn {VERSION} from GitHub and install it in "
            "~/.local/bin, replacing any existing PatchDawn version? [y/N] "
        )
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().casefold() not in ("y", "yes", "s", "si", "sí"):
        raise SystemExit("Installation cancelled. Nothing downloaded.")
    try:
        bootstrap()
    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
        zlib.error,
        RuntimeError,
        EOFError,
        http.client.HTTPException,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise SystemExit(f"Could not verify installation · {exc}") from exc
    onboarding.offer_setup()


if __name__ == "__main__":
    main()
