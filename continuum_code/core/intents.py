"""Messages that ask for one exact operation of the program, without a model.

The whole message has to be the request. "Undo that" is one. "Do not undo that",
"how do I undo a commit" and "undo that and make it green" go to the model.
"""

import os
import re
import unicodedata
from dataclasses import dataclass

from continuum_code.models.providers import _WORK
from continuum_code.workspace.workspace import EXT


@dataclass(frozen=True)
class Intent:
    kind: str  # undo, redo, test, doctor, delete, move or run
    names: tuple = ()
    target: str = ""


def _plain(text):
    """Lower case without accents, one character for each original one."""
    return "".join(
        (unicodedata.normalize("NFD", c)[0].lower() or c)[:1]
        for c in unicodedata.normalize("NFC", text)
    )


_BEFORE = (
    r"(?:(?:oye|hey|ok|okay|bueno|bro|claude|patchdawn|por favor|porfa|porfavor|please|"
    r"pls|ahora|now|mejor|puedes|podrias|can you|could you|quiero que|necesito|"
    r"i want you to|no me gusto|no me gusta|no me convence|i (?:do not|don['’]t) like it)"
    r"[ ,.:]+)*"
)
_AFTER = (
    r"(?:[ ,.]+(?:por favor|porfa|porfavor|please|pls|gracias|thanks|thank you|ahora|"
    r"ahora mismo|now|ya|bro))*"
)
_AGAIN = (
    r"(?: (?:de nuevo|otra vez|again|ahora|now))?"
    # /run and /test already show the output.
    r"(?:,? (?:(?:y |and )?(?:dime|muestrame|ensename|tell me|show me)|a ver|y a ver|to see)"
    r" (?:que (?:sale|imprime|dice|pasa|muestra)|el resultado|la salida|como (?:va|sale)|"
    r"(?:the )?(?:output|result|results)|what (?:it|they) (?:prints?|says?|shows?|does?)|"
    r"what (?:happens|comes out)))?"
)
_NAME = r"(?:[\"'`“][^\"'`”]+[\"'`”]|[\w./-]*\w\.[a-z][a-z0-9]{0,7})"
_FOLDER = r"(?:[\"'`“][^\"'`”]+[\"'`”]|[\w.-]+(?:/[\w.-]+)*/?)"
_FILE = r"(?:(?:el|la|los|las|the|mi|my) )?(?:(?:archivos?|ficheros?|files?|scripts?|programa) )?"
_LIST = rf"{_NAME}(?:(?: ?, ?(?:y |and )?| y | e | and ){_FILE}{_NAME})*"

_THAT = (
    r"(?:eso|esto|todo eso|todo|lo ultimo|lo anterior|lo que hiciste|lo que acabas de hacer|"
    r"(?:el|los|tus?|ese|este|esos|estos|mis?) (?:ultimos? )?cambios?(?: anteriore?s?)?|"
    r"(?:tu|la) ultima (?:modificacion|edicion|accion))"
)
_IT = (
    r"(?:that|it|this|everything|what you (?:just )?did|everything you did|"
    r"(?:the|your|my|that|this|those|these) (?:last |latest |previous )?(?:changes?|edits?)|"
    r"last (?:change|edit))"
)
_OF = rf"(?: (?:de|en|del|a|to|in|on|from|of) {_FILE}(?P<file>{_NAME}))?"
# Each one alone asks to go back.
_CLAUSES = (
    rf"(?:deshaz|deshacer|deshace|deshagas|revierte|revertir|reviertas)(?: {_THAT})?",
    rf"(?:cancela|cancelar|anula|anular) {_THAT}",
    r"(?:deshazlo|deshacelo|deshacerlo|reviertelo|revertirlo|cancelalo|anulalo)",
    (
        r"(?:deja|dejar|dejalo|dejala|dejarlo|regresa|regresalo|regresarlo|vuelve|"
        r"vuelvelo|volver|pon|ponlo|ponerlo|devuelve|devuelvelo)(?: todo)? "
        r"(?:a |tal )?como (?:estaba|antes|al principio)(?: todo)?(?: antes)?"
    ),
    (
        r"(?:vuelve|volver|regresa|regresar)(?:me)?(?: todo)? "
        r"(?:a (?:la version|el estado|lo) (?:anterior|de antes)|atras|para atras|"
        r"un paso atras)"
    ),
    (
        r"(?:quita|quitar|elimina|borra) (?:lo ultimo|(?:el ultimo|ese|este) cambio|"
        r"(?:todo )?lo que (?:hiciste|cambiaste|acabas de (?:hacer|cambiar)))"
    ),
    rf"(?:undo|revert|reverse|roll back|rollback|cancel)(?: {_IT})?",
    r"(?:roll|take|change|turn|switch) (?:that|it|this|everything) back",
    r"(?:put|bring) (?:it|that|this|everything|things|the file|the page) back",
    (
        r"(?:put|change|set|leave|bring|turn|make) (?:it|that|this|everything|things) "
        r"(?:back )?(?:to )?(?:how|the way|like|as) (?:it|that|they|things) "
        r"(?:was|were|used to be)(?: before)?"
    ),
    r"go back(?: to (?:how|the way) (?:it|things) (?:was|were))?(?: before)?",
    r"(?:go back to|restore) the (?:previous|last|old) (?:version|state|one)",
)
# These say no, and only mean undo next to one of the above.
_WEAK = (
    r"(?:no+|nah|nop|nope|mejor no|no gracias|olvidalo|quitalo|quitala|borralo|"
    r"me arrepenti|no me gusto|no me gusta|no me convence|asi no|never ?mind|"
    r"forget it|remove it|take it (?:out|off|away)|cancel it|i changed my mind|"
    r"i (?:do not|don['’]t) like (?:it|that))"
)
_STRONG = f"(?:{'|'.join(_CLAUSES)})"
_NEXT = r"(?: ?[,.;:] ?(?:y |and |just )?| y | and )"
_UNDO = (
    rf"(?:{_WEAK}{_NEXT})*{_STRONG}(?:{_NEXT}(?:{_STRONG}|{_WEAK}))*",
    rf"(?:{_WEAK}{_NEXT})*{_STRONG}{_OF}",
)
_REDO = (
    r"(?:rehaz|rehacer) (?:el cambio|eso|lo que deshiciste|lo deshecho|el ultimo cambio)",
    r"recupera (?:el cambio|lo) que (?:deshice|deshiciste|acabo de deshacer)",
    r"redo(?: (?:that|it|the (?:last )?change|what (?:you|i) undid))?",
)
_TESTS = (
    r"(?:(?:las?|los|mis?|todas las|todos los|the|my|our|all|all the|all my) )?"
    r"(?:pruebas?|tests?|test suite|unit tests?|testing)(?: (?:unitarias|unitarios))?"
    r"(?: (?:del proyecto|de mi proyecto|of the project|in the project))?"
)
_TEST = (
    (
        rf"(?:vuelve a )?(?:corre|correr|ejecuta|ejecutar|ejecutes|corras|pasa|pasar|lanza|"
        rf"lanzar|inicia|run|execute|start|launch|rerun|re-run) {_TESTS}{_AGAIN}"
    ),
    (
        r"(?:(?:checa|revisa|mira|verifica|comprueba|dime|ve) (?:a ver )?(?:si|que) )?"
        rf"(?:pasan|funcionan) {_TESTS}"
    ),
    rf"(?:(?:checa|revisa|mira|verifica|comprueba) (?:si|que) )?{_TESTS} pasan",
    (
        r"(?:(?:check|see|tell me) (?:if|whether|that) )?"
        rf"(?:(?:do|did|are) )?{_TESTS} (?:still )?(?:pass|passing|work|working)"
    ),
)
_DOCTOR = (
    (
        r"(?:abre |pon |activa |usa |ejecuta |corre |open |start |run |use )?"
        r"(?:el |the )?(?:modo |mode )?doctor(?: mode)?"
    ),
    (
        r"(?:revisa|comprueba|verifica|chequea|diagnostica|check|diagnose)"
        r"(?: (?:que|si|that|if|whether))?(?: todo)?(?: en| in)? ?patchdawn"
        r"(?: (?:funcion\w+|esta bien|este bien|works|is working|is ok|is fine)(?: bien)?)?"
    ),
)
_DELETE = (
    r"(?:borra|borrar|borres|elimina|eliminar|elimines|suprime|deshazte de|tira|delete|"
    rf"remove|erase|rm|get rid of|throw away) {_FILE}(?P<files>{_LIST})"
)
_MOVE = (
    (
        r"(?:renombra|renombrar|rename|mueve|mover|move|mv|cambia el nombre de|"
        rf"change the name of) {_FILE}(?P<source>{_NAME}) "
        r"(?:a|como|por|en|to|as|into|inside|in|hacia|dentro de) "
        r"(?:(?:la|el|the|una|a|mi|my) )?"
        r"(?P<folder>(?:carpeta|folder|directorio|directory) )?"
        rf"(?P<dest>{_FOLDER})(?P<after> folder| directory)?"
    ),
    (
        rf"(?:cambiale|cambia) el nombre a {_FILE}(?P<source>{_NAME})"
        rf"(?: a| por|,? que se llame|,? y ponle|,? y que sea) (?P<dest>{_NAME})"
    ),
    # "Put a.py in b.py" is about code, so these need the word folder.
    (
        rf"(?:pon|poner|mete|meter|guarda|put|place) {_FILE}(?P<source>{_NAME}) "
        r"(?:en|dentro de|in|into|inside|under) (?:(?:la|el|the|una|a|mi|my) )?"
        rf"(?:(?P<folder>(?:carpeta|directorio) )(?P<dest>{_FOLDER})|"
        rf"(?P<dest2>{_FOLDER})(?P<after> folder| directory))"
    ),
)
_RUN = rf"(?:ejecuta|ejecutar|ejecutes|corre|correr|corras|lanza|inicia|run|execute|start|launch|python3?|node) {_FILE}(?P<files>{_NAME}){_AGAIN}"


def _whole(patterns):
    body = "|".join(patterns) if isinstance(patterns, tuple) else patterns
    # A group name can appear once, so alternatives are compiled one by one.
    return re.compile(rf"{_BEFORE}(?:{body}){_AFTER}")


# "That looks bad, revert" has a comment first. "If it fails, revert" is a condition.
_COMMENT = re.compile(
    rf"(?P<said>[^,.;:\"'`]{{2,48}})[,.;:] ?(?P<rest>{_UNDO[0]}){_AFTER}"
)
_CONDITION = re.compile(
    r"\b(?:if|when|unless|after|before|then|while|in|on|si|cuando|despues|antes|luego|"
    r"mientras|al|en)\b"
)
RULES = [
    *(("undo", _whole(p)) for p in _UNDO),
    *(("redo", _whole(p)) for p in _REDO),
    ("test", _whole(_TEST)),
    ("doctor", _whole(_DOCTOR)),
    ("delete", _whole(_DELETE)),
    *(("move", _whole(p)) for p in _MOVE),
    ("run", _whole(_RUN)),
]
_LONGEST = 200


def _cut(original, match, group):
    """The words as they were typed, without quotes."""
    return original[match.start(group) : match.end(group)].strip("\"'`“”")


def read(line):
    """Return the operation that a message asks for, or None."""
    text = unicodedata.normalize("NFC", line).strip()
    if not text or len(text) > _LONGEST or not text.isprintable():
        return None
    start = len(text) - len(text.lstrip("¿¡ "))
    text = re.sub(r"\s", " ", text[start:].rstrip(" .!?…"))
    plain = _plain(text)
    if len(plain) != len(text):
        return None
    for kind, pattern in RULES:
        if not (match := pattern.fullmatch(plain)):
            continue
        groups = match.groupdict()
        if kind == "undo":
            return Intent(
                kind, (_cut(text, match, "file"),) if groups.get("file") else ()
            )
        if kind in ("delete", "run"):
            part = text[match.start("files") : match.end("files")]
            names = re.findall(_NAME, part, re.IGNORECASE)
            return Intent(kind, tuple(n.strip("\"'`“”") for n in names))
        if kind == "move":
            target = _cut(text, match, "dest" if groups["dest"] else "dest2")
            if (groups.get("folder") or groups.get("after")) and not target.endswith(
                "/"
            ):
                target += "/"
            return Intent(kind, (_cut(text, match, "source"),), target)
        return Intent(kind)
    if (found := _COMMENT.fullmatch(plain)) and not (
        _WORK.search(found["said"]) or _CONDITION.search(found["said"])
    ):
        return Intent("undo")
    return None


def _known(session, name):
    """A name that is a file here, or could only be one."""
    suffix = name.rpartition(".")[2].lower()
    return suffix in EXT or os.path.lexists(session.root / name)


def _quoted(name):
    return f'"{name}"' if " " in name else name


def command(session, line):
    """The command for a message. Empty means the waiting proposal. None, the model."""
    if line.startswith("/") or session.profile.chat or not (found := read(line)):
        return None
    if found.kind == "undo":
        name = found.names[0] if found.names else ""
        if session.pending() and (not name or name in session.pending()):
            return ""
        return f"/undo {name}".strip()
    if found.kind in ("redo", "test", "doctor"):
        return "/" + found.kind
    if not all(_known(session, name) for name in found.names):
        return None
    names = " ".join(map(_quoted, found.names))
    if found.kind == "move":
        return f"/move {names} {_quoted(found.target)}"
    return f"/{found.kind} {names}"


# When the model gives up ----------------------------------------------------

_UNABLE = re.compile(
    r"\b(?:no (?:puedo|tengo|es posible|soy capaz|cuento)|cannot|can['’]?t|can not|"
    r"unable to|not able to|(?:do not|don['’]t) have|only (?:read|create|edit))\b",
    re.IGNORECASE,
)
_VERBS = (
    ("delete", re.compile(r"\b(?:delet|remov|eras|elimin|borr)", re.IGNORECASE)),
    ("move", re.compile(r"\b(?:mov|renam|renombr|muev)", re.IGNORECASE)),
    ("run", re.compile(r"\b(?:run|ran|execut|ejecut|corr[ieo])", re.IGNORECASE)),
)
_IN_FOLDER = re.compile(
    r"\b(?:carpeta|directorio)\s+(?P<a>[\w./-]+)|(?P<b>[\w./-]+)\s+(?:folder|directory)\b",
    re.IGNORECASE,
)


def rescue(session, line, reply, claimed):
    """The command for a file job that the model only talked about, or nothing.

    The files come from what the person wrote, never from the reply. The command
    asks before it does anything.
    """
    if session.pending() or not (claimed or _UNABLE.search(reply)):
        return ""
    names = re.findall(_NAME, line, re.IGNORECASE)
    names = list(dict.fromkeys(name.strip("\"'`“”") for name in names))
    here = [name for name in names if name in session.files]
    kind = next((k for k, verb in _VERBS if verb.search(reply)), "")
    if len(here) != 1 or not kind:
        return ""
    others = [name for name in names if name not in here]
    if kind != "move":
        return "" if others else f"/{kind} {_quoted(here[0])}"
    if folder := _IN_FOLDER.search(line):
        target = (folder["a"] or folder["b"]).rstrip("/") + "/"
    elif len(others) == 1:
        target = others[0]
    else:
        return ""
    return f"/move {_quoted(here[0])} {_quoted(target)}"
