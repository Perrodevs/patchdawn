"""Build a deterministic, explicitly allowlisted source installer for macOS."""

import hashlib
import stat
import zipfile

from install import MODULES, SOURCE
from terminal_ui import VERSION

NAME = f"Continuum-Code-{VERSION}"
CONTENTS = (
    *(f"{item}.py" for item in MODULES),
    "install.py",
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
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (dest / "SHA256SUMS.txt").write_text(f"{digest}  {path.name}\n")
    return path


if __name__ == "__main__":
    print(package(SOURCE / "dist"))
