"""Read public pages you approved. HTTPS only, no cookies and no private address.

The caller shows the exact address first. This module refuses anything else,
including a redirect to another site or a name that points inside your network.
"""

import http.client
import ipaddress
import re
import socket
import ssl
import time
import zlib
from contextlib import suppress
from urllib.parse import quote, urljoin, urlsplit

from continuum_code.knowledge import documents
from continuum_code.security import network
from continuum_code.workspace.workspace import clean, has_secret

AGENT = "PatchDawn-Research"
LIMIT, SECONDS, HOPS = 3_000_000, 15, 3
URL = re.compile(r"https?://[^\s<>\"'“”«»]+")


class WebError(ValueError):
    """One page failed. The rest of the research can continue."""

    def __init__(self, text, *, status=0, wait=0, down=False):
        super().__init__(text)
        self.status, self.wait, self.down = status, wait, down


def valid(url):
    """Return the parts of an address that is safe to show and open."""
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        port = 0
    if (
        parts.scheme != "https"
        or not parts.hostname
        or port not in (None, 443)
        or parts.username is not None
        or parts.password is not None
        or len(url) > 2000
        or not url.isascii()
        or not url.isprintable()
    ):
        raise WebError("Only plain public https addresses are supported.")
    if has_secret(url):
        raise WebError("This address looks like it carries a password or key.")
    return parts


def _public(address):
    ip = ipaddress.ip_address(address.partition("%")[0])
    if mapped := getattr(ip, "ipv4_mapped", None):
        ip = mapped
    return ip.is_global and not ip.is_multicast


def instance(url):
    """Check the address of a search server that the person runs or chose.

    It may be on this computer or a private network. Plain http is only for that.
    """
    parts = urlsplit(url)
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        port = 0
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or not port
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or len(url) > 300
        or not re.fullmatch(r"[\x21-\x7e]+", url)
        or has_secret(url)
    ):
        raise WebError("Write the address of the server, like http://127.0.0.1:8888.")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _connect(host, timeout, port=443, *, own=False, secure=True):
    """Resolve once and dial the checked number, so it cannot change later.

    `own` is a server the person configured. Without TLS it has to be private.
    """
    if network.active():
        raise network.OfflineError(network.OFF + "Nothing was sent.")
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)

    def allowed(address):
        public = _public(address)
        return (secure or not public) if own else public

    refused = (
        "Use https for a server outside your network."
        if own
        else "That name points to a private network. Not opened."
    )
    if not addresses or not all(allowed(a[4][0]) for a in addresses):
        raise WebError(refused)
    failure = None
    for family, kind, proto, _, address in addresses[:4]:
        plain = socket.socket(family, kind, proto)
        try:
            plain.settimeout(timeout)
            plain.connect(address)
            if not allowed(plain.getpeername()[0]):
                raise WebError(refused)
            if not secure:
                return plain
            return ssl.create_default_context().wrap_socket(plain, server_hostname=host)
        except OSError as exc:
            failure = exc
            plain.close()
        except BaseException:
            plain.close()
            raise
    raise failure


TYPES = {
    "text/html",
    "text/plain",
    "application/json",
    "application/atom+xml",
    "application/vnd.github.raw+json",
}


def _wait(value):
    """Seconds a server asks to wait, from its header."""
    return min(3600, int(value)) if value and value.isdigit() else 60


def _body(reply, first, deadline):
    """Read and unpack within one limit, so a small file cannot fill the memory."""
    packed = (reply.getheader("Content-Encoding") or "").lower() == "gzip"
    unpack = zlib.decompressobj(31) if packed else None
    data = bytearray()
    while chunk := reply.read1(65536):
        if unpack:
            chunk = unpack.decompress(chunk, LIMIT + 1 - len(data))
        data += chunk
        if len(data) > LIMIT:
            raise WebError(f"The page from {first} is too large.")
        if time.monotonic() > deadline:
            raise TimeoutError
    return bytes(data)


def fetch(url, *, headers=None, body=None, own="", seconds=SECONDS):
    """Return (content type, text). Redirects stay on the approved site.

    `own` is the address of a configured server. Only it may be private.
    """
    deadline = time.monotonic() + seconds
    if own and not url.startswith(own + "/"):
        raise WebError("That is not the server you configured.")
    first = urlsplit(url).hostname if own else valid(url).hostname
    try:
        for _ in range(HOPS + 1):
            parts = urlsplit(url) if own else valid(url)
            if parts.hostname not in (
                first,
                "www." + first,
                first.removeprefix("www."),
            ):
                raise WebError(
                    f"{first} sends to {clean(parts.hostname)}, which you did not "
                    "approve. Ask again with that address if you trust it."
                )
            secure = parts.scheme == "https"
            port = parts.port or (443 if secure else 80)
            conn = http.client.HTTPConnection(parts.hostname, port, timeout=seconds)
            # Keep the port out of the Host header when it is the usual one.
            conn.default_port = port if port in (80, 443) else 0
            conn.sock = _connect(
                parts.hostname, seconds, port, own=bool(own), secure=secure
            )
            try:
                route = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._")
                conn.request(
                    "POST" if body is not None else "GET",
                    route + ("?" + parts.query if parts.query else ""),
                    body,
                    {
                        "User-Agent": AGENT,
                        "Accept": "text/html, text/plain, application/json",
                        "Accept-Encoding": "gzip",
                        # A key is only for the exact site it belongs to.
                        **((headers or {}) if parts.hostname == first else {}),
                    },
                )
                reply = conn.getresponse()
                if reply.status in (301, 302, 303, 307, 308):
                    if own or body is not None:
                        raise WebError(f"{first} redirects. Not followed.")
                    url = urljoin(url, reply.getheader("Location", ""))
                    continue
                if reply.status != 200:
                    raise WebError(
                        f"{first} answered {reply.status}.",
                        status=reply.status,
                        wait=_wait(reply.getheader("Retry-After")),
                    )
                kind = reply.headers.get_content_type()
                if kind not in TYPES:
                    raise WebError(f"{first} sent {clean(kind)}, not a page of text.")
                data = _body(reply, first, deadline)
                charset = reply.headers.get_content_charset() or "utf-8"
                with suppress(LookupError):
                    return kind, data.decode(charset, "replace")
                return kind, data.decode("utf-8", "replace")
            finally:
                conn.close()
    except (OSError, http.client.HTTPException, zlib.error) as exc:
        reason = "took too long" if isinstance(exc, TimeoutError) else "did not answer"
        raise WebError(f"{first} {reason}.", down=True) from None
    raise WebError(f"{first} redirects too many times.")


_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?!\d)"
)
_META = re.compile(
    r"article:modified_time|dateModified|og:updated_time|last-modified|"
    r"article:published_time|datePublished|citation_publication_date|dc\.date|"
    r"\bpubdate\b",
    re.IGNORECASE,
)


def page_date(text):
    """The date a page declares about itself. Empty when it does not say."""
    for found in _META.finditer(text[:600_000]):
        # Look only inside the same tag, or in the value of the same JSON entry.
        after = text[found.end() : found.end() + 80].partition(">")[0]
        before = text[max(0, found.start() - 80) : found.start()].rpartition("<")[2]
        if date := _DATE.search(after) or _DATE.search(before):
            return date[0]
    return ""


def read_page(kind, text):
    """Return (title, date, sections) of a page that was already fetched."""
    if kind != "text/html":
        return "", "", [("start", text)]
    found = re.search(r"<title[^>]*>(.*?)</title>", text, re.DOTALL | re.IGNORECASE)
    title = documents.html_text(found[1]) if found else ""
    return " ".join(clean(title).split())[:160], page_date(text), documents.html(text)


def wiki_sections(text):
    parts = re.split(r"(?m)^==+ *(.+?) *==+ *$", text[:400_000])
    sections = [("introduction", parts[0])]
    sections += zip(parts[1::2], parts[2::2], strict=False)
    return [(place[:80], body.strip()) for place, body in sections if body.strip()]
