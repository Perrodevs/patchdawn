"""Build a deterministic, explicitly allowlisted source installer for macOS."""

import hashlib
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from continuum_code.terminal.terminal_ui import VERSION
from install import MODULES, RUST_SOURCE, SOURCE

NAME = f"PatchDawn-{VERSION}"
CONTENTS = (
    *(f"{item}.py" for item in MODULES),
    "install.py",
    RUST_SOURCE,
    "docs/index.html",
    "docs/guide.css",
    "docs/guide.js",
    "docs/lessons.js",
    "docs/commands.js",
    "docs/saturn.js",
    "docs/assets/fonts/OFL-DMSans.txt",
    "docs/assets/fonts/OFL-Oxanium.txt",
    "docs/assets/fonts/dm-sans-latin.woff2",
    "docs/assets/fonts/oxanium-latin.woff2",
    "docs/assets/patchdawn-cover.png",
    "docs/assets/patchdawn.svg",
    "docs/architecture.md",
    "docs/workspaces.md",
    "docs/nodes.md",
    "docs/fleet.md",
    "docs/node-agent.md",
    "docs/linux-node.md",
    "docs/compatibility.md",
    "docs/security-review.md",
    "README.md",
    "ROADMAP.md",
    "UPGRADING.md",
    "EVALUATION.md",
    "SINGULARITY.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "RELEASE_NOTES.md",
    "examples/plugins/notes.json",
    "examples/store/AGENTS.md",
    "examples/store/store.py",
    "examples/store/test_store.py",
)


def package(dest):
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / (NAME + "-macOS.zip")
    checksum = dest / "SHA256SUMS.txt"
    if path.is_symlink() or checksum.is_symlink():
        raise ValueError("Unsafe package destination.")
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        staged = Path(temp) / path.name
        _archive(staged)
        digest = hashlib.sha256(staged.read_bytes()).hexdigest()
        staged_sum = staged.with_name(checksum.name)
        staged_sum.write_text(f"{digest}  {path.name}\n")
        os.replace(staged, path)
        os.replace(staged_sum, checksum)
    return path


def _archive(path):
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(CONTENTS):
            source = SOURCE / name
            if source.is_symlink() or source.resolve() != source:
                raise ValueError("Package cannot contain links.")
            info = zipfile.ZipInfo(f"{NAME}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(
                info,
                source.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )


if __name__ == "__main__":
    print(package(SOURCE / "dist"))
