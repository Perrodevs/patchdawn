"""Project snapshots and recoverable edits on macOS."""

import difflib
import os
import re
import stat
import tempfile
from pathlib import Path

SKIP = {
    "node_modules",
    "dist",
    "build",
    "venv",
    "target",
    "__pycache__",
    "vendor",
    "coverage",
}
EXT = {
    "py",
    "js",
    "mjs",
    "cjs",
    "ts",
    "jsx",
    "tsx",
    "rs",
    "go",
    "swift",
    "java",
    "c",
    "cpp",
    "h",
    "css",
    "html",
    "md",
    "toml",
    "json",
    "txt",
}
PROTECTED = re.compile(
    r"(^|/)(__?tests?__?|tests?|test[^/]*|specs?|fixtures?|agents\.md|package-lock\.json)(/|$)|[._-](?:test|spec)\.",
    re.IGNORECASE,
)
SECRET = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*?(?:-----END [^-]*PRIVATE KEY-----|\Z)"
    r"|(?:sk-|gh[pousr]_|github_pat_|AIza|AKIA|xox[baprs]-)[\w-]{8,}"
    r"|(?:bearer\s+|https?://[^/\s:@]+:)[^\s\"']+"
    r"|(?<![\w.-])[\w.-]{0,80}(?:api[_-]?key|passwd|password|token|secret|authorization|clave|contraseña)[\w.-]{0,48}[\"']?\s*[:=]\s*(?:\"[^\"\n]*\"|'[^'\n]*'|(?:bearer\s+)?[^\s,;]+)",
    re.IGNORECASE,
)
SENSITIVE = re.compile(
    r"secret|credential|token|password|private.key|api.key|auth.json|keychain",
    re.IGNORECASE,
)


def redact(text):
    return SECRET.sub("[OCULTO]", text)


def clean(value):
    return "".join(c for c in str(value) if c.isprintable() or c in "\n\t")


def safe_name(name):
    p = Path(name)
    return (
        not p.is_absolute()
        and p.as_posix() == name
        and name.isprintable()
        and all(
            not x.startswith(".") and x not in SKIP and not SENSITIVE.search(x)
            for x in p.parts
        )
        and p.suffix[1:].lower() in EXT
    )


def read(root, name):
    p = root / name
    if not safe_name(name) or p.resolve() != p:
        raise ValueError("Ruta no autorizada.")
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > 100000
        ):
            raise ValueError("Archivo no admitido.")
        data = f.read(100001)
    if len(data) > 100000 or b"\0" in data:
        raise ValueError("Contenido no admitido.")
    return data.decode()


def snapshot(root):
    if (
        root in (Path.home(), Path("/"))
        or not root.is_dir()
        or root.resolve() != root
        or not os.access(root, os.R_OK | os.X_OK)
    ):
        raise ValueError("Abre una carpeta de proyecto accesible.")
    files = {}
    total = 0
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and d not in SKIP
            and not SENSITIVE.search(d)
            and not (Path(folder) / d).is_symlink()
        )
        for name in sorted(names):
            p = Path(folder) / name
            key = str(p.relative_to(root))
            if not safe_name(key) or not p.is_file() or p.is_symlink():
                continue
            try:
                text = read(root, key)
            except (OSError, ValueError, RuntimeError):
                continue
            if SECRET.search(text):
                continue
            total += len(text)
            if total > 8000000 or len(files) >= 1500:
                raise ValueError("Proyecto grande. Abre una subcarpeta.")
            files[key] = text
    return files


def validate(root, name, expected):
    if PROTECTED.search(name) or read(root, name) != expected:
        raise ValueError(f"Conflicto externo en {name}. Se conserva tu archivo.")


def write(root, name, old, new):
    validate(root, name, old)
    path = root / name
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".continuum-", delete=False
        ) as f:
            tmp = Path(f.name)
            f.write(new.encode())
            f.flush()
            os.fchmod(f.fileno(), path.stat().st_mode & 0o777)
            os.fsync(f.fileno())
        validate(root, name, old)
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def reverse(old, new, current):
    """Invert only unambiguous line changes. Preserve separate manual edits."""
    if current == new:
        return old
    before, after, now = (s.splitlines(True) for s in (old, new, current))
    matcher = difflib.SequenceMatcher(None, after, now, autojunk=False)
    blocks = matcher.get_matching_blocks()
    replacements = []
    for op, i, j, a, b in difflib.SequenceMatcher(
        None, after, before, autojunk=False
    ).get_opcodes():
        if op == "equal":
            continue
        match = next(
            (m for m in blocks if m.a <= i and j <= m.a + m.size and m.size), None
        )
        if not match or (i == j and (i == match.a or j == match.a + match.size)):
            raise ValueError("Conflicto al deshacer. Revisa el cambio manual.")
        start = match.b + i - match.a
        if i != j and (
            "".join(now).count("".join(after[i:j])) != 1
            or "".join(after).count("".join(after[i:j])) != 1
        ):
            raise ValueError("Cambio ambiguo. No se sobrescribió el archivo.")
        replacements.append((start, start + j - i, before[a:b]))
    for i, j, lines in reversed(replacements):
        now[i:j] = lines
    return "".join(now)
