"""Folders, links, routes and what a change can reach. Never runs project code.

A link is certain only when an import leads to one exact file. Everything read
from names or from the shape of the code says that it is a guess.
"""

import ast
import json
import posixpath
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field

from continuum_code.execution.runner import is_python_test
from continuum_code.terminal import console_view as view
from continuum_code.terminal import picker
from continuum_code.terminal.language import t
from continuum_code.workspace import source_symbols
from continuum_code.workspace.workspace import clean, is_masked, redact

USAGE = "Use /map, /map FILE, /map impact FILE or SYMBOL, /map routes or /map cycles."
SHOWN = 40
WEB = tuple("." + ext for ext in ("ts", "tsx", "js", "jsx", "mjs", "cjs", "mts", "cts"))
VERBS = "get|post|put|patch|delete|head|options"
JS_ROUTE = re.compile(
    rf"\b(?:app|router|server|api|fastify|route[rs]?)\.({VERBS}|all|use)\(\s*"
    r"""(['"`])(/[^'"`\n]{0,200})\2""",
    re.IGNORECASE,
)
ASSET = re.compile(
    r"""<(?:script|link|a|iframe|img)\b[^>]*?\b(?:src|href)\s*=\s*["']([^"'#?]+)""",
    re.IGNORECASE,
)
CSS_IMPORT = re.compile(r"""@import\s+(?:url\()?["']([^"']+)["']""")
JS_TEST = re.compile(r"(?:^|/)(?:__tests__/.*|[^/]+\.(?:test|spec)\.[cm]?[jt]sx?)$")


@dataclass
class Map:
    links: dict = field(default_factory=lambda: defaultdict(dict))
    users: dict = field(default_factory=lambda: defaultdict(dict))
    outside: dict = field(default_factory=lambda: defaultdict(set))
    routes: list = field(default_factory=list)
    entries: list = field(default_factory=list)
    unread: list = field(default_factory=list)
    stems: dict = field(default_factory=lambda: defaultdict(list))

    def join(self, source, target, certain):
        if source != target:
            certain = certain or self.links[source].get(target, False)
            self.links[source][target] = self.users[target][source] = certain


def is_test(name):
    stem = name.rpartition("/")[2]
    return bool(
        is_python_test(name)
        or JS_TEST.search(name)
        or stem.endswith("_test.go")
        or name.startswith("tests/")
        and name.endswith(".rs")
    )


def _python_file(files, module):
    path = module.replace(".", "/")
    return next(
        (name for name in (path + ".py", path + "/__init__.py") if name in files), None
    )


def _find_python(files, module, folder, stems):
    """An exact path is certain. A unique file with that ending is a guess."""
    if not module:
        return None, False
    if found := _python_file(files, module):
        return found, True
    beside = posixpath.join(folder, module.replace(".", "/")) if folder else ""
    if beside:
        for name in (beside + ".py", beside + "/__init__.py"):
            if name in files:
                return name, True
    ends = ("/" + module.replace(".", "/") + ".py",)
    ends += ("/" + module.replace(".", "/") + "/__init__.py",)
    near = stems.get(module.rpartition(".")[2], ())
    guesses = [name for name in near if name.endswith(ends)]
    return (guesses[0], False) if len(guesses) == 1 else (None, False)


def _text(node):
    return node.value if isinstance(node, ast.Constant) else None


def _python_routes(name, tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for mark in node.decorator_list:
                if (
                    not isinstance(mark, ast.Call)
                    or not isinstance(mark.func, ast.Attribute)
                    or not mark.args
                ):
                    continue
                verb, path = mark.func.attr, _text(mark.args[0])
                if not isinstance(path, str) or not path.startswith("/"):
                    continue
                if verb == "route":
                    methods = next(
                        (k.value for k in mark.keywords if k.arg == "methods"), None
                    )
                    found = [_text(e) for e in getattr(methods, "elts", [])]
                    verb = "|".join(v for v in found if isinstance(v, str)) or "get"
                elif not re.fullmatch(VERBS + "|websocket", verb):
                    continue
                yield verb.upper(), path, name, node.lineno, node.name
        elif (
            name.endswith("urls.py")
            and isinstance(node, ast.Call)
            and getattr(node.func, "id", "") in ("path", "re_path")
            and len(node.args) > 1
            and isinstance(path := _text(node.args[0]), str)
        ):
            target = node.args[1]
            shown = getattr(target, "attr", None) or getattr(target, "id", "")
            yield "ANY", "/" + path.lstrip("/"), name, node.lineno, shown


def _facts(name, tree):
    # Keep import names, not resolved edges. A newly created sibling can turn
    # yesterday's external dependency into an exact local link.
    imports, scripts = [], []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(
                (
                    getattr(node, "module", None),
                    getattr(node, "level", None),
                    tuple(alias.name for alias in node.names),
                )
            )
        elif (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and getattr(node.test.left, "id", "") == "__name__"
            and not is_test(name)
            and not name.startswith("tests/")
        ):
            scripts.append(node.lineno)
    return imports, scripts, tuple(_python_routes(name, tree))


def _python(found, files, name, facts):
    imports, scripts, routes = facts
    folder = posixpath.dirname(name)
    for module, level, names in imports:
        if level is None:
            for alias in names:
                target, certain = _find_python(files, alias, folder, found.stems)
                if target:
                    found.join(name, target, certain)
                else:
                    found.outside[name].add(alias.partition(".")[0])
        else:
            module, base = module or "", folder
            if level:
                for _ in range(level - 1):
                    base = posixpath.dirname(base)
                module = ".".join(filter(None, (base.replace("/", "."), module)))
            start = "" if level else folder
            whole, certain = _find_python(files, module, start, found.stems)
            missing = []
            for alias in names:
                # A name can be a file of the package or something inside it.
                child = ".".join(filter(None, (module, alias)))
                part, exact = _find_python(files, child, start, found.stems)
                if part:
                    found.join(name, part, exact)
                else:
                    missing.append(alias)
            if whole and missing:
                # A name the file never mentions may be a module you excluded.
                known = all(
                    n == "*" or re.search(rf"\b{re.escape(n)}\b", files[whole])
                    for n in missing
                )
                found.join(name, whole, certain and known)
            elif missing and module and not level:
                found.outside[name].add(module.partition(".")[0])
    found.entries.extend((name, line, t("runs as a script")) for line in scripts)
    found.routes.extend(routes)


def _near(files, name, target):
    """Resolve a relative web path without leaving the project."""
    path = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
    if path.startswith("../"):
        return None
    options = [path, *(path + ext for ext in WEB)]
    options += [posixpath.join(path, "index" + ext) for ext in WEB]
    # TypeScript projects write .js for a file that is .ts on disk.
    if path.endswith((".js", ".jsx")):
        options.append(path[:-2] + "ts" if path.endswith("js") else path[:-3] + "tsx")
    return next((option for option in options if option in files), None)


def _web(found, files, name, text, symbols):
    for kind, target, _ in symbols:
        if kind != "import":
            continue
        if target.startswith("."):
            if path := _near(files, name, target):
                found.join(name, path, True)
        elif target.startswith(("@/", "~/")):
            tail = target[2:]
            for start in ("src/", "", "app/"):
                if path := _near(files, "x", start + tail):
                    found.join(name, path, False)
                    break
        else:
            parts = target.removeprefix("node:").split("/")
            found.outside[name].add("/".join(parts[: 2 if target[0] == "@" else 1]))
    for match in JS_ROUTE.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        found.routes.append((match[1].upper(), match[3], name, line, ""))
    # Next.js takes the address from the folder.
    page = re.fullmatch(
        r"(?:src/)?(?:app/(.*?)/?(page|route)|pages/(.*?))\.[jt]sx?", name
    )
    if page and not name.rpartition("/")[2].startswith("_"):
        path = page[1] if page[2] else (page[3] or "").removesuffix("index")
        path = re.sub(r"\([^)]*\)/?", "", path or "").strip("/")
        verb = "API" if page[2] == "route" or path.startswith("api/") else "PAGE"
        found.routes.append((verb, "/" + path, name, 1, ""))


def _go(found, files, name, symbols, module):
    for kind, target, _ in symbols:
        if kind != "import":
            continue
        if module and (target == module or target.startswith(module + "/")):
            folder = target.removeprefix(module).strip("/")
            for other in files:
                if (
                    other.endswith(".go")
                    and not other.endswith("_test.go")
                    and posixpath.dirname(other) == folder
                ):
                    found.join(name, other, True)
        else:
            found.outside[name].add(target)


def _rust(found, files, name, text, symbols):
    folder, stem = posixpath.split(name)
    inside = folder if stem in ("main.rs", "lib.rs", "mod.rs") else name[:-3]
    for match in re.finditer(r"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", text):
        for path in (f"{inside}/{match[1]}.rs", f"{inside}/{match[1]}/mod.rs"):
            if path.lstrip("/") in files:
                found.join(name, path.lstrip("/"), True)
    root = "src" if name.startswith("src/") else folder
    for kind, target, _ in symbols:
        if kind != "import":
            continue
        parts = target.split("::")
        if parts[0] != "crate":
            if parts[0] not in ("self", "super", "std", "core", "alloc"):
                found.outside[name].add(parts[0])
            continue
        for size in range(len(parts), 1, -1):
            path = "/".join((root, *parts[1:size]))
            hit = next((p for p in (path + ".rs", path + "/mod.rs") if p in files), "")
            if hit:
                found.join(name, hit, True)
                break


def build(files, index):
    """Read the visible snapshot once. Files you excluded are never in it."""
    index.update(files, describe_python=_facts)
    found = Map()
    for name in files:
        if name.endswith(".py"):
            parts = name[:-3].removesuffix("/__init__").rpartition("/")
            found.stems[parts[2]].append(name)
    module = re.search(r"(?m)^module\s+(\S+)", files.get("go.mod", ""))
    module = module[1] if module else ""
    for name in sorted(files):
        text = files[name]
        if is_masked(text):
            continue
        ext = name.rpartition(".")[2].lower()
        symbols = index.entries.get(name, (None, [], False))[1]
        try:
            if ext == "py":
                if name in index.python_facts:
                    facts = index.python_facts[name]
                else:
                    # A full symbol budget must not hide routes in later files.
                    facts = _facts(name, ast.parse(text))
                if facts is None:
                    found.unread.append(name)
                else:
                    _python(found, files, name, facts)
            elif ext in source_symbols.WEB:
                _web(found, files, name, text, symbols)
            elif ext == "go":
                _go(found, files, name, symbols, module)
            elif ext == "rs":
                _rust(found, files, name, text, symbols)
            elif ext in ("html", "htm", "css"):
                for match in (ASSET if ext != "css" else CSS_IMPORT).finditer(text):
                    outside = re.match(r"[a-z]+:|/", match[1], re.IGNORECASE)
                    if not outside and (path := _near(files, name, match[1])):
                        found.join(name, path, True)
        except (SyntaxError, ValueError, RecursionError):
            found.unread.append(name)
        stem = name.rpartition("/")[2]
        if stem in ("main.go", "main.rs", "manage.py", "index.html") and not any(
            entry[0] == name for entry in found.entries
        ):
            found.entries.append((name, 1, t("usual starting file")))
    try:
        package = json.loads(files.get("package.json", "{}"))
        main = package.get("main") if isinstance(package, dict) else None
        if isinstance(main, str) and (path := _near(files, "package.json", main)):
            found.entries.append((path, 1, t("main in package.json")))
    except ValueError:
        found.unread.append("package.json")
    return found


def reach(found, starts):
    """Files that use these ones, directly or through others, with the distance.

    A path is certain only if every step of it is.
    """
    seen = dict.fromkeys(starts, (0, True))
    queue = deque(starts)
    while queue:
        name = queue.popleft()
        steps, sure = seen[name]
        for user, certain in found.users.get(name, {}).items():
            new = (steps + 1, sure and certain)
            old = seen.get(user)
            if old is None or (new[1] and not old[1]):
                seen[user] = new
                queue.append(user)
    return {name: value for name, value in seen.items() if name not in starts}


def cycles(found):
    """Groups of files that need each other, found without deep recursion."""
    order, seen = [], set()
    for start in sorted(found.links):
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(sorted(found.links[start])))]
        while stack:
            name, rest = stack[-1]
            following = next((t for t in rest if t not in seen), None)
            if following is None:
                order.append(name)
                stack.pop()
            else:
                seen.add(following)
                stack.append((following, iter(sorted(found.links.get(following, {})))))
    groups, done = [], set()
    for start in reversed(order):
        if start in done:
            continue
        group, queue = [], [start]
        done.add(start)
        while queue:
            name = queue.pop()
            group.append(name)
            for user in found.users.get(name, {}):
                if user not in done:
                    done.add(user)
                    queue.append(user)
        if len(group) > 1:
            groups.append(sorted(group))
    return groups


def folders(files, found):
    """Files and links by folder, two levels deep."""

    def place(name):
        return "/".join(name.split("/")[:-1][:2]) or t("(top folder)")

    count, out = defaultdict(int), defaultdict(set)
    for name in files:
        count[place(name)] += 1
    for source, targets in found.links.items():
        for target in targets:
            if place(source) != place(target):
                out[place(source)].add(place(target))
    return [(name, count[name], sorted(out[name])) for name in sorted(count)]


def _more(rows):
    yield from rows[:SHOWN]
    if len(rows) > SHOWN:
        yield t("    … and {value} more", value=len(rows) - SHOWN)


def _mark(certain):
    return "" if certain else " · guess"


def overview(files, found):
    total = sum(len(targets) for targets in found.links.values())
    guesses = sum(not sure for t in found.links.values() for sure in t.values())
    yield t(
        "  Project map · {files} files · {total} links · {guesses} guessed",
        files=len(files),
        total=total,
        guesses=guesses,
    )
    if found.entries:
        yield t("  Where it starts")
        yield from _more([f"    {n}:{line} · {why}" for n, line, why in found.entries])
    yield t("  Folders")
    yield from _more(
        [
            f"    {name} · {count} file{'s' * (count != 1)}"
            + (" → " + ", ".join(out[:6]) if out else "")
            for name, count, out in folders(files, found)
        ]
    )
    central = sorted(
        ((len(u), name) for name, u in found.users.items() if len(u) > 1),
        key=lambda row: (-row[0], row[1]),
    )
    if central:
        yield t("  Most used files")
        yield from (
            t("    {name} · used by {count}", name=name, count=count)
            for count, name in central[:8]
        )
    loops = cycles(found)
    yield (
        t(
            "  Routes {routes} · /map routes    Loops {loops} · /map cycles",
            routes=len(found.routes),
            loops=len(loops),
        )
    )
    if found.unread:
        yield t("  Could not read · ") + ", ".join(found.unread[:6])
    yield t("  /map FILE for its links · /map impact FILE or SYMBOL before a change")


def card(name, files, index, found):
    """Everything about one file."""
    yield t("  {name} · {count} lines", name=name, count=len(files[name].splitlines()))
    symbols = index.entries.get(name, (None, [], False))[1]
    defined = [(line, word) for kind, word, line in symbols if kind == "definition"]
    top = {
        line: word
        for line, word in defined
        if not files[name].splitlines()[line - 1][:1].isspace()
    }
    if top:
        yield t("  Defines")
        yield from _more([f"    {line} · {word}" for line, word in top.items()])
    for label, links in (
        (t("Uses"), found.links.get(name)),
        (t("Used by"), found.users.get(name)),
    ):
        yield f"  {label}" + ("" if links else t(" · no project files found"))
        if links:
            yield from _more([f"    {n}{_mark(links[n])}" for n in sorted(links)])
    if found.outside.get(name):
        yield t("  From outside · ") + ", ".join(sorted(found.outside[name])[:20])


def impact(target, files, index, found):
    """Separate what imports prove from what only shares a name."""
    if target in files:
        starts, uses = [target], {}
        yield t("  If you change {target}", target=target)
    else:
        rows = list(index.matches(target))
        starts = sorted({path for path, kind, *_ in rows if kind == "definition"})
        # A local variable with this name is not what someone asks about.
        top = [
            path
            for path, kind, _, line in rows
            if kind == "definition"
            and not files[path].splitlines()[line - 1][:1].isspace()
        ]
        starts = sorted(set(top)) or starts
        if not starts:
            raise ValueError("No file or symbol with that name. Try /files or /index.")
        uses = defaultdict(list)
        for path, kind, _, line in rows:
            if kind == "reference" and path not in starts:
                uses[path].append(line)
        yield t("  If you change {target}", target=target)
        yield t("  Defined in ") + ", ".join(starts)
        if len(starts) > 1:
            yield t("  Several files define it. The links below cover all of them.")
    near = reach(found, starts)
    direct = sorted(n for n, (steps, _) in near.items() if steps == 1)
    if uses:
        named = [n for n in sorted(uses) if n in near and near[n][0] == 1]
        yield t("  Imports the file and names it") + ("" if named else t(" · none"))
        yield from _more(
            [
                f"    {n}:{', '.join(map(str, uses[n][:5]))}{_mark(near[n][1])}"
                for n in named
            ]
        )
        direct = [n for n in direct if n not in named]
        stray = [n for n in sorted(uses) if n not in near]
        if stray:
            yield t("  Same name, no import found · may be unrelated")
            yield from _more([f"    {n}:{uses[n][0]} · guess" for n in stray])
    yield t("  Uses it directly") + ("" if direct else t(" · none found"))
    yield from _more([f"    {n}{_mark(near[n][1])}" for n in direct if not is_test(n)])
    far = sorted(
        (steps, n) for n, (steps, _) in near.items() if steps > 1 and not is_test(n)
    )
    if far:
        yield t("  Reached through other files")
        yield from _more(
            [f"    {n} · {steps} steps{_mark(near[n][1])}" for steps, n in far]
        )
    tests = sorted(n for n in near if is_test(n))
    yield t("  Tests that reach it") + ("" if tests else t(" · none found"))
    yield from _more([f"    {n}{_mark(near[n][1])}" for n in tests])
    yield t("  Dynamic imports and configuration can hide other uses.")


def route_lines(found):
    if not found.routes:
        yield t("  No routes recognized. Flask, FastAPI, Django, Express and Next.js.")
        return
    yield t(
        "  Routes · {routes} · read from the shape of the code",
        routes=len(found.routes),
    )
    order = sorted(found.routes, key=lambda row: (row[1], row[0]))
    yield from _more(
        [
            f"    {verb} {path} · {name}:{line}" + (f" · {handler}" if handler else "")
            for verb, path, name, line, handler in order
        ]
    )


def cycle_lines(found):
    groups = cycles(found)
    if not groups:
        yield t("  No loops. No file ends up needing itself.")
        return
    yield t("  Loops · {groups} · these files need each other", groups=len(groups))
    yield from _more(["    " + " ↔ ".join(group[:8]) for group in groups])


def browse(files, index, found):
    """Walk from file to file. Esc goes back one step."""
    trail = [""]
    while trail:
        name = trail[-1]
        if not name:
            title, rows = (
                t("Project map"),
                [
                    (n, f"{n} · uses {len(found.links.get(n, ()))}")
                    if not found.users.get(n)
                    else (
                        n,
                        t(
                            "{n} · uses {count} · used by {count2}",
                            n=n,
                            count=len(found.links.get(n, ())),
                            count2=len(found.users[n]),
                        ),
                    )
                    for n in sorted(files)
                ],
            )
        else:
            title, rows = name, [("", "Details")]
            for label, links in (("uses", found.links), (t("used by"), found.users)):
                here = links.get(name, {})
                rows += [(n, f"{label} {n}{_mark(here[n])}") for n in sorted(here)]
        chosen = picker.choose(
            title,
            rows,
            search=True,
            hint=t("Enter follow · type to filter · Esc back"),
        )
        if chosen is None:
            trail.pop()
        elif chosen[1]:
            trail.append(chosen[1])
        else:
            view.details(safe(card(name, files, index, found)))
            try:
                view.ask(t("  Enter to go back › "), pager=True)
            except KeyboardInterrupt:
                continue


def safe(lines):
    return (redact(clean(line)) for line in lines)


def command(session, arg):
    session.refresh()
    files, index = session.files, session.index
    if not files:
        raise ValueError("No supported files here. See /files.")
    found = build(files, index)
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not arg:
        view.details(safe(overview(files, found)))
        if view.current_composer():
            print(t("  /map browse to walk from file to file"))
    elif arg == "browse":
        if view.current_composer() is None:
            raise ValueError("Use /map FILE here. Browsing needs the full screen.")
        browse(files, index, found)
    elif arg == "routes":
        view.details(safe(route_lines(found)))
    elif arg == "cycles":
        view.details(safe(cycle_lines(found)))
    elif action == "impact" and value:
        view.details(safe(impact(value, files, index, found)))
    elif arg in files:
        view.details(safe(card(arg, files, index, found)))
    else:
        close = [n for n in files if n.endswith("/" + arg)]
        if len(close) == 1:
            view.details(safe(card(close[0], files, index, found)))
            return
        raise ValueError(USAGE + " Names are in /files.")
