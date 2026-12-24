"""Read public pages you approved. HTTPS only, no cookies and no private address.

The caller shows the exact address first. This module refuses anything else,
including a redirect to another site or a name that points inside your network.
"""

import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from contextlib import suppress
from urllib.parse import quote, urlencode, urljoin, urlsplit

from continuum_code.knowledge import documents
from continuum_code.security import network
from continuum_code.workspace.workspace import clean, has_secret

AGENT = "PatchDawn-Research"
LIMIT, SECONDS, HOPS = 3_000_000, 15, 3
URL = re.compile(r"https?://[^\s<>\"'“”«»]+")


class WebError(ValueError):
    """One page failed. The rest of the research can continue."""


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


def _connect(host, timeout):
    """Resolve once and dial the checked number, so it cannot change later."""
    if network.active():
        raise network.OfflineError(network.OFF + "Nothing was sent.")
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or not all(_public(a[4][0]) for a in addresses):
        raise WebError("That name points to a private network. Not opened.")
    failure = None
    for family, kind, proto, _, address in addresses[:4]:
        plain = socket.socket(family, kind, proto)
        try:
            plain.settimeout(timeout)
            plain.connect(address)
            if not _public(plain.getpeername()[0]):
                raise WebError("That name points to a private network. Not opened.")
            return ssl.create_default_context().wrap_socket(plain, server_hostname=host)
        except OSError as exc:
            failure = exc
            plain.close()
        except BaseException:
            plain.close()
            raise
    raise failure


def fetch(url):
    """Return (content type, text). Redirects stay on the approved site."""
    deadline = time.monotonic() + SECONDS
    first = valid(url).hostname
    try:
        for _ in range(HOPS + 1):
            parts = valid(url)
            if parts.hostname not in (
                first,
                "www." + first,
                first.removeprefix("www."),
            ):
                raise WebError(
                    f"{first} sends to {clean(parts.hostname)}, which you did not "
                    "approve. Ask again with that address if you trust it."
                )
            conn = http.client.HTTPSConnection(parts.hostname, timeout=SECONDS)
            conn.sock = _connect(parts.hostname, SECONDS)
            try:
                route = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._")
                conn.request(
                    "GET",
                    route + ("?" + parts.query if parts.query else ""),
                    headers={
                        "User-Agent": AGENT,
                        "Accept": "text/html, text/plain, application/json",
                    },
                )
                reply = conn.getresponse()
                if reply.status in (301, 302, 303, 307, 308):
                    url = urljoin(url, reply.getheader("Location", ""))
                    continue
                if reply.status != 200:
                    raise WebError(f"{first} answered {reply.status}.")
                kind = reply.headers.get_content_type()
                if kind not in ("text/html", "text/plain", "application/json"):
                    raise WebError(f"{first} sent {clean(kind)}, not a page of text.")
                data = bytearray()
                while chunk := reply.read1(65536):
                    data += chunk
                    if len(data) > LIMIT:
                        raise WebError(f"The page from {first} is too large.")
                    if time.monotonic() > deadline:
                        raise TimeoutError
                charset = reply.headers.get_content_charset() or "utf-8"
                with suppress(LookupError):
                    return kind, data.decode(charset, "replace")
                return kind, data.decode("utf-8", "replace")
            finally:
                conn.close()
    except (OSError, http.client.HTTPException) as exc:
        reason = "took too long" if isinstance(exc, TimeoutError) else "did not answer"
        raise WebError(f"{first} {reason}.") from None
    raise WebError(f"{first} redirects too many times.")


def page(url):
    """Return (title, sections) of one approved page."""
    kind, text = fetch(url)
    if kind == "text/html":
        found = re.search(r"<title[^>]*>(.*?)</title>", text, re.DOTALL | re.IGNORECASE)
        title = documents.html_text(found[1]) if found else ""
        sections = documents.html(text)
    else:
        title, sections = "", [("start", text)]
    return " ".join(clean(title).split())[:120] or urlsplit(url).hostname, sections


def wiki_url(language, query):
    """The exact address of one Wikipedia search, which carries only the query."""
    values = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": 2,
        "prop": "info",
        "inprop": "url",
    }
    return f"https://{language}.wikipedia.org/w/api.php?{urlencode(values)}"


def wikipedia(language, query):
    """Return [(title, url, sections)] for the two best articles."""
    host = f"https://{language}.wikipedia.org/w/api.php?"
    try:
        found = json.loads(fetch(wiki_url(language, query))[1])
        pages = found.get("query", {}).get("pages", [])
        pages.sort(key=lambda p: p.get("index", 99))
        results = []
        for item in pages[:2]:
            values = {
                "action": "query",
                "format": "json",
                "formatversion": 2,
                "prop": "extracts",
                "explaintext": 1,
                "pageids": int(item["pageid"]),
            }
            text = json.loads(fetch(host + urlencode(values))[1])["query"]["pages"][0]
            sections = _wiki_sections(str(text.get("extract", "")))
            results.append(
                (clean(str(item["title"]))[:120], str(item["fullurl"]), sections)
            )
        return results
    except WebError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise WebError("Wikipedia sent an unexpected answer.") from None


def _wiki_sections(text):
    parts = re.split(r"(?m)^==+ *(.+?) *==+ *$", text[:400_000])
    sections = [("introduction", parts[0])]
    sections += zip(parts[1::2], parts[2::2], strict=False)
    return [(place[:80], body.strip()) for place, body in sections if body.strip()]
