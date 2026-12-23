"""Resolve local stylesheet and script references for newly proposed pages."""

import posixpath
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from continuum_code.workspace.workspace import PROTECTED, safe_name


class Links(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.files = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            url = attrs.get("src")
        elif tag == "link" and "stylesheet" in (attrs.get("rel") or "").lower().split():
            url = attrs.get("href")
        else:
            return
        if not url:
            return
        href = urlsplit(url)
        if href.scheme or href.netloc or not href.path:
            return
        name = posixpath.normpath(
            posixpath.join(posixpath.dirname(self.page), unquote(href.path))
        )
        if (
            not safe_name(name)
            or PROTECTED.search(name)
            or not name.lower().endswith((".js", ".mjs", ".css"))
        ):
            raise ValueError(
                "Unsupported web reference. Use relative paths inside the project."
            )
        self.files.add(name)


def missing_assets(pages, files):
    missing = set()
    for path, html in pages.items():
        parser = Links(path)
        parser.feed(html)
        parser.close()
        missing.update(parser.files - files.keys())
    return sorted(missing)


def split_page(task, edits):
    """Extract only plain, single inline style/script blocks when separation is explicit."""
    if len(edits) != 1 or not re.search(
        r"\b(?:(?:three|tres|3) (?:archivos|files)|archivos (?:por )?separados|separate files)\b",
        task,
        re.IGNORECASE,
    ):
        return
    edit = edits[0]
    if edit["before"] or not edit["file"].lower().endswith(".html"):
        return
    html = edit["after"]
    found = []
    for tag, name, link in (
        ("style", "styles.css", '<link rel="stylesheet" href="styles.css">'),
        ("script", "game.js", '<script src="game.js"></script>'),
    ):
        matches = list(
            re.finditer(rf"<{tag}\s*>(.*?)</{tag}\s*>", html, re.IGNORECASE | re.DOTALL)
        )
        if len(matches) != 1 or not matches[0][1].strip():
            return
        match = matches[0]
        found.append(
            {
                "file": posixpath.join(posixpath.dirname(edit["file"]), name),
                "before": "",
                "after": match[1].strip() + "\n",
            }
        )
        html = html[: match.start()] + link + html[match.end() :]
    edit["after"] = html
    edits.extend(found)
    return True


def normalize_links(task, edits, files):
    """Repair a project-relative URL pasted into a new sibling page."""
    changed = False
    for edit in edits:
        page = edit["file"]
        folder = posixpath.dirname(page)
        if edit["before"] or not folder or not page.lower().endswith(".html"):
            continue
        body = edit["after"]
        links = Links(page)
        links.feed(body)
        links.close()
        for name in links.files:
            # Keep real nested files and explicit nested requests.
            if (
                name in files
                or name in task
                or not name.startswith(folder + "/" + folder + "/")
            ):
                continue
            url = name[len(folder) + 1 :]
            relative = posixpath.relpath(url, folder)
            if (
                "/" in relative
                or url in files
                and url not in [e["file"] for e in edits]
            ):
                continue
            pattern = (
                r"""(<(?:script|link)\b[^>]*?\s(?:href|src)\s*=\s*["'])(?:\./)?"""
                + re.escape(url)
                + r"""(?=["'?#])"""
            )
            body = re.sub(
                pattern, lambda m, dest=relative: m[1] + dest, body, flags=re.IGNORECASE
            )
        if body != edit["after"]:
            edit["after"] = body
            changed = True
    return changed
