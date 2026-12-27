"""Optional build-pinned tokenizer and graphics. Never discover libraries in a project."""

import os
import stat
import struct
import sys
from functools import cache, partial
from hashlib import sha256
from pathlib import Path

NATIVE_SHA256 = ""
SUFFIX = "dylib" if sys.platform == "darwin" else "so"
_RECORD = struct.Struct("=III")
_LANG = {"web": 0, "go": 1, "rs": 2}


def _verified_bytes(path, digest):
    owner = os.getuid()
    parent = path.parent.stat()
    info = path.lstat()
    if (
        parent.st_uid != owner
        or info.st_uid != owner
        or (parent.st_mode | info.st_mode) & 0o022
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size > 8_000_000
    ):
        return None
    data = path.read_bytes()
    return data if sha256(data).hexdigest() == digest else None


def pin_library(original, snapshot):
    """Keep only a trusted, matching native helper beside the session archive."""
    if not NATIVE_SHA256:
        return
    name = f"continuum-index-{NATIVE_SHA256}.{SUFFIX}"
    try:
        data = _verified_bytes(original.with_name(name), NATIVE_SHA256)
        if data is not None:
            with snapshot.with_name(name).open("xb") as target:
                target.write(data)
    except OSError:
        # A concurrent update may retire the helper. Keep the Python fallback.
        return


def _load(path, digest):
    import ctypes

    if _verified_bytes(path, digest) is None:
        return None
    library = ctypes.CDLL(str(path))
    fn = library.continuum_tokens_v1
    cells = getattr(library, "continuum_cells_v1", None)
    if cells is not None:
        cells.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_ubyte,
        )
        cells.restype = ctypes.c_bool
        fn.cells = cells
    if hasattr(library, "continuum_frame_v1"):
        fn.graphics = _graphics(library)
    fn.argtypes = (
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_ubyte,
        ctypes.POINTER(ctypes.c_uint32),
    )
    fn.restype = ctypes.c_size_t
    return fn


@cache
def backend():
    archive = getattr(__loader__, "archive", "")
    if not archive or not NATIVE_SHA256:
        return None
    try:
        library = (
            Path(archive)
            .resolve(strict=True)
            .with_name(f"continuum-index-{NATIVE_SHA256}.{SUFFIX}")
        )
        return _load(library, NATIVE_SHA256)
    except (OSError, ImportError, AttributeError, RuntimeError):
        return None


def tokens(text, lang):
    if not (256 <= len(text) <= 100_000 and text.isascii()):
        return None
    fn = backend()
    if fn is None:
        return None
    import ctypes

    buf = (ctypes.c_uint32 * (3 * len(text)))()
    count = fn(text.encode("ascii"), len(text), _LANG[lang], buf)
    if count > len(text):
        return None
    rows = _RECORD.iter_unpack(memoryview(buf).cast("B")[: count * _RECORD.size])
    return [
        ("<literal>", text[start + 1 : end - 1] if end - start <= 263 else None, line)
        if text[start] in ("'", '"', "`")
        else (text[start:end], None, line)
        for start, end, line in rows
    ]


def _graphics(library):
    import ctypes as c

    ptr, size, real, rgb = c.c_void_p, c.c_size_t, c.c_double, c.c_uint32
    methods = {}
    for name, args in {
        "rect": (size, size, size, size, rgb),
        "line": (real, real, real, real, rgb, c.c_int32),
        "ball": (real, real, real, real, rgb),
        "light": (c.c_int32, c.c_int32, real, rgb, real),
        "sphere": (real, real, c.c_int32, rgb, rgb, real),
        "dust": (size, real, rgb),
        "weather": (size, real, real, c.c_bool, rgb),
        "ring": (real, real, real, size, real, rgb),
        "land": (real, rgb, rgb, rgb),
        "orbit": (real, real, real, size, real, real, real, rgb),
        "tunnel": (real, real, real, real, real, rgb),
        "nova": (real, real, real, size, real, c.c_int32, rgb, rgb),
        "earth": (real, rgb, rgb, rgb),
        "storm": (real, real, real, real, rgb, rgb, rgb),
    }.items():
        brush = getattr(library, f"continuum_{name}_v1", None)
        if brush is None:
            return None
        brush.argtypes = (ptr, size, size, ptr, *args)
        brush.restype = None
        methods[name] = brush
    frame = library.continuum_frame_v1
    frame.argtypes = (
        ptr,
        ptr,
        ptr,
        c.c_bool,
        size,
        size,
        ptr,
        real,
        rgb,
        rgb,
        c.c_ubyte,
    )
    frame.restype = c.c_bool
    return frame, methods


def raster(width, height, random):
    """Opt in only for worlds using contiguous RGB storage."""
    graphics = getattr(backend(), "graphics", None)
    if (
        not graphics
        or len(random) != 4096
        or not 0 < width <= 65536
        or not 0 < height <= 65536
        or height % 2
        or width * height > 16_777_216
        or struct.calcsize("I") != 4
        or struct.calcsize("Q") != 8
    ):
        return None
    return _Raster(width, height, random, graphics)


class _Raster:
    def __init__(self, width, height, random, graphics):
        from array import array
        from ctypes import c_double, c_uint32

        self.pixels = array("I", [0]) * (width * height)
        # ctypes owns references to both arrays and pins the pixel buffer
        # against resizing while any of the bound brushes can access it.
        data = (c_uint32 * len(self.pixels)).from_buffer(self.pixels)
        table = (c_double * len(random))(*random)
        self.frame, methods = graphics
        for name, brush in methods.items():
            setattr(self, name, partial(brush, data, width, height, table))
        self.width = width
        self.size = width * height // 2
        self.output = None
        self.palette = None
        self.cover = ()

    def pack(self, buf, key, upper, cover):
        from array import array

        if len(buf) != self.size or (cover and len(cover) != self.size // self.width):
            return False
        if self.output is None:
            self.output = array("Q", [0]) * len(buf)
            self.previous = array("Q", [0]) * len(buf)
        if cover and cover != self.cover:
            self.cover = tuple(cover)
            self.prefix = array("I", cover)
        w = self.width
        if (
            len(self.pixels) != 2 * self.size
            or len(self.output) != self.size
            or len(self.previous) != self.size
            or (cover and len(self.prefix) != self.size // w)
        ):
            return False
        if not self.frame(
            self.pixels.buffer_info()[0],
            self.output.buffer_info()[0],
            self.previous.buffer_info()[0],
            self.palette != (key, upper),
            w,
            len(buf) // w,
            self.prefix.buffer_info()[0] if cover else None,
            *key,
            upper,
        ):
            return False
        self.palette = key, upper
        if not cover:
            buf[:] = self.output
        else:
            for row, skip in enumerate(cover):
                if skip < w:
                    start, end = row * w + skip, (row + 1) * w
                    buf[start:end] = self.output[start:end]
        return True


def pack_cells(px, buf, width, key, upper, raster=None, cover=()):
    """Use only the installer's pinned helper, falling back on older builds."""
    from array import array

    cells = getattr(backend(), "cells", None)
    if not cells or width < 1 or len(px) != 2 * len(buf) or len(buf) % width:
        return False
    if cover and (
        len(cover) != len(buf) // width or any(not 0 <= n <= width for n in cover)
    ):
        return False
    if raster is not None and raster.pixels is px and raster.width == width:
        return raster.pack(buf, key, upper, cover)
    row = array("Q", [0]) * width
    for i in range(0, len(buf), width):
        skip = cover[i // width] if cover else 0
        if skip == width:
            continue
        pair = array("I", px[2 * i : 2 * (i + width)])
        if (
            pair.itemsize != 4
            or row.itemsize != 8
            or not cells(
                pair.buffer_info()[0], row.buffer_info()[0], width, *key, upper
            )
        ):
            return False
        buf[i + skip : i + width] = row[skip:] if skip else row
    return True
