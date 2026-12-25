"""Prototype a runtime payload entirely in memory. Run with an isolated interpreter."""

import io
import os
import sys
import sysconfig
import zipfile
from pathlib import Path


def sources():
    # No user packages, caches, site customizations or links outside this runtime.
    prefix = Path(sys.base_prefix).resolve(strict=True)
    executable = Path(sys.executable).resolve(strict=True)
    stdlib = Path(sysconfig.get_path("stdlib")).resolve(strict=True)
    if not executable.is_relative_to(prefix) or not stdlib.is_relative_to(prefix):
        raise ValueError("Use a standalone system interpreter.")
    yield executable, "bin/python"
    if sysconfig.get_config_var("PYTHONFRAMEWORK"):
        library = prefix / "Python"
    else:
        library = Path(sysconfig.get_config_var("LIBDIR")) / sysconfig.get_config_var(
            "LDLIBRARY"
        )
    if library.is_file() and library.resolve().is_relative_to(prefix):
        yield library.resolve(), "lib/" + library.name
    omit = {
        "site-packages",
        "dist-packages",
        "test",
        "tests",
        "__pycache__",
        "ensurepip",
    }
    for base, subdirs, files in os.walk(stdlib):
        root = Path(base)
        subdirs[:] = sorted(
            d for d in subdirs if d not in omit and not (root / d).is_symlink()
        )
        for name in sorted(files):
            path = root / name
            if (
                path.suffix not in {".py", ".so"}
                or path.is_symlink()
                or not path.is_file()
            ):
                continue
            if name not in {"sitecustomize.py", "usercustomize.py"}:
                yield path, "stdlib/" + path.relative_to(stdlib).as_posix()


def estimate():
    if not sys.flags.isolated:
        raise SystemExit("Use python3 -I -B tools/bootstrap/size_probe.py")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for source, name in sources():
            archive.write(source, name)
        entries = archive.infolist()
    total = sum(item.file_size for item in entries)
    print(sys.version.split()[0], sysconfig.get_platform(), len(entries), "entries")
    print(
        total, "bytes before compression,", len(stream.getbuffer()), "bytes in memory"
    )


if __name__ == "__main__":
    estimate()
