"""Where research can look. Each service has its own rules, so each has a reader.

A reader turns one search into documents with a title, address, date and author.
It never decides what is true. Addresses found inside a page are not followed.
"""

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field, replace
from urllib.parse import quote, urlencode, urlsplit
from xml.etree import ElementTree

from continuum_code.knowledge import library, web
from continuum_code.knowledge.documents import html, html_text
from continuum_code.knowledge.web_cache import PAGE
from continuum_code.workspace.workspace import clean

GITHUB, BRAVE, REDDIT_ID, REDDIT_SECRET = (
    "CONTINUUM_RESEARCH_GITHUB",
    "CONTINUUM_RESEARCH_BRAVE",
    "CONTINUUM_RESEARCH_REDDIT_ID",
    "CONTINUUM_RESEARCH_REDDIT_SECRET",
)


@dataclass
class Document:
    """One page, paper, question or thread, whatever service found it."""

    title: str
    url: str
    kind: str
    via: str
    date: str = ""
    author: str = ""
    sections: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    # Facts the service gives, used to rate it. Never guessed.
    good: int = 0
    bad: str = ""
    # Reads the full text later, only for the results that look useful.
    load: object = None
    brief: str = ""


@dataclass
class Search:
    """What one service is asked for."""

    words: str
    language: str = "en"
    product: str = ""
    question: str = ""
    count: int = 3
    server: str = ""


def _json(got):
    return json.loads(got[1])


def _day(value):
    """A date as the service wrote it, or nothing."""
    if isinstance(value, (int, float)) and value > 0:
        return time.strftime("%Y-%m-%d", time.gmtime(value))
    found = re.match(r"(?:19|20)\d\d(?:-\d\d){0,2}", str(value or ""))
    return found[0] if found else ""


def _line(value, size=160):
    return " ".join(clean(html_text(str(value or ""))).split())[:size]


# Encyclopedia and official documentation ---------------------------------------


def wikipedia(get, search):
    host = f"https://{search.language}.wikipedia.org/w/api.php?"
    base = {"action": "query", "format": "json", "formatversion": 2}
    found = _json(
        get(
            host
            + urlencode(
                {
                    **base,
                    "generator": "search",
                    "gsrsearch": search.words,
                    "gsrlimit": min(3, search.count),
                    "prop": "info|revisions|extracts",
                    "exintro": 1,
                    "explaintext": 1,
                    "exlimit": "max",
                    "inprop": "url",
                    "rvprop": "timestamp",
                }
            )
        )
    )
    pages = found.get("query", {}).get("pages", [])
    # One request brings every introduction. Only the best page is read whole, so a
    # few questions in a row do not make Wikipedia ask for a pause.
    for at, item in enumerate(sorted(pages, key=lambda p: p.get("index", 99))):
        intro = str(item.get("extract", "")).strip()
        values = {**base, "prop": "extracts", "explaintext": 1}
        address = host + urlencode({**values, "pageids": int(item["pageid"])})

        def load(address=address):
            page = _json(get(address, ttl=PAGE))["query"]["pages"][0]
            return web.wiki_sections(str(page.get("extract", "")))

        yield Document(
            _line(item["title"]),
            str(item["fullurl"]),
            "encyclopedia",
            "Wikipedia",
            _day(item.get("revisions", [{}])[0].get("timestamp")),
            brief=intro,
            sections=[("introduction", intro)] if at and intro else [],
            load=None if at and intro else load,
        )


_WEB = re.compile(
    r"\b(?:css|html|javascript|js|dom|browser|navegador|fetch|flexbox|canvas|svg|"
    r"web ?api|http|cors|cookies?|websocket|service worker|webassembly)\b",
    re.IGNORECASE,
)


def documentation(get, search):
    """Official pages for a language, a web standard or a named project."""
    text = f"{search.question} {search.words} {search.product}"
    if re.search(r"\bpython\b", text, re.IGNORECASE):
        named = [
            word
            for word in dict.fromkeys(re.findall(r"[a-z_][a-z_0-9]*", text.lower()))
            if word in sys.stdlib_module_names and not word.startswith("_")
        ]
        for word in named[:2]:
            address = f"https://docs.python.org/3/library/{word}.html"

            def load(address=address):
                return html(get(address, ttl=PAGE)[1])

            yield Document(
                f"{word} · Python documentation",
                address,
                "official documentation",
                "Python docs",
                notes=["current version"],
                load=load,
            )
    if _WEB.search(text):
        values = {"q": search.words, "locale": "en-US"}
        host = "https://developer.mozilla.org"
        found = _json(get(f"{host}/api/v1/search?{urlencode(values)}"))
        for item in found["documents"][:2]:
            address = host + str(item["mdn_url"])
            document = Document(
                _line(item["title"]),
                address,
                "official documentation",
                "MDN",
                brief=_line(item.get("summary"), 400),
            )

            def load(address=address, document=document):
                doc = _json(get(address + "/index.json", ttl=PAGE))["doc"]
                document.date = _day(doc.get("modified"))
                return [
                    (_line(part["value"].get("title") or "start", 80), text)
                    for part in doc["body"]
                    if part.get("type") == "prose"
                    and (text := html_text(part["value"].get("content") or ""))
                ]

            document.load = load
            yield document
    slug = re.sub(r"[^a-z0-9]+", "-", search.product.lower()).strip("-")
    if slug and slug not in ("python", "javascript", "css", "html"):
        values = {"q": f"project:{slug} {search.words}"}
        found = _json(
            get(f"https://readthedocs.org/api/v3/search/?{urlencode(values)}")
        )
        for item in found["results"][:3]:
            yield Document(
                f"{_line(item['title'])} · {slug}",
                str(item["domain"]) + str(item["path"]),
                "project documentation",
                "Read the Docs",
                sections=[
                    (_line(block.get("title") or "start", 80), str(block["content"]))
                    for block in item["blocks"]
                    if block.get("content")
                ],
                notes=["current version"],
            )


# Code and questions ------------------------------------------------------------


def github(get, search):
    headers = {"X-GitHub-Api-Version": "2022-11-28"}
    if token := os.environ.get(GITHUB):
        headers["Authorization"] = "Bearer " + token
    api = "https://api.github.com"
    words = f"{search.product} in:name" if search.product else search.words
    found = _json(
        get(
            f"{api}/search/repositories?{urlencode({'q': words, 'per_page': 2})}",
            headers=headers,
        )
    )
    for item in found["items"][:2]:
        name = str(item["full_name"])
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            continue

        def load(name=name):
            address = f"{api}/repos/{name}/readme"
            raw = {**headers, "Accept": "application/vnd.github.raw+json"}
            text = get(address, ttl=PAGE, headers=raw)[1]
            return _markdown(text)

        stars = int(item.get("stargazers_count") or 0)
        yield Document(
            name,
            str(item["html_url"]),
            "repository",
            "GitHub",
            _day(item.get("pushed_at")),
            author=name.partition("/")[0],
            notes=[f"{stars} stars"],
            bad="archived" if item.get("archived") else "",
            brief=_line(item.get("description"), 400),
            load=load,
        )
    words = f"{search.words} is:issue"
    found = _json(
        get(
            f"{api}/search/issues?{urlencode({'q': words, 'per_page': search.count})}",
            headers=headers,
        )
    )
    for item in found["items"]:
        if body := str(item.get("body") or ""):
            yield Document(
                _line(item["title"]),
                str(item["html_url"]),
                "issue report",
                "GitHub",
                _day(item.get("updated_at")),
                author=_line(item["user"]["login"]) if item.get("user") else "",
                sections=_markdown(body[:20_000]),
                notes=["open" if item.get("state") == "open" else "closed"],
            )


def _markdown(text):
    """Split at headings and drop pictures, badges and hidden comments."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    parts = re.split(r"(?m)^#{1,6}\s+(.+)$", text)
    sections = [("start", parts[0]), *zip(parts[1::2], parts[2::2], strict=False)]
    return [(_line(p, 80), html_text(b)) for p, b in sections if b.strip()]


def stackoverflow(get, search):
    api = "https://api.stackexchange.com/2.3"
    base = {"site": "stackoverflow", "filter": "withbody"}
    values = {
        **base,
        "q": search.words,
        "answers": 1,
        "sort": "relevance",
        "order": "desc",
        "pagesize": search.count,
    }
    found = _json(get(f"{api}/search/advanced?{urlencode(values)}"))["items"]
    if not found:
        return
    numbers = ";".join(str(int(item["question_id"])) for item in found)
    values = {**base, "sort": "votes", "order": "desc", "pagesize": 12}
    replies = _json(get(f"{api}/questions/{numbers}/answers?{urlencode(values)}"))
    for item in found:
        mine = [a for a in replies["items"] if a["question_id"] == item["question_id"]][
            :4
        ]
        if not mine:
            continue
        mine.sort(key=lambda a: (not a.get("is_accepted"), -a["score"]))
        sections = [
            (
                f"answer · {a['score']} votes" + " · accepted" * bool(a["is_accepted"]),
                html_text(a["body"]),
            )
            for a in mine
        ]
        best = max(a["score"] for a in mine)
        accepted = any(a["is_accepted"] for a in mine)
        yield Document(
            _line(item["title"]),
            str(item["link"]),
            "question and answers",
            "Stack Overflow",
            _day(max(a["last_activity_date"] for a in mine)),
            sections=sections,
            notes=[f"best answer {best} votes"] + ["accepted answer"] * accepted,
            good=int(best >= 10 or (accepted and best >= 3)),
        )


# Forums ------------------------------------------------------------------------


def hackernews(get, search):
    values = {"query": search.words, "tags": "comment", "hitsPerPage": 12}
    hits = _json(get(f"https://hn.algolia.com/api/v1/search?{urlencode(values)}"))
    stories = {}
    for hit in hits["hits"]:
        text = html_text(str(hit.get("comment_text") or ""))
        if len(text) > 80:
            stories.setdefault(int(hit["story_id"]), []).append((hit, text))
    for story, said in list(stories.items())[: search.count]:
        yield Document(
            _line(said[0][0].get("story_title") or "Discussion"),
            f"https://news.ycombinator.com/item?id={story}",
            "forum",
            "Hacker News",
            max(_day(hit.get("created_at")) for hit, _ in said),
            sections=[(f"comment by {_line(h['author'], 40)}", t) for h, t in said],
        )


FORUMS = {
    "python": "https://discuss.python.org",
    "rust": "https://users.rust-lang.org",
    "swift": "https://forums.swift.org",
    "docker": "https://forums.docker.com",
    "kubernetes": "https://discuss.kubernetes.io",
    "nix": "https://discourse.nixos.org",
}


def discourse(get, search):
    """Any forum that uses Discourse. Many technical and hobby forums do."""
    host = search.server
    own = {"own": host} if not host.startswith("https://") else {}
    found = _json(get(f"{host}/search.json?{urlencode({'q': search.words})}", **own))
    for topic in (found.get("topics") or [])[: min(3, search.count)]:
        number = int(topic["id"])

        def load(number=number):
            page = _json(get(f"{host}/t/{number}.json", ttl=PAGE, **own))
            return [
                (
                    f"post by {_line(p['username'], 40)}"
                    + " · accepted" * bool(p.get("accepted_answer")),
                    html_text(p["cooked"]),
                )
                for p in page["post_stream"]["posts"][:20]
            ]

        yield Document(
            _line(topic["title"]),
            f"{host}/t/{number}",
            "forum",
            urlsplit(host).hostname,
            _day(topic.get("last_posted_at")),
            notes=["accepted answer"] * bool(topic.get("has_accepted_answer")),
            load=load,
        )


def reddit(get, search):
    """Reddit closed its search to programs without an approved account."""
    name, secret = os.environ.get(REDDIT_ID), os.environ.get(REDDIT_SECRET)
    if not name or not secret:
        raise web.WebError(f"Reddit needs {REDDIT_ID} and {REDDIT_SECRET}.")
    from base64 import b64encode

    basic = b64encode(f"{name}:{secret}".encode()).decode()
    token = _json(
        get(
            "https://www.reddit.com/api/v1/access_token",
            body="grant_type=client_credentials",
            # A key must never reach the cache.
            keep=False,
            headers={
                "Authorization": "Basic " + basic,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    )["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    values = {"q": search.words, "limit": search.count, "type": "link", "raw_json": 1}
    found = _json(
        get(f"https://oauth.reddit.com/search?{urlencode(values)}", headers=headers)
    )
    for child in found["data"]["children"]:
        post = child["data"]
        number = str(post["id"])
        if not re.fullmatch(r"[a-z0-9]{1,12}", number):
            continue

        def load(number=number, post=post):
            address = f"https://oauth.reddit.com/comments/{number}?limit=10&raw_json=1"
            replies = _json(get(address, ttl=PAGE, headers=headers))[1]
            said = [c["data"] for c in replies["data"]["children"] if c["kind"] == "t1"]
            return [("post", str(post.get("selftext") or post["title"]))] + [
                (f"comment by {_line(c['author'], 40)}", str(c["body"])) for c in said
            ]

        yield Document(
            _line(post["title"]),
            f"https://www.reddit.com/comments/{number}",
            "forum",
            "Reddit",
            _day(post.get("created_utc")),
            author=_line(post.get("author"), 40),
            load=load,
        )


# Papers ------------------------------------------------------------------------


def openalex(get, search):
    values = {"search": search.words, "per-page": search.count}
    found = _json(get(f"https://api.openalex.org/works?{urlencode(values)}"))
    for item in found["results"]:
        index = item.get("abstract_inverted_index") or {}
        placed = sorted((at, word) for word, places in index.items() for at in places)
        place = item.get("primary_location") or {}
        journal = (place.get("source") or {}).get("display_name") or ""
        cited = int(item.get("cited_by_count") or 0)
        preprint = item.get("type") == "preprint"
        yield Document(
            _line(item.get("title")),
            str(item.get("doi") or item["id"]),
            "preprint" if preprint else "scientific paper",
            "OpenAlex",
            _day(item.get("publication_date")),
            author=_line(
                ((item.get("authorships") or [{}])[0].get("author") or {}).get(
                    "display_name"
                )
            ),
            sections=[("abstract", " ".join(word for _, word in placed))],
            notes=[_line(journal, 60)] * bool(journal) + [f"cited {cited} times"],
            good=int(cited >= 50),
            bad="retracted" if item.get("is_retracted") else "",
        )


def europepmc(get, search):
    values = {
        "query": search.words,
        "format": "json",
        "resultType": "core",
        "pageSize": search.count,
    }
    host = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
    for item in _json(get(host + urlencode(values)))["resultList"]["result"]:
        kinds = [
            str(k).lower() for k in (item.get("pubTypeList") or {}).get("pubType", [])
        ]
        study = next(
            (
                name
                for name in (
                    "meta-analysis",
                    "systematic review",
                    "randomized controlled trial",
                    "review",
                    "case reports",
                )
                if any(name in k for k in kinds)
            ),
            "",
        )
        journal = ((item.get("journalInfo") or {}).get("journal") or {}).get("title")
        cited = int(item.get("citedByCount") or 0)
        address = (
            "https://doi.org/" + quote(str(item["doi"]), safe="/().;-_:")
            if item.get("doi")
            else f"https://europepmc.org/article/{item['source']}/{item['id']}"
        )
        yield Document(
            _line(item.get("title")),
            address,
            "preprint" if item.get("source") == "PPR" else "scientific paper",
            "Europe PMC",
            _day(item.get("firstPublicationDate")),
            author=_line(str(item.get("authorString") or "").partition(",")[0], 60),
            sections=[("abstract", html_text(str(item.get("abstractText") or "")))],
            notes=[n for n in (study, _line(journal, 60), f"cited {cited} times") if n],
            good=int(study in ("meta-analysis", "systematic review") or cited >= 50),
            bad="retracted" if any("retracted" in k for k in kinds) else "",
        )


def arxiv(get, search):
    terms = [w for w in re.findall(r"[\w-]+", search.words) if len(w) > 1][:5]
    values = {
        "search_query": " AND ".join(f"all:{term}" for term in terms),
        "max_results": search.count,
        "sortBy": "relevance",
    }
    text = get(f"https://export.arxiv.org/api/query?{urlencode(values)}")[1]
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise web.WebError("arXiv sent an unexpected answer.")
    try:
        feed = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        raise web.WebError("arXiv sent an unexpected answer.") from None
    atom = "{http://www.w3.org/2005/Atom}"
    for entry in feed.iter(atom + "entry"):
        address = (entry.findtext(atom + "id") or "").replace("http://", "https://", 1)
        if not re.fullmatch(r"https://arxiv\.org/abs/[\w./-]+", address):
            continue
        yield Document(
            _line(entry.findtext(atom + "title")),
            re.sub(r"v\d+$", "", address),
            "preprint",
            "arXiv",
            _day(entry.findtext(atom + "updated")),
            author=_line(entry.findtext(f"{atom}author/{atom}name"), 60),
            sections=[("abstract", entry.findtext(atom + "summary") or "")],
            notes=["not peer reviewed"],
        )


# The open web ------------------------------------------------------------------

_OFFICIAL = re.compile(
    r"(?:^|\.)(?:docs\.python\.org|developer\.mozilla\.org|doc\.rust-lang\.org|"
    r"go\.dev|nodejs\.org|kubernetes\.io|docs\.docker\.com|docs\.github\.com|"
    r"learn\.microsoft\.com|developer\.apple\.com|developer\.android\.com|"
    r"postgresql\.org|sqlite\.org|git-scm\.com|w3\.org|ietf\.org|rfc-editor\.org)$"
)
_PUBLIC = re.compile(
    r"(?:^|\.)(?:gov|mil|europa\.eu|who\.int|un\.org|nasa\.gov|"
    r"gov\.[a-z]{2}|gob\.[a-z]{2}|gouv\.fr|gc\.ca|admin\.ch)$"
)
_SCHOOL = re.compile(r"(?:^|\.)(?:edu|edu\.[a-z]{2}|ac\.[a-z]{2})$")
_FORUM = re.compile(
    r"(?:^|\.)(?:reddit\.com|quora\.com|news\.ycombinator\.com|lobste\.rs)$"
    r"|^(?:forums?|community|discuss|discourse|foros?)\."
)


def classify(url):
    """What the address itself proves. Everything else is just a web page."""
    host = urlsplit(url).hostname or ""
    if host.endswith(".wikipedia.org"):
        return "encyclopedia"
    if _OFFICIAL.search(host):
        return "official documentation"
    if _PUBLIC.search(host):
        return "public institution"
    if _SCHOOL.search(host):
        return "university page"
    if re.search(r"(?:^|\.)(?:stackoverflow|stackexchange)\.com$", host):
        return "question and answers"
    if host == "arxiv.org":
        return "preprint"
    return "forum" if _FORUM.search(host) else "web page"


def _found(get, via, items):
    """Turn search results into pages to open. The summary is only a fallback."""
    for title, url, brief, date in items:
        try:
            web.valid(url)
        except web.WebError:
            continue
        document = Document(
            _line(title) or urlsplit(url).hostname,
            url,
            classify(url),
            via,
            _day(date),
            brief=_line(brief, 600),
        )

        def load(url=url, document=document):
            title, date, sections = web.read_page(*get(url, ttl=PAGE))
            document.title = title or document.title
            document.date = date or document.date
            return sections

        document.load = load
        yield document


def searxng(get, search):
    values = {"q": search.words, "format": "json", "safesearch": 1}
    try:
        found = _json(
            get(f"{search.server}/search?{urlencode(values)}", own=search.server)
        )
    except web.WebError as exc:
        if exc.status == 403:
            raise web.WebError(
                "SearXNG refused. Add json to search.formats in its settings.yml."
            ) from None
        raise
    except json.JSONDecodeError:
        raise web.WebError("That address does not answer like SearXNG.") from None
    yield from _found(
        get,
        "SearXNG",
        [
            (r.get("title"), str(r["url"]), r.get("content"), r.get("publishedDate"))
            for r in found["results"][: search.count * 2]
        ],
    )


def marginalia(get, search):
    words = quote(search.words, safe="")
    found = _json(
        get(f"https://api.marginalia.nu/public/search/{words}?count={search.count * 2}")
    )
    yield from _found(
        get,
        "Marginalia",
        [
            (r.get("title"), str(r["url"]), r.get("description"), "")
            for r in found["results"]
        ],
    )


def brave(get, search):
    key = os.environ.get(BRAVE)
    if not key:
        raise web.WebError(f"Brave needs {BRAVE}.")
    values = {"q": search.words, "count": search.count * 2}
    found = _json(
        get(
            f"https://api.search.brave.com/res/v1/web/search?{urlencode(values)}",
            headers={"X-Subscription-Token": key, "Accept": "application/json"},
        )
    )
    yield from _found(
        get,
        "Brave",
        [
            (r.get("title"), str(r["url"]), r.get("description"), r.get("page_age"))
            for r in found.get("web", {}).get("results", [])
        ],
    )


# Choice ------------------------------------------------------------------------


@dataclass(frozen=True)
class Service:
    read: object
    host: str
    about: str
    # Most of these places are written in English.
    english: bool = True
    needs: tuple = ()
    # Repeat with fewer words until there are this many times the results.
    broad: int = 1


SERVICES = {
    "wikipedia": Service(wikipedia, "wikipedia.org", "encyclopedia", False),
    "docs": Service(
        documentation,
        "docs.python.org, developer.mozilla.org, readthedocs.org",
        "official documentation",
    ),
    "stackoverflow": Service(
        stackoverflow, "api.stackexchange.com", "programming questions", broad=2
    ),
    "github": Service(github, "api.github.com", "repositories and issues"),
    "openalex": Service(openalex, "api.openalex.org", "papers of every field"),
    "europepmc": Service(europepmc, "www.ebi.ac.uk", "medicine and biology papers"),
    "arxiv": Service(arxiv, "export.arxiv.org", "preprints"),
    "hackernews": Service(hackernews, "hn.algolia.com", "technology discussions"),
    "forums": Service(discourse, "", "specialized Discourse forums"),
    "reddit": Service(
        reddit,
        "www.reddit.com, oauth.reddit.com",
        "discussions, with your own Reddit app",
        needs=(REDDIT_ID, REDDIT_SECRET),
    ),
    "marginalia": Service(marginalia, "api.marginalia.nu", "free web search"),
    "searxng": Service(searxng, "", "web search on your own server", False),
    "brave": Service(
        brave, "api.search.brave.com", "web search with a key", False, (BRAVE,)
    ),
}
WEB = ("searxng", "brave", "marginalia")
# The best places first. A quick search uses only the first ones.
TOPICS = {
    "programming": "docs stackoverflow github web forums hackernews",
    "software": "docs web github hackernews reddit forums wikipedia",
    "health": "europepmc openalex web wikipedia",
    "science": "openalex wikipedia arxiv europepmc web",
    "computing": "arxiv openalex wikipedia github web hackernews",
    "opinions": "reddit hackernews forums web",
    "news": "web hackernews wikipedia reddit",
    "general": "wikipedia web openalex reddit",
}
_SIGNS = {
    "health": r"salud|enfermedad\w*|m[eé]dic\w+|s[ií]ntoma\w*|vacuna\w*|dieta|health|"
    r"disease\w*|symptom\w*|vaccine\w*|medicine|vitamin\w*|clinical|cancer|c[aá]ncer",
    "programming": r"python|javascript|typescript|rust|swift|java|c\+\+|css|html|sql\w*|"
    r"api|bug|error|regex|git|docker|kubernetes|c[oó]digo|code|programar|funci[oó]n|"
    r"compil\w+|framework|librer[ií]a|npm|pip|async\w*|linux",
    "opinions": r"opin\w+|recomiend\w+|recommend\w*|experiencia\w*|experience\w*|"
    r"merece la pena|vale la pena|worth it|mejor opci[oó]n",
    "news": r"noticias?|news|hoy|today|esta semana|this week|[uú]ltim[oa]s?|latest",
}


# "What is X" is answered by an encyclopedia, even when X is a program.
BASIC = re.compile(
    r"\b(?:qu[eé] (?:es|son|significa)|para qu[eé] sirven?|qui[eé]n (?:es|fue)|"
    r"what (?:is|are|does \S+ mean)|who (?:is|was))\b",
    re.IGNORECASE,
)


def topics(question, guessed):
    """Clear words in the question come before the guess of the model."""
    seen = [
        name
        for name, signs in _SIGNS.items()
        if re.search(rf"\b(?:{signs})\b", question, re.IGNORECASE)
    ]
    found = (seen or [g for g in guessed if g in TOPICS])[:2] or ["general"]
    if BASIC.search(question) and "general" not in found:
        return ["general", found[0]]
    return found


def choose(names, settings, limit):
    """Pick services for these topics from the ones that can work now."""
    lists = [TOPICS[name].split() for name in names]
    order = []
    # Take turns, so a second topic is not left without a place.
    for at in range(max(map(len, lists))):
        order += [row[at] for row in lists if at < len(row)]
    picked = []
    for name in dict.fromkeys(order):
        found = next(iter(settings.web()), None) if name == "web" else name
        if found and found not in picked and settings.ready(found):
            picked.append(found)
    return picked[:limit]


class Settings:
    """What this profile turned off or added. Keys stay in the environment."""

    def __init__(self, store):
        self.store = store
        rows = store.db.execute(
            "SELECT name,url,enabled FROM research_sources WHERE scope=?",
            (store.profile,),
        ).fetchall()
        self.off = {r["name"] for r in rows if not r["enabled"]}
        self.server = next((r["url"] for r in rows if r["name"] == "searxng"), "")
        self.forums = [r["url"] for r in rows if r["name"].startswith("forum ")]

    def missing(self, name):
        """What a service lacks to work. Empty when it is ready."""
        if name == "searxng" and not self.server:
            return "/research sources searxng http://127.0.0.1:8888"
        lacks = [v for v in SERVICES[name].needs if not os.environ.get(v)]
        return " and ".join(lacks)

    def ready(self, name):
        return name not in self.off and not self.missing(name)

    def web(self):
        return [name for name in WEB if self.ready(name)]

    def places(self, question):
        """The forums for this question, yours first."""
        words = set(re.findall(r"\w+", question.lower()))
        known = [url for word, url in FORUMS.items() if word in words]
        return list(dict.fromkeys([*self.forums, *known]))[:3]

    def save(self, name, *, url="", enabled=True):
        with self.store.db as db:
            db.execute(
                "INSERT OR REPLACE INTO research_sources VALUES(?,?,?,?)",
                (self.store.profile, name, url, int(enabled)),
            )

    def forget(self, name):
        with self.store.db as db:
            return db.execute(
                "DELETE FROM research_sources WHERE scope=? AND name=?",
                (self.store.profile, name),
            ).rowcount


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research_sources(
        scope TEXT NOT NULL, name TEXT NOT NULL, url TEXT NOT NULL,
        enabled INTEGER NOT NULL, PRIMARY KEY(scope,name))""")


def jobs(names, searches, settings, get):
    """Return [(service, host, words, call)] for the searches of one round.

    `searches` is a list of (own words, English words, product, question).
    """
    result, seen = [], set()
    for name in names:
        service = SERVICES[name]
        for own, english, product, question, language, count in searches:
            words = english if service.english else own
            hosts = [service.host]
            if name == "forums":
                hosts = settings.places(f"{question} {english}")
            elif name == "searxng":
                hosts = [settings.server]
            for host in hosts:
                key = (name, host, library.plain(words))
                if key in seen or not words:
                    continue
                seen.add(key)
                search = Search(words, language, product, question, count, host)
                shown = urlsplit(host).netloc or host
                if name == "wikipedia":
                    shown = f"{language}.wikipedia.org"
                elif name == "docs":
                    # Only the places this question leads to.
                    shown = ", ".join(_docs_hosts(search))
                    if not shown:
                        continue

                def call(service=service, search=search):
                    found = list(service.read(get, search))
                    # Many services want every word. The first ones matter most.
                    words = search.words.split()
                    while len(found) < search.count * service.broad and len(words) > 2:
                        words.pop()
                        fewer = replace(search, words=" ".join(words))
                        known = {d.url for d in found}
                        more = service.read(get, fewer)
                        found += [d for d in more if d.url not in known]
                    return found

                result.append((name, shown, words, call))
    return result


def _docs_hosts(search):
    """Dry run of the documentation reader, without any connection."""
    hosts = []

    def get(url, **_):
        hosts.append(urlsplit(url).hostname)
        return "", '{"documents":[],"results":[]}'

    for document in documentation(get, search):
        hosts.append(urlsplit(document.url).hostname)
    return dict.fromkeys(hosts)
