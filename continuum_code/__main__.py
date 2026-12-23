"""Start from source, or pin the installed archive before importing the app."""

import shutil
import sys
import tempfile
from pathlib import Path


def run():
    archive = getattr(__spec__.loader, "archive", None)
    if not archive:
        from continuum_code.core.app import main

        return main()

    # zipimport caches offsets but reopens the file for lazy imports. Take a
    # private copy from one open file, so an atomic replacement cannot mix builds.
    # Use a system temp location independent of the project and its TMPDIR.
    original = Path(archive).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="continuum-run-", dir="/tmp") as folder:
        snapshot = Path(folder) / "continuum"
        with original.open("rb") as source, snapshot.open("xb") as destination:
            shutil.copyfileobj(source, destination)
        # Spawned workers inherit sys.path and the web worker uses __file__.
        sys.path[0] = str(snapshot)
        from continuum_code.workspace.native_index import pin_library

        pin_library(original, snapshot)
        from continuum_code.core.app import main

        return main()


if __name__ == "__main__":
    raise SystemExit(run())
