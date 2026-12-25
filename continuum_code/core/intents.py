"""Messages that ask for one exact operation of the program, without a model.

The whole message has to be the request. "Undo that" is one. "Do not undo that",
"how do I undo a commit" and "undo that and make it green" go to the model.
"""

import os
import re
import unicodedata
from dataclasses import dataclass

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
_AGAIN = r"(?: (?:de nuevo|otra vez|again|ahora|now))?"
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
_UNDO = (
    rf"(?:deshaz|deshacer|deshace|deshagas|revierte|revertir|reviertas)(?: {_THAT})?{_OF}",
    rf"(?:deshazlo|deshacelo|deshacerlo|reviertelo|revertirlo){_OF}",
    (
        r"(?:deja|dejalo|dejala|dejar?lo|deja todo|dejalo todo|regresa|regresalo|regresa todo|"
        r"vuelve|vuelvelo|vuelve todo|pon|ponlo|pon todo|devuelve|devuelvelo) "
        r"(?:a )?como (?:estaba|antes|estaba antes|estaba todo)(?: antes)?"
    ),
    r"(?:vuelve|regresa|volver|regresar) a (?:la version|el estado|lo) (?:anterior|de antes)",
    (
        r"(?:quita|elimina|cancela) (?:lo ultimo|(?:el ultimo|ese|este) cambio|lo que hiciste|"
        r"lo que acabas de hacer)"
    ),
    rf"(?:undo|revert|roll back|rollback)(?: {_IT})?{_OF}",
    r"roll (?:that|it|this) back",
    (
        r"(?:put|change|set|leave|bring|turn) (?:it|that|this|everything|things) "
        r"(?:back )?(?:to )?(?:how|the way|like|as) (?:it|that|they|things) (?:was|were)(?: before)?"
    ),
    r"go back to (?:how|the way) (?:it|things) (?:was|were)(?: before)?",
    r"(?:go back to|restore) the (?:previous|last) (?:version|state)",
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
    rf"(?:pasan|funcionan|do|did) {_TESTS}(?: (?:pass|work))?",
    rf"{_TESTS} (?:pasan|pass)",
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
_DELETE = rf"(?:borra|borrar|borres|elimina|eliminar|elimines|suprime|delete|remove|erase|rm) {_FILE}(?P<files>{_LIST})"
_MOVE = (
    rf"(?:renombra|renombrar|rename|mueve|mover|move|mv|cambia el nombre de|change the name of) "
    rf"{_FILE}(?P<source>{_NAME}) (?:a|como|por|en|to|as|into|hacia|dentro de) "
    rf"(?:(?:la|the|una|a) )?(?P<folder>(?:carpeta|folder|directorio|directory) )?(?P<dest>{_FOLDER})"
    r"(?P<after> folder| directory)?"
)
_RUN = rf"(?:ejecuta|ejecutar|ejecutes|corre|correr|corras|lanza|inicia|run|execute|start|launch|python3?|node) {_FILE}(?P<files>{_NAME}){_AGAIN}"


def _whole(patterns):
    body = "|".join(patterns) if isinstance(patterns, tuple) else patterns
    # A group name can appear once, so alternatives are compiled one by one.
    return re.compile(rf"{_BEFORE}(?:{body}){_AFTER}")


RULES = [
    *(("undo", _whole(p)) for p in _UNDO),
    *(("redo", _whole(p)) for p in _REDO),
    ("test", _whole(_TEST)),
    ("doctor", _whole(_DOCTOR)),
    ("delete", _whole(_DELETE)),
    ("move", _whole(_MOVE)),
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
            target = _cut(text, match, "dest")
            if (groups["folder"] or groups["after"]) and not target.endswith("/"):
                target += "/"
            return Intent(kind, (_cut(text, match, "source"),), target)
        return Intent(kind)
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
