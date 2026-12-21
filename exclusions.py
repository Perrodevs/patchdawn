"""Conservative project exclusions. No Git executable or user configuration required."""

import fnmatch
import os
import stat
import unicodedata
from pathlib import Path


def canonical(value):
    return unicodedata.normalize("NFC", value).casefold()


def load_patterns(folder):
    for filename in (".gitignore", ".continuumignore"):
        path = folder / filename
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            continue
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Archivo de exclusiones no admitido.")
            data = stream.read(100001)
        if len(data) > 100000 or b"\0" in data:
            raise ValueError("Archivo de exclusiones demasiado grande o ilegible.")
        for line in data.decode("utf-8-sig").splitlines():
            rule = line.strip()
            if not rule or rule.startswith(("#", "!")):
                continue
            if len(rule) > 1024 or rule.count("**/") > 16:
                raise ValueError("Patrón de exclusión demasiado complejo.")
            rule = canonical(rule.removesuffix("/"))
            if rule:
                yield rule


class Exclusions:
    """Read each directory once per scan. Never re-include previously excluded paths."""

    def __init__(self, root):
        self.root = root
        self.cache = {}

    def blocked(self, name):
        item = Path(name)
        if item.is_absolute() or ".." in item.parts:
            return True
        folder = self.root
        for i, part in enumerate(item.parts):
            if folder not in self.cache:
                self.cache[folder] = tuple(load_patterns(folder))
            relative = canonical("/".join(item.parts[i:]))
            parts = relative.split("/")
            for pattern in self.cache[folder]:
                if "/" not in pattern:
                    if any(fnmatch.fnmatchcase(piece, pattern) for piece in parts):
                        return True
                else:
                    # Match prefixes too, e.g. /data and data/reports/**.
                    rule = pattern.removeprefix("/")
                    variants = [rule]
                    while "**/" in rule:
                        rule = rule.replace("**/", "", 1)
                        variants.append(rule)
                    if any(
                        fnmatch.fnmatchcase("/".join(parts[:n]), variant)
                        for variant in variants
                        for n in range(1, len(parts) + 1)
                    ):
                        return True
            folder = folder / part
            if folder.is_symlink():
                return True
            if not folder.is_dir():
                break
        return False
