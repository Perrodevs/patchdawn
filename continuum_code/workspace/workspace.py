"""Project snapshots and recoverable edits on macOS."""

import difflib
import os
import re
import stat
from pathlib import Path

from continuum_code.security.exclusions import Exclusions, canonical
from continuum_code.workspace import placing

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
    "mts",
    "cts",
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
    r"(^|/)(__?tests?__?|tests?|test[^/]*|specs?|fixtures?|conftest\.py|agents\.md|package-lock\.json)(/|$)|[._-](?:test|spec)\.|_test\.go$",
    re.IGNORECASE,
)
# A new file with one of these names adds tests. It cannot weaken those that exist.
_TESTS = re.compile(
    r"(^|/)(__?tests?__?|tests?|test[^/]*|specs?)(/|$)|[._-](?:test|spec)\.|_test\.go$",
    re.IGNORECASE,
)
_NEVER = re.compile(
    r"(^|/)(fixtures?|conftest\.py|agents\.md|package-lock\.json)(/|$)",
    re.IGNORECASE,
)
# JWT. The lookahead checks each run of characters once, keeping the scan linear.
_JWT = (
    r"(?<![A-Za-z0-9_-])(?=[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,})"
    r"(?:[A-Za-z0-9_-]*-)?eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"
)
# Consume an entire candidate even when no @ follows. Searching the same
# suffix from each nested "https://" makes long node responses quadratic.
_HTTP_URL = re.compile(
    r"""https?://[^/\s:@]+:(?!\d{1,5}/)(?:(?P<login>[^\s@]+@[^\s"']*)|[^\s@]+)""",
    re.IGNORECASE,
)
# Spaced code that computes, passes on or clears a value holds no credential.
# Any text literal, or a bare word that could be a password, still counts.
_CODE = (
    r"(?![ \t]*(?::[ \t]*[\w.\[\], |]{1,60})?(?:"
    r"[ \t]+=[ \t]+(?:"
    r"(?:None|True|False|null|nil|undefined|\[\]|\{\}|\"\"|'')"
    r"|(?:await[ \t]+)?[A-Za-z_]\w*(?:(?:\.|::)[A-Za-z_]\w*){0,8}!?[(\[][^\"'`\r\n]{0,200}"
    r"|(?:self|this|config|settings|args|options|request|req|ctx|context|process\.env)"
    r"(?:\.[A-Za-z_]\w*)+"
    r"|os\.environ(?:\.get\(|\[)[\"'][A-Z_][A-Z_0-9]*[\"'][)\]]"
    r")[ \t]*;?[ \t]*(?:\#[^\"'\r\n]{0,200})?(?:\r?\n|\Z)"
    # A block that starts below, as in "while tokens:".
    r"|:[ \t]*\r?\n[ \t]+(?:(?:if|for|while|return|raise|break|continue|pass|try|with|yield)\b"
    r"|[A-Za-z_][\w.]{0,60}(?:[(\[]|[ ][-+*/]?=[ ]))"
    # Comparing with punctuation, as a parser does.
    r"|[ \t]*[!=]==?[ \t]*(?P<quote>[\"'])[^\w\s\"']{0,3}(?P=quote)))"
)
SECRET = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*?(?:-----END [^-]*PRIVATE KEY-----|\Z)"
    r"|(?:sk-|gh[pousr]_|github_pat_|AIza|AKIA|xox[baprs]-)[\w-]{8,}"
    r"|(?:postgres(?:ql)?|mysql|redis|mongodb(?:\+srv)?|amqp)://[^\s/:@]+:[^\s]+"
    r"|(?:glpat-|npm_|pypi-)[\w-]{12,}"
    r"|" + _JWT + r"|bearer\s+[^\s\"']+"
    # Exempt only numeric usage counters, never arbitrary token/password values.
    r"|(?<![\w.-])(?!(?:(?:self|session)\.)?(?:max|prompt|completion|input|output|total)_tokens"
    r"""["']?[ \t]*[:=][ \t]*\d{1,9}(?=[ \t]*(?:[,;)}\]#]|\r?\n|\Z)))"""
    # A keyword argument that only repeats its own name holds no value.
    r"(?!(?P<name>[A-Za-z_]\w*)=(?P=name)[ \t]*[,)\r\n])"
    # A tokenizer builds a list. Known key formats are still caught inside it.
    r"(?!(?:[a-z_]\w*\.)?(?:[a-z]+_)?tokens = [a-z_][\w.]{0,60}[(\[][^\r\n]{0,300}(?:\r?\n|\Z))"
    r"(?!(?:self|this)\.(?P<field>[A-Za-z_]\w*) = (?P=field);?[ \t]*(?:\r?\n|\Z))"
    r"[\w.-]{0,80}(?:api[_-]?key|passwd|password|token|secret|authorization|clave|contraseña)"
    r"""[\w.-]{0,48}["']?""" + _CODE +
    # Only simple reads with no literal default, concatenation or extra argument.
    r"""(?![ \t]*(?::[ \t]*(?:str|string|bytes))?[ \t]*=[ \t]*"""
    r"""(?:os\.getenv\(["'][A-Z_][A-Z_0-9]*["']\)|(?:getpass\.)?getpass\(\)|\w+\.split\(\))"""
    r"""[ \t]*(?:\r?\n|\Z))\s*"""
    # Consume a type before a default value. A bare annotation has no value.
    r"(?::[ \t]*(?:str|string|bytes)[ \t]*=|:(?![ \t]*(?:str|string|bytes)[ \t]*[,);])"
    r"|==(?=\s*[\"'])|=(?!=))\s*"
    r"""(?:"[^"\n]*"|'[^'\n]*'|(?:bearer\s+)?[^\s,;]+)""",
    re.IGNORECASE,
)
SENSITIVE = re.compile(
    r"secret|credential|token|password|private.?key|api.?key|auth\.json|keychain"
    r"|^(?:id_(?:rsa|ed25519|ecdsa)|kubeconfig|netrc|npmrc|env|cookies?|service[-_]?account)(?:[._-]|$)",
    re.IGNORECASE,
)


def _credentials():
    # Query the live environment without importing providers (which imports us).
    for variable in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "CONTINUUM_API_KEY",
        *(
            k
            for k in os.environ
            if k.startswith(("CONTINUUM_NODE_", "CONTINUUM_RESEARCH_"))
        ),
    ):
        value = os.getenv(variable)
        if value and len(value) >= 8:
            yield value


def has_credential(text, *, normalize=None):
    if normalize:
        folded = normalize(text)
        return any(normalize(key) in folded for key in _credentials())
    return any(key in text for key in _credentials())


def has_secret(text):
    return (
        bool(SECRET.search(text))
        or has_credential(text)
        or any(m["login"] for m in _HTTP_URL.finditer(text))
    )


def redact(text):
    # Mask overlapping values before replacing any shorter prefix.
    for key in sorted(_credentials(), key=len, reverse=True):
        text = text.replace(key, "[REDACTED]")
    text = _HTTP_URL.sub(lambda m: "[REDACTED]" if m["login"] else m[0], text)
    return SECRET.sub("[REDACTED]", text)


def clean(value):
    return "".join(c for c in str(value) if c.isprintable() or c in "\n\t")


def ends(text, size):
    """Keep the start and the end of a long log. The first error is often the cause."""
    if len(text) <= size:
        return text
    head = text[: size * 2 // 5]
    tail = text[-(size - len(head) - 40) :]
    # Prefer whole lines, unless a single line fills that side.
    head = head[: head.rfind("\n") + 1] or head
    tail = tail[tail.find("\n") + 1 :] or tail
    return f"{head.rstrip()}\n[… middle of the output omitted …]\n{tail}"


def safe_name(name):
    p = Path(name)
    return (
        not p.is_absolute()
        and len(p.parts) <= 32
        and len(name.encode()) <= 1024
        and not any(c in name for c in (":", "\\"))
        and all(len(x.encode()) <= 255 for x in p.parts)
        and p.as_posix() == name
        and name.isprintable()
        and not has_secret(name)
        and all(
            not x.startswith(".")
            and canonical(x) not in SKIP
            and not SENSITIVE.search(x)
            for x in p.parts
        )
        and p.suffix[1:].lower() in EXT
    )


def read(root, name, exclusions=None):
    p = root / name
    if (
        not safe_name(name)
        or p.resolve() != p
        or (exclusions or Exclusions(root)).blocked(name)
    ):
        raise ValueError("Unauthorized path.")
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > 100000
        ):
            raise ValueError("Unsupported file.")
        data = f.read(100001)
    if len(data) > 100000 or b"\0" in data:
        raise ValueError("Unsupported content.")
    return data.decode()


# Recover a read-only copy only for complete, simple Python assignments.
# Never expose a known key, a mixed secret file, or another occurrence.
_PLAIN_PASSWORD = re.compile(
    r"""^[ \t]*(?:password|passwd|clave)[ \t]*=[ \t]*(["'])([A-Za-z]{6,64})\1[ \t]*\r?$""",
    re.MULTILINE | re.IGNORECASE,
)


class _MaskedSource(str):
    """Carry read-only provenance through snapshot copies and index rebuilds."""


def is_masked(text):
    return isinstance(text, _MaskedSource)


def masked_source(name, text):
    if not name.endswith(".py") or has_credential(text):
        return None
    matches = list(_PLAIN_PASSWORD.finditer(text))
    if not 1 <= len(matches) <= 8 or has_secret(_PLAIN_PASSWORD.sub("", text)):
        return None
    values = {m[2] for m in matches}
    if any(
        has_secret(value) or value.casefold() in name.casefold() for value in values
    ):
        return None
    masked = text
    for m in reversed(matches):
        masked = masked[: m.start(2)] + "[REDACTED]" + masked[m.end(2) :]
    if any(value.casefold() in masked.casefold() for value in values):
        return None
    if len(masked.encode()) > 100000:
        return None
    return _MaskedSource(masked), tuple(
        1 + text.count("\n", 0, m.start()) for m in matches
    )


def snapshot(root, *, omissions=None):
    if (
        root in (Path.home(), Path("/"))
        or not root.is_dir()
        or root.resolve() != root
        or not os.access(root, os.R_OK | os.X_OK)
    ):
        raise ValueError("Open an accessible project folder.")
    exclusions = Exclusions(root)
    files = {}
    total = 0
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and canonical(d) not in SKIP
            and not SENSITIVE.search(d)
            and not (Path(folder) / d).is_symlink()
            and not exclusions.blocked(str((Path(folder) / d).relative_to(root)))
        )
        for name in sorted(names):
            p = Path(folder) / name
            key = str(p.relative_to(root))
            if not safe_name(key) or not p.is_file() or p.is_symlink():
                continue
            if exclusions.blocked(key):
                continue
            try:
                text = read(root, key, exclusions)
            except (OSError, ValueError, RuntimeError):
                continue
            if has_secret(text):
                safe = masked_source(key, text)
                if safe is None:
                    if omissions is not None:
                        omissions["sensitive"] = omissions.get("sensitive", 0) + 1
                    continue
                text, lines = safe
                if omissions is not None:
                    omissions.setdefault("masked", {})[key] = lines
            total += len(text)
            if total > 8000000 or len(files) >= 1500:
                raise ValueError("Large project. Open a subfolder.")
            files[key] = text
    return files


def new_test(name):
    """Tell whether a name is a test. One that does not exist could be added."""
    return bool(_TESTS.search(name)) and not _NEVER.search(name)


def validate(root, name, expected, *, created=False):
    """Check one write. Tests are closed, so nothing can hide a failure in them.

    `created` opens only a test that does not exist yet, or one that the journal
    shows PatchDawn made. It never comes from what a model says.
    """
    if not safe_name(name) or (
        PROTECTED.search(name) and not (created and new_test(name))
    ):
        raise ValueError("Unauthorized path or protected file.")
    path = root / name
    if path.resolve() != path or Exclusions(root).blocked(name):
        raise ValueError("Excluded path or link. File not written.")
    if expected is None:
        if (
            os.path.lexists(path)
            or path.resolve() != path
            or any(
                os.path.lexists(parent) and (parent.is_symlink() or not parent.is_dir())
                for parent in path.parents
                if parent.is_relative_to(root)
            )
        ):
            raise ValueError(f"Conflict creating {name}. Nothing overwritten.")
    elif read(root, name) != expected:
        raise ValueError(f"External conflict in {name}. Your file was preserved.")


def write(root, name, old, new, *, created=False, mode=None, trace=None):
    """Write one file. `mode` is only for a file that comes back or moves.

    `trace` keeps in the journal what a closed program would leave behind.
    """
    validate(root, name, old, created=created)
    trace = trace or placing.Trace()
    target = Path(name).name
    with placing.parent_fd(root, name, old is None) as directory:

        def check():
            validate(root, name, old, created=created)
            if not os.path.samestat(os.fstat(directory), (root / name).parent.stat()):
                raise ValueError("Destination changed during editing.")

        if old is None:
            placing.create(directory, target, new, mode, trace)
        elif new is None:
            check()
            placing.remove(directory, target, old, trace)
        else:
            placing.replace(directory, target, old, new, check, trace)


def invert(name, old, new, current):
    """Undo one write, also of a file that was deleted. None means no file."""
    if new is None:
        if current is not None:
            raise ValueError(f"{name} exists again. Your file was kept.")
        return old
    if current is None:
        raise ValueError(f"{name} was removed or moved outside PatchDawn.")
    return reverse(old, new, current)


def reverse(old, new, current):
    """Invert only unambiguous line changes. Preserve separate manual edits."""
    if current == new:
        return old
    if old is None:
        raise ValueError("File changed after creation. Keeping it.")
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
            raise ValueError("Undo conflict. Review your manual edit.")
        start = match.b + i - match.a
        if i != j and (
            "".join(now).count("".join(after[i:j])) != 1
            or "".join(after).count("".join(after[i:j])) != 1
        ):
            raise ValueError("Ambiguous change. File not overwritten.")
        replacements.append((start, start + j - i, before[a:b]))
    for i, j, lines in reversed(replacements):
        now[i:j] = lines
    return "".join(now)
