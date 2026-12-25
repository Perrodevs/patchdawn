"""PatchDawn Research Engine. Search several places and compare what they say.

The model proposes searches, statements and comparisons. This program chooses
the places, asks before sending anything, checks every quote, and decides from
independent sources what may be called checked.
"""

import json
import re
import time
from dataclasses import dataclass

from continuum_code.knowledge import answers, evidence, library, sources, web, web_cache
from continuum_code.models.providers import STRING, ask, obj
from continuum_code.security import network
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, has_secret, redact

USAGE = "Try /research Why is the sky blue? or /help research."
ASK = "  What do you want to know? Enter to go back › "
PER_DOCUMENT = 3
# Who agrees, who denies it, and who says that it depends.
SIDES = {"supports": "support", "contradicts": "against", "limits": "limits"}


@dataclass(frozen=True)
class Mode:
    parts: int
    places: int
    results: int
    # Pages opened after a search, and the most requests of the whole run.
    pages: int
    requests: int
    passages: int
    checks: int


MODES = {
    "quick": Mode(1, 4, 2, 6, 30, 8, 3),
    "deep": Mode(3, 6, 3, 16, 70, 10, 4),
    "verify": Mode(1, 5, 2, 6, 45, 8, 0),
}
PLAN = (
    "Prepare searches for a research question. Split it into at most {parts} smaller "
    "questions that help answer it, and ask only about what it mentions. For each one "
    "give 2 to 4 search words in the language of the question in search, the most "
    "important first, and the same words in English in english. Start with the "
    "name of the subject, as the title of an encyclopedia article. Use names of things, "
    "not general words such as purpose, definition, safety or information. Do not add "
    "names or dates of your own. In product "
    "write the name of the software project the question is about, exactly as written "
    "there, or leave it empty. In topics choose one or two subjects. computing is only "
    "for research about computers, and general is for everyday knowledge. Reply with JSON."
)
KINDS = (
    " In type write fact for how something is or works, which can be tested or looked "
    "up, no matter who says it. Write opinion only for a taste, a preference or a "
    "personal recommendation. Write hypothesis only for something that the passage "
    "itself presents as not proven."
)


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research(
        id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL,
        question TEXT NOT NULL, created REAL NOT NULL, report TEXT NOT NULL)""")
    sources.ensure_tables(db)
    web_cache.ensure_tables(db)


# Plan -------------------------------------------------------------------------


@dataclass
class Plan:
    parts: list
    topics: list
    product: str


# Words that a model adds to a search and that lead away from the main page.
_VAGUE = frozenset(
    [
        "definition",
        "definicion",
        "concept",
        "concepto",
        "meaning",
        "significado",
        "purpose",
        "proposito",
        "explanation",
        "explicacion",
        "function",
        "funcion",
        "functional",
        "overview",
        "introduction",
    ]
)


def _words(text, question, size=5):
    """Search words without symbols, repeats, or a date the person never wrote."""
    asked, words = library.plain(question), {}
    for word in re.findall(r"[\w+#.-]*\w[+#]*", clean(text)):
        plain = library.plain(word)
        invented = answers.numbers(word) - answers.numbers(question)
        if not invented and (plain not in _VAGUE or plain in asked):
            words.setdefault(plain, word)
    return " ".join(list(words.values())[:size])[:100]


def _subject(question):
    """What a short "what is X" asks about, in the words of the person."""
    left = sources.BASIC.sub(" ", question)
    if left == question:
        return ""
    words = _words(left, question, 9).split()
    while words and library.plain(words[0]) in library.COMMON:
        words.pop(0)
    return " ".join(words) if len(words) <= 5 else ""


def plan(session, question, count):
    result = ask(
        session.model,
        [
            {"role": "system", "content": PLAN.replace("{parts}", str(count))},
            {
                "role": "user",
                "content": f"{redact(question)}\n\nWrite the questions in "
                f"{answers.language(question)}.",
            },
        ],
        shape=obj(
            parts={
                "type": "array",
                "minItems": 1,
                "maxItems": count,
                "items": obj(question=STRING, search=STRING, english=STRING),
            },
            product=STRING,
            topics={
                "type": "array",
                "minItems": 1,
                "maxItems": 2,
                "items": {**STRING, "enum": list(sources.TOPICS)},
            },
        ),
        output_limit=700,
    )
    parts, seen = [], set()
    for item in result["parts"]:
        text = " ".join(clean(item["question"]).split())[:200]
        own, english = (_words(item[k], question) for k in ("search", "english"))
        own = own or " ".join(library.words(question)[:5])
        if text and own and library.plain(own) not in seen:
            seen.add(library.plain(own))
            parts.append((text, own, english or own))
    product = " ".join(clean(result["product"]).split())[:40]
    if not product or library.plain(product) not in library.plain(question):
        # A project that the question does not name would be an invention.
        product = ""
    if not parts:
        words = " ".join(library.words(question)[:5])
        parts = [(question, words, words)]
    if subject := _subject(question):
        same = answers.language(question) == "English"
        parts[0] = (question, subject, subject if same else parts[0][2])
    # The question itself comes first, so a bad split cannot lose the subject.
    parts[0] = (question, *parts[0][1:])
    return Plan(parts, sources.topics(question, result["topics"]), product)


# Permission and reading ---------------------------------------------------------


def _permission(jobs, urls, pages, requests, yes):
    """Show the exact words and places. Without a yes nothing is sent."""
    print(t("  PatchDawn wants to search the web for"))
    grouped = {}
    for _, host, words, _ in jobs:
        grouped.setdefault(words, []).append(host)
    for words, hosts in grouped.items():
        print(f"    {words}")
        print(t("      in {hosts}", hosts=", ".join(dict.fromkeys(hosts))))
    if any(name == "searxng" for name, *_ in jobs):
        print(t("  Your SearXNG server passes the words to its search engines."))
    for url in urls:
        print(f"    {url}")
    print(
        t(
            "  Only those words are sent, or fewer of them. Up to {pages} result pages are opened, {requests} requests at most.",
            pages=pages,
            requests=requests,
        )
    )
    print(t("  Those sites see your internet address, as in any visit."))
    return yes(t("Search the web? No uses only your documents."))


def _prepare(document):
    """Remove text aimed at the AI. A page that has it loses its credibility."""
    kept, tricked = [], False
    for place, text in document.sections:
        text, trick = answers.without_orders(clean(text))
        tricked |= trick
        if text:
            kept.append((answers.without_orders(clean(place))[0][:80], text))
    document.sections = kept
    title, trick = answers.without_orders(clean(document.title))
    document.title = title or "Untitled"
    if tricked or trick:
        document.bad = "contained text aimed at an AI, removed"
    return document


def _share(text, wanted):
    have = set(library.words(text))
    return max((len(have & set(w)) / max(1, len(set(w))) for w in wanted), default=0)


def read(requests, jobs, urls, wanted, pages):
    """Search everywhere, then open the most promising pages. Return documents."""
    notes = []

    def given(url):
        title, date, sections = web.read_page(*requests.get(url, ttl=web_cache.PAGE))
        kind = sources.classify(url)
        return sources.Document(
            title or url, url, kind, "your link", date, "", sections
        )

    with view.working(t("Searching")):
        results = requests.map(
            [job[3] for job in jobs] + [lambda url=url: given(url) for url in urls]
        )
    lists = []
    for index, found in enumerate(results):
        if isinstance(found, web.WebError):
            notes.append(str(found))
        elif index >= len(jobs):
            lists.insert(0, [found])
        else:
            lists.append(found)
    # Take turns between services. The first result of each one comes first.
    mixed, seen = [], set()
    for at in range(max(map(len, lists), default=0)):
        row = [found[at] for found in lists if at < len(found)]
        row.sort(key=lambda d: -_share(f"{d.title} {d.brief}", wanted))
        for document in row:
            key = document.url.lower().rstrip("/").split("://")[-1]
            if key not in seen:
                seen.add(key)
                mixed.append(document)
    waiting = [d for d in mixed if d.load][:pages]
    with view.working(t("Reading pages")):
        loaded = requests.map([d.load for d in waiting])
    for document, sections in zip(waiting, loaded, strict=True):
        if isinstance(sections, web.WebError):
            notes.append(str(sections))
            if document.brief:
                document.sections = [("summary", document.brief)]
                document.notes.append("only its summary was read")
        else:
            document.sections = sections
    ready = [_prepare(d) for d in mixed if any(t.strip() for _, t in d.sections)]
    return ready, list(dict.fromkeys(notes))


def _own(session, question, known):
    """Documents of the library that match, added once."""
    titles = {d.title: d for d in known if not d.url}
    for row in answers.gather(session, question):
        document = titles.get(row["title"])
        if document is None:
            document = sources.Document(
                row["title"], "", "your document", "your library"
            )
            titles[row["title"]] = document
            known.append(document)
        if (row["place"], row["text"]) not in document.sections:
            document.sections.append((row["place"], row["text"]))
    return known


def passages(documents, wanted, limit, *, skip=()):
    """The best pieces, taking turns so one long page does not fill the space.

    Return [(document index, place, text)].
    """
    rows, asked = [], {word for words in wanted for word in words}
    for index, document in enumerate(documents):
        if index in skip:
            continue
        # A page named like the subject comes before one about a special case of it.
        name = set(library.words(document.title))
        named = len(name & asked) / len(name) if name else 0
        scored = []
        for at, (place, text) in enumerate(document.sections):
            for piece in library.pieces(text):
                share = _share(f"{piece} {place} {document.title}", wanted)
                inside = _share(piece, wanted)
                if inside:
                    # What something is comes in the first lines.
                    first = named * (at == 0) * (document.kind == "encyclopedia")
                    scored.append((share + inside + first, place, piece))
        scored.sort(key=lambda s: -s[0])
        rows.append((index, scored[:PER_DOCUMENT], named))
    order = {"high": 0.3, "yours": 0.3, "medium": 0.15}

    def value(row):
        level = evidence.rate(documents[row[0]])[0]
        return row[1][0][0] + order.get(level, 0) + row[2] / 2 if row[1] else 0

    rows.sort(key=lambda row: -value(row))
    chosen = []
    for turn in range(PER_DOCUMENT):
        for index, scored, _ in rows:
            if turn < len(scored) and scored[turn][0] >= 0.5:
                chosen.append((index, *scored[turn][1:]))
    return chosen[:limit]


# Reports ----------------------------------------------------------------------


class Report:
    """Collect statements about the documents of one run and compare them."""

    def __init__(self, session, mode, question):
        self.session, self.mode, self.question = session, mode, question
        self.language = answers.language(question)
        self.documents, self.statements = [], []
        self.missing, self.notes, self.dropped = [], [], 0
        self.topics, self.places, self.aside = [], [], 0
        self.closest = []

    def weigh(self):
        """Rate every document again, since new ones can change who is related."""
        groups, self.related = evidence.independence(self.documents)
        self.rows = []
        for document, group in zip(self.documents, groups, strict=True):
            level, why = evidence.rate(document)
            self.rows.append({"level": level, "why": why, "group": group})

    def label(self, index):
        document = self.documents[index]
        return redact(f"{document.title} · {document.kind}")

    def answer(self, question, wanted, limit):
        """Add the statements that answer one question, each with a real quote."""
        found = passages(self.documents, wanted, limit)
        if not found:
            self.missing.append(f"No evidence · {question}")
            return
        kinds = {**STRING, "enum": ["fact", "opinion", "hypothesis"]}
        claims, dropped, missing = answers.grounded(
            self.session,
            question,
            [(f"{self.label(i)} · {place}", text) for i, place, text in found],
            guide=KINDS,
            extra={"type": kinds},
        )
        self.dropped += dropped
        added = False
        for text, at, quote, kind in claims:
            index, place, context = found[at]
            added = True
            same = any(
                text == s["text"] or (quote == s["quote"] and index == s["source"])
                for s in self.statements
            )
            if not same:
                self.statements.append(
                    {
                        "text": text,
                        "kind": evidence.nature(kind, quote),
                        "source": index,
                        "quote": quote,
                        "place": place,
                        "context": context[:2400],
                        "wanted": wanted,
                        "support": [],
                        "against": [],
                        "limits": [],
                    }
                )
        if not added:
            self.missing.append(f"No evidence · {question}")
        elif missing and question == self.question:
            self.missing.append(missing)

    def nearest(self, wanted, limit=3):
        """Without an answer, show what the best sources say in their own words."""
        for index, place, text in passages(self.documents, wanted, 12):
            if len(self.closest) == limit:
                return
            if any(index == c["source"] for c in self.closest):
                continue
            scored = [
                (_share(s, wanted), -at, s)
                for at, s in enumerate(answers.sentences(redact(text)))
                if len(s) >= 40
            ]
            if scored and max(scored)[0] >= 0.5:
                quote = max(scored)[2]
                self.closest.append({"source": index, "place": place, "quote": quote})

    def compare(self, statement, limit=4):
        """Look for the same or the opposite in sources of another origin."""
        skip = set()
        if statement["source"] is not None:
            mine = self.rows[statement["source"]]["group"]
            skip = {i for i, row in enumerate(self.rows) if row["group"] == mine}
        skip |= {i for i, *_ in statement.get("read", ())}
        # The quote finds sources in its language, the statement in the other.
        wanted = [
            *statement["wanted"],
            *(w for t in ("quote", "text") if (w := library.words(statement[t]))),
        ]
        found = passages(self.documents, wanted, 24, skip=skip)
        # Two parts of a page together. One alone can tell a myth without denying it.
        chosen = {}
        for index, place, text in found:
            if index in chosen:
                before, first = chosen[index]
                if len(first) + len(text) < 2200:
                    chosen[index] = before, f"{first}\n\n{text}"
            elif len(chosen) < limit:
                chosen[index] = place, text
        chosen = [(index, *row) for index, row in chosen.items()]
        statement.setdefault("read", []).extend(chosen)
        for start in range(0, len(chosen), 4):
            batch = chosen[start : start + 4]
            try:
                verdicts = evidence.judge(
                    self.session,
                    statement["text"],
                    [(self.label(i), text) for i, _, text in batch],
                    self.language,
                )
            except ValueError as exc:
                self.notes.append(f"One comparison failed. {exc}")
                continue
            for at, verdict, quote, why in verdicts:
                index, place, context = batch[at]
                side = SIDES[verdict]
                statement[side].append(
                    {
                        "source": index,
                        "quote": quote,
                        "place": place,
                        "why": why,
                        "context": context[:2400],
                    }
                )

    def settle(self, statement):
        support = [s["source"] for s in statement["support"]]
        if statement["source"] is not None:
            support.append(statement["source"])
        against = [s["source"] for s in statement["against"]]
        statement["state"] = evidence.state(
            statement["kind"], support, against, self.rows
        )
        return statement["state"]

    def finish(self, requests):
        """Plain data with only the sources that are used, in order of use."""
        order, wanted = [], []
        for statement in self.statements:
            self.settle(statement)
            wanted += statement["wanted"]
            cited = [statement["source"]] * (statement["source"] is not None)
            for side in SIDES.values():
                cited += [s["source"] for s in statement[side]]
            order += [i for i in cited if i not in order]
        order += [c["source"] for c in self.closest if c["source"] not in order]
        numbers = {index: n for n, index in enumerate(order)}
        used = []
        for index in order:
            document, row = self.documents[index], self.rows[index]
            text = " ".join(t for _, t in document.sections)
            used.append(
                {
                    "title": document.title,
                    "url": document.url,
                    "kind": document.kind,
                    "via": document.via,
                    "date": document.date,
                    "author": document.author,
                    "level": row["level"],
                    "why": row["why"],
                    "group": row["group"],
                    "covers": _coverage(text, wanted),
                }
            )
        statements = []
        for item in self.statements:
            item = {k: v for k, v in item.items() if k not in ("wanted", "read")}
            if item["source"] is not None:
                item["source"] = numbers[item["source"]]
            for side in SIDES.values():
                item[side] = [{**s, "source": numbers[s["source"]]} for s in item[side]]
            statements.append(item)
        related = [
            (numbers[a], numbers[b], why)
            for a, b, why in self.related
            if a in numbers and b in numbers
        ]
        return {
            "version": 2,
            "mode": self.mode,
            "question": self.question,
            "statements": statements,
            "sources": used,
            "related": related,
            "read": len(self.documents),
            "closest": [{**c, "source": numbers[c["source"]]} for c in self.closest],
            "missing": list(dict.fromkeys(self.missing)),
            "notes": list(dict.fromkeys(self.notes)),
            "dropped": self.dropped,
            "aside": self.aside,
            "topics": self.topics,
            "places": self.places,
            "sent": requests.sent,
            "saved": requests.saved,
            "model": self.session.model.name,
            "date": time.strftime("%Y-%m-%d"),
        }


def _coverage(text, wanted):
    """The best count of search words found, as (found, all)."""
    have = set(library.words(text))
    pairs = [(len(have & set(w)), len(set(w))) for w in wanted if w]
    return max(pairs, key=lambda p: p[0] / p[1], default=(0, 0))


def _wanted(own, english, question):
    lists = [library.words(own), library.words(english), library.words(question)]
    return [w for w in lists if w]


class Declined(ValueError):
    """The web was not allowed and there are no documents to use instead."""


def _second(session, report, planned, requests, settings, names, yes):
    """In a deep search, look again for facts that only one web source gives."""
    lonely = [
        s
        for s in report.statements
        if report.settle(s) == "single" and report.documents[s["source"]].url
    ][:2]
    # Only words of public pages are used, never words of your documents.
    searches = []
    for statement in lonely:
        # The subject comes from the question, the detail from the quote.
        subject = planned.parts[0][2].split()[:2]
        known = {library.plain(w) for w in subject}
        detail = [
            w
            for w in dict.fromkeys(re.findall(r"[\w+#-]+", statement["quote"]))
            if library.words(w) and library.plain(w) not in known
        ]
        longest = sorted(detail, key=len, reverse=True)[:3]
        words = " ".join([*subject, *(w for w in detail if w in longest)])
        code = "es" if answers.language(statement["quote"]) == "Spanish" else "en"
        if words and not has_secret(words):
            searches.append((words, words, "", statement["text"], code, 2))
    if not searches or requests.sent >= requests.limit:
        return
    names = [n for n in names if n not in ("docs", "github")][:3]
    jobs = sources.jobs(names, searches, settings, requests.get)
    if not jobs:
        return
    print(
        t(
            "\n  {count} facts have a single source. Another search could check them.",
            count=len(searches),
        )
    )
    pages = min(6, requests.limit - requests.sent)
    if not _permission(jobs, [], pages, requests.limit - requests.sent, yes):
        return
    wanted = [w for s in searches for w in [library.words(s[0])]]
    found, notes = read(requests, jobs, [], wanted, pages)
    known = {d.url for d in report.documents}
    fresh = [d for d in found if d.url not in known]
    report.documents += fresh
    report.notes += notes
    report.weigh()
    if fresh:
        with view.working(t("Checking again")):
            for statement in lonely:
                report.compare(statement, 3)


def _jobs(planned, names, size, language, settings, get):
    """The searches of one plan. Words that look like a secret are left out."""
    searches = [
        (own, english, planned.product, asked, language, size.results)
        for asked, own, english in planned.parts
        if not has_secret(f"{own} {english} {planned.product}")
    ]
    found = sources.jobs(names, searches, settings, get)
    if language != "en" and "wikipedia" in names and searches:
        # The larger Wikipedia often covers what the local one does not.
        _, english, _, asked, _, count = searches[0]
        other = [(english, english, "", asked, "en", count)]
        found += sources.jobs(["wikipedia"], other, settings, get)
    return found


def run(session, mode, text, only, yes):
    """Do one research and return its report as plain data."""
    size, settings = MODES[mode], sources.Settings(session.store)
    urls = list(dict.fromkeys(u.rstrip(".,;:)]}") for u in web.URL.findall(text)))
    for url in urls:
        web.valid(url)
    if len(urls) > 5:
        raise ValueError(t("Use up to 5 addresses."))
    question = " ".join(web.URL.sub("", text).split())
    if not library.words(question):
        raise ValueError(t("Write what you want to know, besides the address."))
    if mode == "verify":
        claims = [c.strip(" .") for c in question.split(";") if library.words(c)]
        if len(claims) > 3:
            raise ValueError(t("Verify up to 3 statements, separated by a semicolon."))
    else:
        claims = [question]
    with view.working(t("Planning")):
        plans = [plan(session, claim, size.parts) for claim in claims]
    report = Report(session, mode, question)
    report.topics = list(dict.fromkeys(t for p in plans for t in p.topics))
    names = [only or sources.choose(p.topics, settings, size.places) for p in plans]
    if mode == "deep" and len(plans[0].parts) > 1:
        print(t("  To answer that, it will look into"))
        for number, (asked, *_) in enumerate(plans[0].parts, 1):
            print(f"    {number}. {redact(asked)}")
    with web_cache.Requests(session.store, size.requests) as requests:
        jobs, allowed, code = [], False, "es" if report.language == "Spanish" else "en"
        if network.active():
            print(t("  Offline mode is on. Only your library is used."))
        else:
            for planned, chosen in zip(plans, names, strict=True):
                jobs += _jobs(planned, chosen, size, code, settings, requests.get)
            if jobs or urls:
                pages = min(size.pages * len(claims), 16)
                allowed = _permission(jobs, urls, pages, size.requests, yes)
        have = any(row["used"] for row in library.shelf(session.store))
        if not allowed and not have:
            raise Declined(
                t("There is nothing to read. /library add, or accept the search.")
            )
        wanted = [
            words
            for p in plans
            for asked, own, english in p.parts
            for words in _wanted(own, english, asked)
        ]
        if allowed:
            report.places = list(dict.fromkeys(job[0] for job in jobs))
            report.documents, report.notes = read(requests, jobs, urls, wanted, pages)
        if have:
            for claim in claims:
                _own(session, claim, report.documents)
        for document in report.documents:
            if document.bad and "AI" in document.bad:
                print(
                    t(
                        "  Text aimed at the AI was left out · {name}",
                        name=redact(document.title),
                    )
                )
        report.weigh()
        if mode == "verify":
            _verify(report, plans, claims, size)
        else:
            _explore(report, plans[0], size)
            if mode == "deep" and allowed:
                _second(session, report, plans[0], requests, settings, names[0], yes)
        return report.finish(requests)


def _explore(report, planned, size):
    for asked, own, english in planned.parts:
        with view.working(t("Reading")):
            report.answer(asked, _wanted(own, english, asked), size.passages)
    if report.statements:
        texts = [s["text"] for s in report.statements]
        texts = evidence.in_language(report.session, texts, report.language)
        for statement, text in zip(report.statements, texts, strict=True):
            statement["text"] = text
    if not report.statements:
        report.nearest([w for _, o, e in planned.parts for w in _wanted(o, e, "")])
    # The first statements answer the main question, so they are checked first.
    facts = [s for s in report.statements if s["kind"] == "fact"][: size.checks]
    for number, statement in enumerate(facts, 1):
        with view.working(
            t("Comparing {number}/{total}", number=number, total=len(facts))
        ):
            report.compare(statement)


def _verify(report, plans, claims, size):
    for planned, claim in zip(plans, claims, strict=True):
        _, own, english = planned.parts[0]
        statement = {
            "text": claim,
            "kind": "fact",
            "source": None,
            "quote": "",
            "place": "",
            "context": "",
            "wanted": _wanted(own, english, claim),
            "support": [],
            "against": [],
            "limits": [],
        }
        report.statements.append(statement)
        with view.working(t("Verifying")):
            report.compare(statement, size.passages)


# What a person reads ------------------------------------------------------------

GROUPS = (
    ("checked", "Checked · independent sources agree"),
    ("disputed", "Sources disagree"),
    ("weak", "Repeated, but only by weak sources"),
    ("single", "Found in one source · not checked"),
    ("opinion", "Opinions · not facts"),
    ("hypothesis", "Hypotheses · not proven"),
)
VERDICTS = {
    "checked": "Supported by {s} independent sources",
    "weak": "Supported only by weak sources · not enough to confirm",
    "single": "Only one source supports it · not enough to confirm",
    "disputed": "Sources disagree",
    "contradicted": "Contradicted by {a} independent sources",
    "one against": "One source contradicts it · not enough to settle",
    "weak against": "Contradicted only by weak sources · not enough to settle",
    "unknown": "Not enough evidence · nothing found that supports or denies it",
}


SHOWN = (("support", "For"), ("against", "Against"), ("limits", "It depends"))


def _voices(report, items):
    return len({report["sources"][s["source"]]["group"] for s in items})


def _marks(statement):
    cited = [statement["source"]] * (statement["source"] is not None)
    cited += [s["source"] for s in statement["support"]]
    return "".join(f"[{i + 1}]" for i in dict.fromkeys(cited))


def lines(report):
    """The report in the order a person reads it, with what is not known."""
    if "version" not in report:
        yield from _first_version(report)
        return
    statements = report["statements"]
    if report["mode"] == "verify":
        for item in statements:
            verdict = t(
                VERDICTS[item["state"]],
                s=_voices(report, item["support"]),
                a=_voices(report, item["against"]),
            )
            yield f"  {item['text']}"
            yield f"  → {verdict}"
            for side, name in SHOWN:
                for s in item[side]:
                    yield f"    {t(name)} [{s['source'] + 1}] “{s['quote']}”"
                    if s["why"]:
                        yield f"      {s['why']}"
            yield ""
    else:
        yield f"  {report['question']}"
        for state, title in GROUPS:
            chosen = [s for s in statements if s["state"] == state]
            if state == "disputed":
                chosen += [s for s in statements if s["state"] == "one against"]
            if chosen:
                yield f"\n  {t(title)}"
            for item in chosen:
                yield f"  · {item['text']} {_marks(item)}"
                for side, name in SHOWN[1:]:
                    for s in item[side]:
                        yield f"      {t(name)} [{s['source'] + 1}] “{s['quote']}”"
                        yield f"      {s['why']}"
        if statements and not any(s["state"] == "checked" for s in statements):
            yield t("\n  Not enough evidence to confirm any statement.")
        yield ""
    if report["missing"]:
        yield t("  What is still missing")
        yield from (f"  · {gap}" for gap in report["missing"])
        yield ""
    if not statements:
        yield t(
            "  Not enough evidence. Nothing answered the question with a real quote."
        )
        for s in report.get("closest", ()):
            yield t(
                "  Closest text [{number}] {place} · “{quote}”",
                number=s["source"] + 1,
                place=s["place"],
                quote=s["quote"],
            )
    yield from _sources(report)
    voices = {}
    for a, b, why in report["related"]:
        members, reasons = voices.setdefault(
            report["sources"][a]["group"], (set(), set())
        )
        members.update((a + 1, b + 1))
        reasons.add(why)
    for members, reasons in voices.values():
        marks = " ".join(f"[{n}]" for n in sorted(members))
        yield t(
            "  {marks} count as one voice · {reasons}",
            marks=marks,
            reasons=", ".join(sorted(reasons)),
        )
    if report["dropped"]:
        yield t(
            "  {count} statements left out, not said by their source",
            count=report["dropped"],
        )
    if report["aside"]:
        yield t(
            "  {count} statements left out, about something else", count=report["aside"]
        )
    yield from (t("  Not read · {note}", note=note) for note in report["notes"])
    if report["topics"]:
        yield t("  Topic · {topics}", topics=", ".join(report["topics"]))
    yield (
        t(
            "  Read {read} documents · {sent} requests · {saved} from the local cache",
            read=report["read"],
            sent=report["sent"],
            saved=report["saved"],
        )
    )
    yield t(
        "  Written by {model}. Quotes were checked. It can still misread them.",
        model=report["model"],
    )
    if any(s["state"] == "checked" for s in statements):
        yield t("  Checked means that sources agree, not that it is proven.")


# One short note after each statement says how far to trust it.
NOTES = {
    "checked": "confirmed by independent sources",
    "disputed": "sources disagree",
    "one against": "one source denies it",
    "weak": "only weak sources",
    "single": "only one source",
    "opinion": "an opinion",
    "hypothesis": "not proven",
}


def brief(report, number):
    """The answer first. Quotes, ratings and counts wait in /research open N."""
    statements = report["statements"]
    used = []

    def cite(items):
        marks = list(dict.fromkeys(s["source"] for s in items))
        used.extend(i for i in marks if i not in used)
        return "".join(f"[{i + 1}]" for i in marks)

    yield f"  {report['question']}"
    yield ""
    if report["mode"] == "verify":
        for item in statements:
            verdict = t(
                VERDICTS[item["state"]],
                s=_voices(report, item["support"]),
                a=_voices(report, item["against"]),
            )
            if len(statements) > 1:
                yield f"  {item['text']}"
            yield f"  → {verdict}"
            for side, name in SHOWN:
                for s in item[side][:2]:
                    yield f"    {t(name)} {cite([s])} “{s['quote']}”"
            yield ""
    if report["mode"] != "verify":
        for item in statements:
            own = [item] * (item["source"] is not None)
            mark = "✓" if item["state"] == "checked" else "·"
            note = t(NOTES.get(item["state"], "not settled"))
            yield f"  {mark} {item['text']} {cite(own + item['support'])} · {note}"
            for s in item["against"][:2]:
                yield t(
                    "      But {cite} says “{quote}”", cite=cite([s]), quote=s["quote"]
                )
            for s in item["limits"][:1]:
                yield t(
                    "      It depends {cite} “{quote}”",
                    cite=cite([s]),
                    quote=s["quote"],
                )
        if not statements:
            yield t("  No clear answer. Nothing below was written by the AI.")
            if report["closest"]:
                yield t("  This is the closest text in the sources")
            for s in report["closest"]:
                yield f"  {cite([s])} “{s['quote']}”"
            busy = [n for n in report["notes"] if "429" in n or "asked to wait" in n]
            for note in busy:
                yield t(
                    "  {site} is busy now. Try again in a minute.", site=note.split()[0]
                )
            if not busy:
                yield t("  A more specific question usually helps.")
        yield ""
    for index in sorted(used):
        row = report["sources"][index]
        yield f"  [{index + 1}] {row['title']} · {row['kind']}"
        if row["url"]:
            yield f"      {row['url']}"
    yield ""
    if statements:
        yield t(
            "  Written by {model} from those sources. It can misread them.",
            model=report["model"],
        )
    if number:
        yield t(
            "  /research open {number} shows every quote and how sources were rated",
            number=number,
        )


def _sources(report):
    if report["sources"]:
        yield t("  Sources")
    for number, row in enumerate(report["sources"]):
        yield f"  [{number + 1}] {row['title']}"
        if row["url"]:
            yield f"      {row['url']}"
        about = [row["kind"]]
        if row["via"].lower() not in ("your library", row["kind"]):
            about.append(t("found with ") + row["via"])
        if row["url"]:
            about += [
                evidence.age(row["date"], report["topics"], report["date"]),
                t("credibility {level}", level=row["level"]),
            ]
        found, total = row["covers"]
        about.append(
            t("covers {found} of {total} search words", found=found, total=total)
        )
        yield "      " + " · ".join(about)
        if row["why"]:
            yield "      " + " · ".join(row["why"])
        shown = {}
        for item in report["statements"]:
            proofs = [item] * (item["source"] == number)
            proofs += [s for s in item["support"] if s["source"] == number]
            shown |= {(p["place"], p["quote"]): None for p in proofs}
        for place, quote in shown:
            yield f"      {place} · “{quote}”"
    if report["sources"]:
        yield ""


def _first_version(report):
    """A report saved by 12.0, before sources were rated."""
    claims = report["claims"]
    yield f"  {report['question']}"
    for claim in claims:
        yield f"  · {claim['text']} [{claim['source'] + 1}]"
    for a, b, why in report["pairs"]:
        yield t("  Sources disagree · {why}", why=why)
        for i in (a, b):
            yield f"      [{claims[i]['source'] + 1}] “{claims[i]['quote']}”"
    for number, (title, url) in enumerate(report["sources"], 1):
        yield f"  [{number}] {title} · {url or t('your library')}"
        yield from (
            f"      {c['place']} · “{c['quote']}”"
            for c in claims
            if c["source"] == number - 1
        )


# Command ----------------------------------------------------------------------


def find(store, value):
    if value.isascii() and value.isdigit() and len(value) < 10:
        row = store.db.execute(
            "SELECT * FROM research WHERE scope=? AND id=?",
            (store.profile, int(value)),
        ).fetchone()
        if row:
            return row
    raise ValueError(t("Choose a number from /research."))


def _shown(found):
    return [redact(clean(line)) for line in found]


# Asking without the command ----------------------------------------------------

_WEB = (
    r"(?:en|por) (?:el )?(?:internet|la web|la red|l[ií]nea|google)|"
    r"(?:on|in) (?:the )?(?:internet|web|google)|online"
)
_ABOUT = r"(?:sobre|acerca de|about|for|on)"
_LEAD = re.compile(
    r"^\W*(?:(?:por favor|please|puedes|podr[ií]as|can you|could you)\W+)*"
    r"(?P<verb>b[uú]sca(?:r|me|lo)?|investiga(?:r|me)?|averigua(?:r|me)?|"
    r"search(?: for)?|look up|find out|research)\b\s*"
    rf"(?P<first>{_WEB}|the (?:web|internet)(?= (?:for|about)\b))?\s*"
    r"(?P<info>(?:informaci[oó]n|info|information|noticias|news)\b)?\s*"
    rf"(?P<about>{_ABOUT}\b)?\s*(?P<rest>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_END = re.compile(rf"\W*\b(?:{_WEB})\W*$", re.IGNORECASE)
_LAST = re.compile(
    r"^(?P<text>.*\S)\s+/research(?: (?P<mode>quick|deep|verify))?\W*$", re.DOTALL
)


def asked(line, chat=False):
    """The /research text of a message that plainly asks for it, or nothing.

    In a project, "busca el error" is about the files. There the message has to
    name the web or end with the command.
    """
    if len(line) > 300:
        return ""  # A long pasted text is a message, not a search.
    last = _LAST.match(line)
    mode, text = ((last["mode"] or "quick"), last["text"]) if last else ("quick", line)
    lead = _LEAD.match(text)
    if not lead:
        return f"{mode} {text}" if last else ""
    rest = lead["rest"]
    web_named = bool(lead["first"] or _END.search(rest))
    rest = _END.sub("", rest).strip()
    plain = library.plain(lead["verb"])
    about = chat and (lead["about"] or lead["info"])
    direct = chat and plain.startswith(("investiga", "averigua", "research", "look up"))
    if not library.words(rest) or not (last or web_named or about or direct):
        return ""
    return f"{mode} {rest}"


def _sources_command(store, value, yes):
    settings = sources.Settings(store)
    action, _, rest = value.partition(" ")
    rest = rest.strip()
    if not value:
        for name, service in sources.SERVICES.items():
            lacks = settings.missing(name)
            state = "off" if name in settings.off else "needs" if lacks else "on"
            print(f"  {t(state):<6}{name:<14}{t(service.about)}")
            if lacks:
                print(f"        {lacks}")
        for url in settings.forums:
            print(t("        your forum {url}", url=url))
        print(t("  /research sources off NAME · on NAME · searxng URL · forum URL"))
    elif action in ("on", "off") and rest in sources.SERVICES:
        settings.save(
            rest,
            url=settings.server if rest == "searxng" else "",
            enabled=action == "on",
        )
        print(t("  ✓ {rest} is {action} in this profile", rest=rest, action=action))
    elif action in ("searxng", "forum") and rest == "remove":
        gone = [settings.forget("searxng")] if action == "searxng" else []
        gone += [
            settings.forget("forum " + u) for u in settings.forums if action == "forum"
        ]
        print(t("  ✓ Removed") if any(gone) else t("  There was nothing to remove."))
    elif action in ("searxng", "forum") and rest:
        url = web.instance(rest)
        name = "searxng" if action == "searxng" else "forum " + url
        settings.save(name, url=url)
        print(t("  ✓ Saved {url} for this profile. It was not contacted.", url=url))
        if action == "searxng":
            print(t("  Its settings.yml needs json in search.formats."))
    else:
        raise ValueError(
            t("Use /research sources, off NAME, on NAME, searxng URL or forum URL.")
        )


def _cache_command(store, value, yes):
    count, size = web_cache.usage(store)
    if not value:
        print(
            t(
                "  {count} saved replies · {size:.1f} MB · erased after 7 days",
                count=count,
                size=size / 1000000,
            )
        )
        print(t("  /research cache clear"))
    elif value == "clear":
        web_cache.clear(store)
        print(
            t(
                "  ✓ {count} saved replies erased. Your research was not touched.",
                count=count,
            )
        )
    else:
        raise ValueError(t("Use /research cache or /research cache clear."))


def _options(store, text):
    """Read `only=name,name` when the person wants to choose the places."""
    match = re.match(r"only=(\S+)\s*", text)
    if not match:
        return [], text
    names, settings = match[1].lower().split(","), sources.Settings(store)
    for name in names:
        if name not in sources.SERVICES:
            raise ValueError(
                t("Choose from {names}.", names=", ".join(sources.SERVICES))
            )
        if lacks := settings.missing(name):
            raise ValueError(t("{name} needs {lacks}.", name=name, lacks=lacks))
    return list(dict.fromkeys(names)), text[match.end() :]


def command(session, arg, yes):
    store = session.store
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not arg:
        rows = store.db.execute(
            "SELECT id,question,created FROM research WHERE scope=? ORDER BY id DESC"
            " LIMIT 30",
            (store.profile,),
        ).fetchall()
        for row in rows:
            when = time.strftime("%d/%m/%Y", time.localtime(row["created"]))
            print(f"  {row['id']} · {when} · {view.fit(clean(row['question']), 70)}")
        if rows:
            print(t("  /research open N · /research remove N"))
        if not getattr(session, "interactive", False):
            print("  " + t(USAGE))
        elif text := view.ask(t(ASK)).strip():
            command(session, "quick " + text, yes)
    elif action == "open" and value.isdigit():
        view.details(_shown(lines(json.loads(find(store, value)["report"]))))
    elif action == "remove" and value.isdigit():
        row = find(store, value)
        if yes(
            t(
                "Erase the research “{question}”?",
                question=view.fit(clean(row["question"]), 60),
            )
        ):
            with store.db as db:
                db.execute("DELETE FROM research WHERE id=?", (row["id"],))
            print(t("  ✓ Research erased"))
    elif action == "sources" and re.match(r"(?:$|on |off |searxng |forum )", value):
        _sources_command(store, value, yes)
    elif action == "cache" and value in ("", "clear"):
        _cache_command(store, value, yes)
    elif action in MODES and not value:
        if not getattr(session, "interactive", False):
            raise ValueError(
                t("Write what to look for after /research {action}.", action=action)
            )
        if text := view.ask(t(ASK)).strip():
            command(session, f"{action} {text}", yes)
    else:
        mode, text = (action, value) if action in MODES else ("quick", arg)
        answers.require_local(session, "/research")
        if has_secret(text):
            raise ValueError(t("That looks like it has a password or key. Not used."))
        only, text = _options(store, text)
        report = run(session, mode, text, only, yes)
        if not report["sources"]:
            if mode == "verify":
                print(f"  → {t(VERDICTS['unknown'])}")
            print(t("  Nothing found about that. Nothing saved."))
            print(t("  A more specific question or /research deep can find more."))
            print(
                "\n".join(
                    _shown(t("  Not read · {note}", note=n) for n in report["notes"])
                )
            )
            return
        with store.db as db:
            number = db.execute(
                "INSERT INTO research(scope,question,created,report) VALUES(?,?,?,?)",
                (
                    store.profile,
                    redact(report["question"]),
                    time.time(),
                    json.dumps(report, ensure_ascii=False),
                ),
            ).lastrowid
        shown = _shown(brief(report, number))
        session.log("user", arg, kind="request")
        session.log("assistant", "\n".join(s.strip() for s in shown), kind="reply")
        session.save()
        view.details(["", *shown])
