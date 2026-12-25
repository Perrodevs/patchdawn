"""Read the text of one document you chose. Nothing is run, sent or changed.

Every piece of text keeps the place it came from, so an answer can point to it.
PDF files are read by the system in a sandbox with no connections, no writing
and no other file of yours.
"""

import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from continuum_code.core import desktop
from continuum_code.security import sandbox
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import SENSITIVE, clean

KINDS = {
    "pdf": "PDF",
    "docx": "Word",
    "pptx": "Slides",
    "md": "Markdown",
    "markdown": "Markdown",
    "txt": "Text",
    "html": "Web page",
    "htm": "Web page",
    "srt": "Transcript",
    "vtt": "Transcript",
}
MAX_FILE, MAX_TEXT, MAX_XML = 60_000_000, 3_000_000, 80_000_000
SUPPORTED = "PDF, Word, slides, Markdown, text, saved web pages, SRT and VTT"
READ_PDF = """
ObjC.import('PDFKit');
function run(argv) {
  const doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(argv[0]));
  if (!doc || doc.isNil()) return JSON.stringify({error: 'open'});
  if (doc.isLocked) return JSON.stringify({error: 'locked'});
  const pages = [];
  let size = 0;
  for (let i = 0; i < doc.pageCount && size < 3000000; i++) {
    const text = ObjC.unwrap(doc.pageAtIndex(i).string) || '';
    size += text.length;
    pages.push(text);
  }
  return JSON.stringify({pages: pages, count: Number(doc.pageCount)});
}
"""


def load(path):
    """Return (kind, title, sections, note). A section is (place, text)."""
    path = Path(os.path.expanduser(str(path)))
    if not path.is_absolute():
        raise ValueError(
            t("Write the full path, or use /library add to choose a file.")
        )
    kind = KINDS.get(path.suffix[1:].lower())
    if not kind:
        raise ValueError(
            t(
                "This kind of file is not supported. Use {supported}.",
                supported=t(SUPPORTED),
            )
        )
    if SENSITIVE.search(path.name):
        raise ValueError(
            t("This name looks like a file of passwords or keys. Not read.")
        )
    try:
        path = path.resolve(strict=True)
        info = path.stat()
    except OSError:
        raise ValueError(t("File not found or not readable.")) from None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(t("Choose a file, not a folder."))
    if info.st_size > MAX_FILE:
        raise ValueError(t("This file is larger than 60 MB. Split it first."))
    note = ""
    try:
        if kind == "PDF":
            sections, note = _pdf(path)
        elif kind == "Word":
            sections = _docx(path)
        elif kind == "Slides":
            sections = _pptx(path)
        else:
            text = _decoded(path.read_bytes())
            if kind == "Web page":
                sections = html(text)
            elif kind == "Transcript":
                sections = _transcript(text)
            else:
                sections = _plain(text, headings=kind == "Markdown")
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RecursionError):
        raise ValueError(
            t("This document is damaged or not what its name says.")
        ) from None
    except OSError:
        raise ValueError(t("The document could not be read.")) from None
    kept, size = [], 0
    for place, text in sections:
        text = clean(text.replace("\r\n", "\n").replace("\x0c", "\n")).strip()
        if not text:
            continue
        if size + len(text) > MAX_TEXT:
            note = "Only the first 3 million letters were read."
            break
        size += len(text)
        kept.append((clean(place)[:120], text))
    if not kept:
        hint = t(" It may be scanned. Reading images is not supported.") * (
            kind == "PDF"
        )
        raise ValueError(t("This document has no readable text.") + hint)
    return kind, clean(path.stem)[:120], kept, note


def _decoded(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        if b"\0" in data:
            raise ValueError(t("This file is not text.")) from None
        return data.decode("cp1252", "replace")


def _pdf(path):
    if desktop.MAC:
        # The reader may open this file and the system, but nothing else of yours.
        profile = (
            "(version 1)(allow default)(deny network*)(deny file-write*)"
            f"(deny file-read-data (subpath {json.dumps(str(Path.home()))}))"
            f"(allow file-read-data (literal {json.dumps(str(path), ensure_ascii=False)}))"
            + sandbox.PRIVATE_PROCESSES
        )
        args = ["/usr/bin/osascript", "-l", "JavaScript", "-e", READ_PDF, str(path)]
        command, env = sandbox.wrap(profile, args, {"LANG": "en_US.UTF-8"})
    else:
        tool = shutil.which("pdftotext", path="/usr/bin:/usr/local/bin")
        if not tool:
            raise ValueError(t("Install poppler-utils to read PDF files."))
        if found := sandbox.problem():
            raise ValueError(t("PDF files need isolation. ") + found)
        args = [tool, "-enc", "UTF-8", "-layout", str(path), "-"]
        command, env = sandbox.wrap("", args, {"LANG": "C.UTF-8"}, read=[path])
    try:
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(t("This PDF took too long to read. Split it first.")) from None
    text = done.stdout.decode("utf-8", "replace")
    if desktop.MAC:
        try:
            result = json.loads(text)
        except ValueError:
            raise ValueError(t("The system could not read this PDF.")) from None
        if result.get("error") == "locked":
            raise ValueError(t("This PDF has a password. Save a copy without it."))
        if "pages" not in result:
            raise ValueError(t("This PDF is damaged or not a PDF."))
        pages, count = result["pages"], result["count"]
    else:
        if done.returncode:
            raise ValueError(t("This PDF is damaged or has a password."))
        pages = text.split("\f")[:-1] or [text]
        count = len(pages)
    empty = sum(not page.strip() for page in pages)
    note = f"{empty} of {count} pages have no text, only images." if empty else ""
    if count > len(pages):
        note = f"Only the first {len(pages)} of {count} pages were read."
    return [(f"page {n}", page) for n, page in enumerate(pages, 1)], note


def _parts(path, wanted):
    """Read chosen XML files of an Office document within fixed limits."""
    found, total = {}, 0
    with zipfile.ZipFile(path) as box:
        for info in box.infolist():
            if not wanted(info.filename):
                continue
            total += info.file_size
            if total > MAX_XML or info.flag_bits & 1:
                raise ValueError(t("This document is too large or has a password."))
            with box.open(info) as part:
                data = part.read(info.file_size + 1)
            # Office never declares entities. A file that does may be an attack.
            if (
                len(data) > info.file_size
                or b"<!DOCTYPE" in data
                or b"<!ENTITY" in data
            ):
                raise ValueError(t("This document has unsafe content. Not read."))
            found[info.filename] = ElementTree.fromstring(data)
    return found


def _name(node):
    return node.tag.rpartition("}")[2]


def _attribute(node, name):
    return next((v for k, v in node.attrib.items() if k.rpartition("}")[2] == name), "")


def _paragraph(node):
    out = []
    for item in node.iter():
        kind = _name(item)
        if kind == "t":
            out.append(item.text or "")
        elif kind in ("tab", "br", "cr"):
            out.append(" ")
    return "".join(out).strip()


def _docx(path):
    tree = _parts(path, lambda name: name == "word/document.xml")["word/document.xml"]
    sections, heading, lines, number = [], "", [], 0

    def flush():
        if lines:
            place = heading or "start"
            sections.append(
                (f"{place} · paragraph {number - len(lines) + 1}", lines[:])
            )
            lines.clear()

    for node in tree.iter():
        if _name(node) != "p" or not (text := _paragraph(node)):
            continue
        style = next(
            (_attribute(s, "val") for s in node.iter() if _name(s) == "pStyle"), ""
        )
        if re.match(r"(?:heading|t[ií]tulo|title|encabezado)", style, re.IGNORECASE):
            flush()
            heading = text[:80]
        number += 1
        lines.append(text)
        if len(lines) == 12:
            flush()
    flush()
    return [(place, "\n\n".join(text)) for place, text in sections]


def _pptx(path):
    parts = _parts(
        path,
        lambda name: re.fullmatch(
            r"ppt/(?:presentation\.xml|_rels/presentation\.xml\.rels"
            r"|slides/slide\d+\.xml)",
            name,
        ),
    )
    links = {
        _attribute(node, "Id"): posixpath.normpath(
            posixpath.join("ppt", _attribute(node, "Target").lstrip("/"))
        )
        for node in parts["ppt/_rels/presentation.xml.rels"]
    }
    # The order on screen is in the presentation, not in the file names.
    order = [
        links.get(value)
        for node in parts["ppt/presentation.xml"].iter()
        if _name(node) == "sldId"
        for key, value in node.attrib.items()
        if key.endswith("}id")
    ]
    sections = []
    for number, name in enumerate(order, 1):
        if name in parts:
            text = [_paragraph(p) for p in parts[name].iter() if _name(p) == "p"]
            sections.append((f"slide {number}", "\n\n".join(filter(None, text))))
    return sections


def _unseen(attrs):
    """Text a person cannot see is a common place for orders to an AI."""
    style = re.sub(r"\s", "", (attrs.get("style") or "").lower())
    return (
        "hidden" in attrs
        or attrs.get("aria-hidden") == "true"
        or re.search(
            r"display:none|visibility:hidden|opacity:0(?:;|$)|font-size:0(?![.\d])",
            style,
        )
        is not None
    )


class _Page(HTMLParser):
    VOID = frozenset(("br", "hr", "img", "input", "link", "meta", "wbr", "source"))
    SKIP = frozenset(("script", "style", "noscript", "template", "svg", "head", "nav"))
    BLOCK = frozenset(
        [
            "p",
            "div",
            "li",
            "tr",
            "br",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "section",
            "article",
            "blockquote",
            "pre",
            "td",
            "th",
            "dt",
            "dd",
            "figcaption",
            "header",
            "footer",
            "ul",
            "ol",
            "table",
        ]
    )

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections, self.parts, self.heading = [], [], "start"
        self.hidden, self.title = [], None

    def flush(self):
        text = "".join(self.parts)
        text = re.sub(r"[ \t\r\f\v]+", " ", text)
        self.sections.append((self.heading, re.sub(r"\s*\n\s*", "\n\n", text).strip()))
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            # Count equal tags, so the first inner end does not reveal the rest.
            if tag == self.hidden[-1] and tag != "p":
                self.hidden.append(tag)
        elif tag in self.SKIP or (tag not in self.VOID and _unseen(dict(attrs))):
            self.hidden.append(tag)
        else:
            if re.fullmatch(r"h[1-6]", tag):
                self.flush()
                self.title = []
            if tag in self.BLOCK:
                self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            # An unclosed inner tag must not hide the rest of the page.
            if tag == self.hidden[-1]:
                self.hidden.pop()
            elif tag in self.hidden:
                del self.hidden[self.hidden.index(tag) :]
            return
        if self.title is not None and re.fullmatch(r"h[1-6]", tag):
            self.heading = " ".join("".join(self.title).split())[:80] or self.heading
            self.title = None
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            if self.title is not None:
                self.title.append(data)
            self.parts.append(data.replace("\n", " "))


def html(text):
    page = _Page()
    page.feed(text)
    page.close()
    page.flush()
    return page.sections


def html_text(text):
    """The visible words of a small piece of HTML."""
    return " ".join(body for _, body in html(text))


def _transcript(text):
    """Join short captions, keeping the time of the first one."""
    sections, start, lines = [], "", []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        rows = block.strip().split("\n")
        at = next((i for i, row in enumerate(rows) if "-->" in row), None)
        if at is None:
            continue
        said = re.sub(r"<[^>]*>", "", " ".join(rows[at + 1 :])).strip()
        # Automatic captions repeat the previous line.
        if not said or (lines and said == lines[-1]):
            continue
        start = start or re.split(r"[.,]", rows[at].partition("-->")[0].strip())[0]
        lines.append(said)
        if sum(map(len, lines)) > 700:
            sections.append((start, " ".join(lines)))
            start, lines = "", []
    if lines:
        sections.append((start, " ".join(lines)))
    return sections


def _plain(text, *, headings):
    sections, heading, lines, start, fenced = [], "", [], 1, False

    def flush():
        if any(line.strip() for line in lines):
            place = f"line {start}" + (f" · {heading}" if heading else "")
            sections.append((place, "\n".join(lines)))

    for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        fenced ^= headings and line.lstrip().startswith("```")
        title = headings and not fenced and re.match(r"#{1,6}\s+(.+)", line)
        size = sum(map(len, lines))
        if title or (size > 700 and not line.strip()) or size > 4000:
            flush()
            lines, start = [], number
        if title:
            heading = title[1].strip(" #")[:80]
        if not lines and not line.strip():
            start = number + 1
            continue
        lines.append(line)
    flush()
    return sections
