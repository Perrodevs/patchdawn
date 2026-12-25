"""What a reply says that was done, compared with what really happened.

Only sentences in the first person or the passive count, and only when they say that
the work is finished. Advice, conditions and plans are not claims.
"""

import re

from continuum_code.core import outcome, witness
from continuum_code.workspace.workspace import clean

_NAME = r"[`\"'“]?(?:[\w-]+/)*[\w-][\w.-]*\.[a-z]\w{0,9}[`\"'”]?"
_LIST = rf"{_NAME}(?:(?:, (?:y |and )?| y | and | e ){_NAME})*"
_FILLER = (
    r"(?:(?:el|la|los|las|un|una|dos|tres|unos|tu|mi|the|a|an|two|three|your|new|both|"
    r"nuevos?|nuevas?|archivos?|ficheros?|p[aá]ginas?|files?|pages?|siguientes?|following|"
    r"llamad[oa]s?|named|called|también|also):? ){0,4}"
)
_ES = r"(?:he|hemos|se ha|se han|ha sido|han sido) (?:\w+ )?"
_EN = r"(?:I['’]ve|I have|I|we|we['’]ve|has been|have been|was|were)(?: \w+)? "


def _patterns(kind, spanish, past, english):
    """The whole claim, and its second half, as in "I made a.py and updated b.py"."""
    place = r"" if kind == "gone" else r"|[^.,;:\n]{1,60}? (?:en|in) "
    for verbs in (
        rf"(?:\b{_ES}(?:{spanish})|\b(?:{past})|\b{_EN}(?:{english}))",
        rf"(?:\b(?:y|e|and)|,) (?:también |also )?(?:{spanish}|{past}|{english})",
    ):
        yield re.compile(rf"{verbs} (?:{_FILLER}{place})({_LIST})", re.IGNORECASE)


_FILES = {
    kind: tuple(_patterns(kind, *verbs))
    for kind, *verbs in (
        (
            "made",
            r"cread[oa]s?|generad[oa]s?|escrito|a[nñ]adid[oa]s?|agregad[oa]s?",
            r"cre[eé]|gener[eé]|escrib[ií]|a[nñ]ad[ií]|agregu[eé]",
            r"created|added|written|wrote|generated",
        ),
        (
            "changed",
            r"(?:modificad|actualizad|cambiad|corregid|arreglad)[oa]s?",
            r"modifiqu[eé]|cambi[eé]|actualic[eé]|correg[ií]|arregl[eé]",
            r"modified|updated|changed|fixed|edited",
        ),
        (
            "gone",
            r"eliminad[oa]s?|borrad[oa]s?",
            r"elimin[eé]|borr[eé]",
            r"deleted|removed",
        ),
    )
}
_TRIED = re.compile(
    rf"\b{_ES}(?:probad[oa]s?|ejecutad[oa]s?|testead[oa]s?|verificad[oa]s? que (?:\w+ ){{0,4}}?"
    r"(?:funciona|pasa)n?)\b"
    r"|\b(?:prob[eé]|ejecut[eé]) (?:el|la|los|las|tu|todo)\b"
    r"|\b(?:las |todas las )?pruebas (?:ya |ahora |todas )?(?:pasan|pasaron|han pasado|"
    r"(?:est[aá]n )?en verde|superadas)\b"
    r"|\b(?:I['’]ve|I have|I|we) (?:\w+ )?(?:tested|ran|executed|verified that (?:\w+ ){0,4}?"
    r"(?:works?|pass(?:es)?))\b"
    r"|\b(?:has|have) been (?:\w+ )?tested\b"
    r"|\b(?:tests|checks) (?:now |all )?(?:pass|passed|are (?:passing|green))\b",
    re.IGNORECASE,
)
_OUTSIDE = re.compile(
    rf"\b(?:{_ES}(?:instalad|publicad|subid|desplegad)[oa]s?|instal[eé] (?:el|la|los|las|\w+)|"
    r"(?:I['’]ve|I have|I|we) (?:\w+ )?(?:installed|published|pushed|deployed|committed))\b",
    re.IGNORECASE,
)
# "If the tests pass", "so that", "you should", "I created it earlier".
_NOT_A_CLAIM = re.compile(
    r"\b(?:no|not|n['’]t|never|nunca|sin|without|si|if|when|cuando|once|until|hasta|unless|"
    r"should|will|would|could|can|may|might|deber[ií]an?|podr[ií]as?|puedes?|para|make|makes|"
    r"making|ensure|asegura\w*|earlier|previously|already|antes|anteriormente|ya (?:hab[ií]a|"
    r"exist)|after you|as if|como si|que t[uú]|you)\b|\?",
    re.IGNORECASE,
)

# The reply may tell the story of an earlier request.
_PAST = re.compile(
    r"\b(?:earlier|previously|before|last time|antes|anteriormente|la vez pasada)\b",
    re.IGNORECASE,
)


def _sentences(text):
    text = re.sub(r"```.*?(?:```|\Z)", " ", text, flags=re.DOTALL)
    # A dot inside a file name does not end a sentence.
    return [s for s in re.split(r"(?<=[.!?…])\s+|\n+", " ".join(text.split(" "))) if s]


def _says(pattern, sentence):
    match = pattern.search(sentence)
    return bool(match and not _NOT_A_CLAIM.search(sentence[: match.end()]))


def _find(name, tree):
    if name in tree:
        return name
    same = [path for path in tree if path.rpartition("/")[2] == name]
    return same[0] if len(same) == 1 else None


def false(reply, *, touched, tree, before, tests, ran):
    """Sentences about the claims that did not happen.

    `touched` are the files this request wrote or proposed, `tree` the files that exist
    or are proposed now, `before` those that existed when it started.
    """
    found = []
    for sentence in _sentences(reply):
        if _says(_TRIED, sentence):
            if tests is False:
                found.append("The AI says that it works. The checks failed.")
            elif tests is None and not ran:
                found.append("The AI says it tried this. Nothing ran it.")
        if _says(_OUTSIDE, sentence):
            found.append(
                "The AI says it installed or sent something. It can only propose "
                "changes to your files."
            )
        found += _files(sentence, touched, tree, before)
    return list(dict.fromkeys(found))[:4]


def _files(sentence, touched, tree, before):
    """What it says about files. The second half counts only after a whole claim."""
    found = []
    if not outcome.claims(sentence):
        return found
    for kind, patterns in _FILES.items():
        for pattern in patterns:
            for match in pattern.finditer(sentence):
                if _NOT_A_CLAIM.search(sentence[: match.end(1)]) or _PAST.search(
                    sentence
                ):
                    continue
                for name in re.findall(_NAME, match[1], re.IGNORECASE):
                    name = name.strip("`\"'“”").removeprefix("./")
                    if text := _wrong(kind, name, touched, tree, before):
                        found.append(text)
    return found


def _wrong(kind, name, touched, tree, before):
    path, shown = _find(name, tree), clean(name)
    if kind == "gone":
        return f"The AI says it deleted {shown}. It is still there." if path else ""
    if path in touched or name in touched:
        return ""
    if path is None:
        # Something it never had cannot be a file of this project, such as Node.js.
        known = outcome.is_file_name(name) or _find(name, before)
        return f"The AI says it made {shown}. There is no such file." if known else ""
    word = "made" if kind == "made" else "changed"
    return f"The AI says it {word} {shown}. That file did not change."


def review(session, reply, result):
    """The false claims of the last reply of a request."""
    notes = witness.active.get()
    ran = bool(notes and (notes.found["checks"] or notes.found["runs"]))
    return false(
        reply,
        touched={*result.written, *result.changed_since, *result.waiting},
        tree=set(session.files),
        before=set(session.base),
        tests=result.tests,
        ran=ran,
    )
