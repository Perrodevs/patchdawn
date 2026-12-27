"""Incremental in-memory project navigation. Never import or run project code."""

import ast
import hashlib
import re
from pathlib import Path

from continuum_code.terminal.language import t
from continuum_code.workspace import source_symbols
from continuum_code.workspace.workspace import clean, is_masked, redact

KINDS = ("definition", "reference", "import")
MAX_FILE = 3000
MAX_TOTAL = 80000


def python_symbols(text):
    yield from _tree_symbols(ast.parse(text))


def _tree_symbols(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield "definition", node.name, node.lineno
        elif isinstance(node, ast.Name):
            yield (
                "definition" if isinstance(node.ctx, ast.Store) else "reference",
                node.id,
                node.lineno,
            )
        elif isinstance(node, ast.Attribute):
            yield "reference", node.attr, node.lineno
        elif isinstance(node, ast.ImportFrom):
            yield "import", "." * node.level + (node.module or ""), node.lineno
            for alias in node.names:
                yield "reference", alias.name, alias.lineno
                if alias.asname:
                    yield "definition", alias.asname, alias.lineno
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield "import", alias.name, alias.lineno
                if alias.asname:
                    yield "definition", alias.asname, alias.lineno


class Index:
    def __init__(self):
        self.entries = {}
        self.skipped = []
        self.changed = 0
        self._query = None
        self._rank = {}
        self.python_facts = {}

    def update(self, files, *, describe_python=None):
        # Compare the approved snapshot by content, never by timestamps alone.
        # Cache derived data only, not source strings, syntax trees or prompts.
        facts = {}
        rank = {}
        entries = {}
        skipped = []
        changed = 0
        left = MAX_TOTAL
        for name, text in sorted(files.items()):
            if is_masked(text):
                continue
            ext = Path(name).suffix.lower()[1:]
            if ext != "py" and ext not in source_symbols.EXTENSIONS:
                continue
            if not left:
                skipped.append(name)
                continue
            digest = hashlib.sha256(text.encode()).digest()
            old = self.entries.get(name)
            same = old and old[0] == digest
            tree = None
            if same:
                item = old
            else:
                changed += 1
                try:
                    if ext == "py":
                        tree = ast.parse(text)
                        raw = _tree_symbols(tree)
                    else:
                        raw = source_symbols.extract(name, text)
                    symbols = sorted(set(raw), key=lambda row: (row[2], row[0], row[1]))
                    item = (digest, symbols[:MAX_FILE], len(symbols) > MAX_FILE)
                except (SyntaxError, ValueError, RecursionError, OverflowError):
                    item = (digest, [], True)
            if item[2] or len(item[1]) > left:
                skipped.append(name)
            if len(item[1]) > left:
                left = 0
                continue
            left -= len(item[1])
            entries[name] = item
            if same and name in self._rank:
                rank[name] = self._rank[name]
            if same and name in self.python_facts:
                facts[name] = self.python_facts[name]
            elif ext == "py" and describe_python:
                try:
                    if same:
                        tree = ast.parse(text)
                    facts[name] = describe_python(name, tree) if tree else None
                except (SyntaxError, ValueError, RecursionError, OverflowError):
                    facts[name] = None
        self.python_facts, self._rank = facts, rank
        self.entries, self.skipped, self.changed = entries, skipped, changed

    def matches(self, query="", kind=None):
        for path, (_, symbols, _) in self.entries.items():
            for category, name, line in symbols:
                if (kind is None or kind == category) and (
                    not query or query.casefold() == name.casefold()
                ):
                    yield path, category, name, line

    def focus(self, files, task):
        self.update(files)
        query = hashlib.sha256(task.encode()).digest()
        if self._query != query:
            self._rank.clear()
            self._query = query
        words = {w.casefold() for w in re.findall(r"\w+", task) if len(w) >= 3}
        for path, (_, symbols, _) in self.entries.items():
            if path not in self._rank:
                self._rank[path] = min(
                    (
                        (KINDS.index(kind), line)
                        for kind, name, line in symbols
                        if name.casefold() in words
                    ),
                    default=None,
                )
        return {path: hit for path, hit in self._rank.items() if hit is not None}

    def show(self, session, command, arg):
        session.refresh()
        self.update(session.files)
        pending = session.pending()
        print(
            t(
                "  Local index · {entries} files · {changed} parsed · {skipped} incomplete",
                entries=len(self.entries),
                changed=self.changed,
                skipped=len(self.skipped),
            )
        )
        if self.skipped:
            print(t("  Syntax or size limits · ") + clean(", ".join(self.skipped[:6])))
        if command == "/index" and not arg:
            print(
                t(
                    "  /index SYMBOL · /refs SYMBOL · /deps [file] · name matches, not resolved calls"
                )
            )
            return
        if command == "/refs" and not arg:
            raise ValueError("Use /refs SYMBOL.")
        if command == "/deps" and arg and arg not in self.entries:
            raise ValueError("Choose indexed source from /files.")
        rows = self.matches(
            "" if command == "/deps" else arg, "import" if command == "/deps" else None
        )
        count = 0
        for path, kind, name, line in rows:
            if command == "/deps" and arg and path != arg:
                continue
            if command == "/refs" and kind != "reference":
                continue
            count += 1
            if count <= 60:
                origin = "proposal" if path in pending else "disk"
                print(
                    f"  {clean(path)}:{line} · {t(origin)} · {t(kind)} · {clean(redact(name))[:160]}"
                )
        print(
            t("  {count} matches", count=count)
            + (t(" · first 60 shown") if count > 60 else "")
        )
