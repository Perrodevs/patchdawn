"""Compare 36 deterministic truecolor frames. Run each configuration separately."""

import argparse
import hashlib
import os
import resource
import sys
import tempfile
import tracemalloc
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.workspace import native_index
from continuum_code.worlds.engine import cell_color


def measure():
    from continuum_code.worlds.engine.singularity import DEFAULTS, Engine
    from continuum_code.worlds.gallery.catalog import HORIZONS

    signature = hashlib.sha256()
    tracemalloc.start()
    for world in HORIZONS:
        engine = Engine(
            DEFAULTS
            | {
                "theme": world,
                "color": "truecolor",
                "scene_time": "night",
                "adaptive": False,
            }
        )
        for _ in range(3):
            frame = engine.draw(
                1, 1, 160, 48, now=engine.react.last + 0.125, force=True
            )
            signature.update(frame.encode())
    peak = tracemalloc.get_traced_memory()[1]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print("Frame digest", signature.hexdigest())
    print(
        "Peak Python bytes",
        peak,
        "Peak RSS KiB",
        rss // 1024 if sys.platform == "darwin" else rss,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native",
        action="store_true",
        help="Compile the local Rust source with rustc.",
    )
    parser.add_argument(
        "--legacy-caches",
        action="store_true",
        help="Use the older color cache limits on the same scenes.",
    )
    args = parser.parse_args()
    os.environ.update(
        TERM="xterm-256color",
        NO_COLOR="",
        CONTINUUM_REDUCE_MOTION="",
        SSH_TTY="",
        SSH_CONNECTION="",
    )
    if args.legacy_caches:
        # Rebuild the wrappers before importing the gallery and its direct references.
        for name in ("mix", "nearest", "ink_code", "paper_code", "flat", "_appearance"):
            fn = getattr(cell_color, name)
            setattr(
                cell_color,
                name,
                lru_cache(maxsize=fn.cache_info().maxsize * 4)(fn.__wrapped__),
            )
    with tempfile.TemporaryDirectory() as temp:
        backend = None
        if args.native:
            lib, digest = install.compile_index(Path(temp) / "index")
            backend = native_index._load(lib, digest)
            if not getattr(backend, "cells", None):
                raise RuntimeError("Missing native cell packer")
        with patch.object(native_index, "backend", lambda: backend):
            measure()


if __name__ == "__main__":
    main()
