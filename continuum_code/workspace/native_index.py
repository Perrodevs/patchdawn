"""Optional build-pinned tokenizer. Never discover libraries in a project."""

import os
import stat
import struct
import sys
from functools import cache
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
    fn = ctypes.CDLL(str(path)).continuum_tokens_v1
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
