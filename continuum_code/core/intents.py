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
    kind: str  # undo, redo, restore, point, timeline, test, doctor, delete, move, run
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
        r"(?:recuperal[oa]s?|restaural[oa]s?|restablecel[oa]s?|devuelvemel[oa]s?|"
        r"(?:traelo|traela|traemelo|traemela) de vuelta|"
        r"(?:restore|recover|get|give me) (?:it|them|that)(?: back)?)"
    ),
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
# Going back to a saved version. The object is a file, the page or everything.
_PAGE = r"(?:pagina(?: web)?|sitio(?: web)?|web ?page|web ?site|page|site)"
_THING = (
    rf"(?:(?P<file>{_FILE}{_NAME})|(?:la |el |mi |esta |the |my |this )?(?P<page>{_PAGE})|"
    r"(?P<all>todo(?: el proyecto)?|(?:el|mi) proyecto|(?:todos )?(?:los|mis) archivos|"
    r"everything|(?:the|my) (?:whole )?project|(?:all )?(?:the|my) files))"
)
_OLD = (
    r"(?:anterior|previa|previo|original|originales|inicial|iniciales|de antes|del principio|"
    r"previous|old|first|initial|last)"
)
_AS_BEFORE = (
    r"(?:(?:tal )?como (?:estaban?|eran?|lucian?)(?: (?:antes|al principio|originalmente))?|"
    rf"como (?:antes|al principio)|(?:la|su|el) (?:version|estado|forma) {_OLD}|"
    rf"al estado {_OLD}|lo de antes|"
    r"(?:how|the way|like|as) (?:it|they) (?:was|were|used to be)"
    r"(?: (?:before|originally|at the (?:start|beginning)))?|"
    rf"(?:its|the|their) {_OLD} (?:version|state|form)|its original|the original)"
)
_BRING = (
    r"(?:restaura|restaurar|restaures|restaurame|restablece|restablecer|recupera|recuperar|"
    r"recuperes|recuperame|restore|recover|bring back|get back|give me back)"
)
_RESTORE = (
    (
        rf"{_BRING} (?:(?:la |el |the )?(?:version|estado|state) {_OLD} (?:de |of |del )|"
        rf"(?:the ){_OLD} (?:version|state) of )?{_THING}"
        rf"(?: {_OLD})?(?: (?:back )?(?:a |to )?{_AS_BEFORE})?"
    ),
    rf"{_BRING} (?:the |my ){_OLD} (?P<page>{_PAGE})",
    (
        r"(?:deja|dejar|vuelve|volver|regresa|regresar|devuelve|devolver|pon|poner|return|"
        r"put|take|set|bring|turn|change|roll|quiero|queria|necesito|prefiero|"
        rf"i (?:want|need|prefer)) {_THING} (?:back )?(?:a |to )?{_AS_BEFORE}"
    ),
    (
        r"(?:vuelve|volver|regresa|regresar|return|go back) (?:a|to) "
        r"(?P<all>(?:la version|the version|el estado|the)) "
        r"(?:original|inicial|initial)(?: version| state)?"
    ),
)
# "Bring it back" after an undo means the opposite of one more undo.
_AGAIN_BACK = re.compile(
    r"\b(?:recuper|restaur|restable|devuelvemel|de vuelta|restore|recover|(?:it|that) back)"
)
_FIRST = re.compile(
    r"\b(?:original\w*|inicial\w*|initial|first|al principio|del principio|"
    r"at the (?:start|beginning))\b"
)
_BEFORE_LAST = re.compile(r"\b(?:anterior|previ[ao]|previous|last)\b")
_DELETED = (
    (
        r"(?:recupera|recuperar|restaura|restaurar|devuelveme|trae de vuelta) (?:el|los|mi|mis) "
        r"archivos? (?:(?:que )?(?:borre|elimine|borraste|eliminaste|se borro|se borraron|"
        r"acabo de (?:borrar|eliminar))|borrados?|eliminados?)"
    ),
    (
        r"(?:restore|recover|bring back|get back|undelete) (?:the|my) "
        r"(?:(?:deleted|removed) files?|files? (?:that )?(?:i|you) (?:just )?(?:deleted|removed))"
    ),
)
_POINT = (
    (
        r"(?:guarda|guardar|guardame|crea|crear|haz|hazme|hacer) un punto"
        r"(?: de (?:restauracion|control|guardado|retorno))?"
        r"(?: (?:llamado|que se llame|con (?:el )?nombre(?: de)?) (?P<name>[^,.;:]{1,42}))?"
    ),
    (
        r"(?:save|create|make|set|add) a (?:restore point|save point|checkpoint)"
        r"(?: (?:called|named) (?P<name>[^,.;:]{1,42}))?"
    ),
)
_TIMELINE = (
    (
        r"(?:(?:muestrame|muestra|ensename|quiero ver|ver|abre|dame) )?(?:el |la |las )?"
        r"(?:historial|linea de tiempo|historia|versiones) (?:de|con) "
        r"(?:(?:los|mis|todos los) )?(?:cambios|archivos|versiones|(?:el |mi )?proyecto)"
    ),
    (
        r"(?:(?:show|show me|open|see|list) )?(?:the |my )?(?:(?:file|files|change|version) "
        r"history|(?:file |files )?timeline|history of (?:the |my )?(?:files|changes|project))"
    ),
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


# Only when a saved point has that name, which the store knows.
_TO_POINT = _whole(
    r"(?:regresa|regresar|regresame|vuelve|volver|restaura|restaurar|restablece|"
    r"return|go back|restore|revert|roll back)(?: (?:todo|everything|my files|mis archivos))?"
    r"(?: (?:a|al|to))?(?: (?:el|la|the))?"
    r"(?: (?:punto(?: de \w+)?|version|(?:restore |save )?point|checkpoint))?"
    r"(?: (?:llamad[oa]|called|named))? (?P<name>.{1,42}?)"
)
# "That looks bad, revert" has a comment first. "If it fails, revert" is a condition.
_COMMENT = re.compile(
    rf"(?P<said>[^,.;:\"'`]{{2,48}})[,.;:] ?(?P<rest>{_UNDO[0]}){_AFTER}"
)
_CONDITION = re.compile(
    r"\b(?:if|when|unless|after|before|then|while|in|on|si|cuando|despues|antes|luego|"
    r"mientras|al(?= \w+[aei]r)|en)\b"
)
RULES = [
    *(("undo", _whole(p)) for p in _UNDO),
    *(("redo", _whole(p)) for p in _REDO),
    *(("deleted", _whole(p)) for p in _DELETED),
    *(("restore", _whole(p)) for p in _RESTORE),
    *(("point", _whole(p)) for p in _POINT),
    *(("timeline", _whole(p)) for p in _TIMELINE),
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
        if kind == "restore":
            what = "page" if groups.get("page") else "all" if groups.get("all") else ""
            names = ()
            if not what:
                part = text[match.start("file") : match.end("file")]
                found = re.findall(_NAME, part, re.IGNORECASE)
                names = (found[-1].strip("\"'`“”"),)
            when = (
                "!"
                if _FIRST.search(plain)
                else "<"
                if _BEFORE_LAST.search(plain)
                else ""
            )
            return Intent(kind, names, what + when)
        if kind == "point":
            named = groups.get("name")
            return Intent(kind, target=_cut(text, match, "name") if named else "")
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
    if found := _COMMENT.fullmatch(plain):
        # "Sí" with its accent is a yes. Without it, it may be a condition.
        said = text[found.start("said") : found.end("said")].lower()
        said = _plain(re.sub(r"\bsí\b", "ok", said))
        if not (_WORK.search(said) or _CONDITION.search(said)):
            return Intent("undo")
    return None


def _known(session, name):
    """A name that is a file here, or could only be one."""
    suffix = name.rpartition(".")[2].lower()
    return suffix in EXT or os.path.lexists(session.root / name)


def _quoted(name):
    return f'"{name}"' if " " in name else name


def _saved_point(session, line):
    """The point that a message names, such as "go back to version A"."""
    from continuum_code.memory import timeline

    text = " ".join(line.split()).strip("¿¡ ").rstrip(" .!?…")
    if len(text) > _LONGEST or len(plain := _plain(text)) != len(text):
        return ""
    if not (match := _TO_POINT.fullmatch(plain)):
        return ""
    row = timeline.find(session.store, _cut(text, match, "name"))
    return row["name"] if row else ""


def _just_undone(session):
    from continuum_code.workspace import restore

    return not session.pending() and bool(restore.undone(session.store))


def _going_back(session, found):
    """The /restore for a message, or None when it is not clear what it means."""
    from continuum_code.memory import timeline

    store = session.store
    if found.kind == "deleted":
        left = timeline.last(store)
        gone = [name for name, text in left.items() if text is None]
        return f"/restore {_quoted(gone[0])}" if len(gone) == 1 else "/timeline"
    what, first = found.target.rstrip("!<"), found.target.endswith("!")
    previous = " previous" if found.target.endswith("<") else ""
    if what == "all":
        if session.pending():
            return ""
        return "/restore 0" if first else "/restore"
    if what == "page":
        pages = [n for n in session.files if n.lower().endswith((".html", ".htm"))]
        changed = [m for m in timeline.last(store) if m in pages]
        if len(changed) > 1:
            from continuum_code.core import returning

            # Only the person knows which of the pages that changed.
            if not (name := returning.choose(session, sorted(changed))):
                return "/timeline"
        elif changed or "index.html" in pages or len(pages) == 1:
            name = (changed or [n for n in pages if n == "index.html"] or pages)[0]
        else:
            return None
    else:
        name = found.names[0]
        if not _known(session, name):
            return None
    if name in session.pending():
        return ""
    return f"/restore {'0 ' if first else ''}{_quoted(name)}{previous}"


def command(session, line):
    """The command for a message. Empty means the waiting proposal. None, the model."""
    if line.startswith("/") or session.profile.chat:
        return None
    if name := _saved_point(session, line):
        return "" if session.pending() else f"/restore {name}"
    if not (found := read(line)):
        return None
    if found.kind == "undo":
        name = found.names[0] if found.names else ""
        if session.pending() and (not name or name in session.pending()):
            return ""
        if not name and _AGAIN_BACK.search(_plain(line)) and _just_undone(session):
            return "/redo"
        return f"/undo {name}".strip()
    if found.kind in ("redo", "test", "doctor", "timeline"):
        return "/" + found.kind
    if found.kind == "point":
        return f"/timeline save {found.target}".strip()
    if found.kind in ("restore", "deleted"):
        return _going_back(session, found)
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
# How a reply says it.
_VERBS = (
    ("delete", re.compile(r"\b(?:delet|remov|eras|elimin|borr)", re.IGNORECASE)),
    ("move", re.compile(r"\b(?:mov|renam|renombr|muev)", re.IGNORECASE)),
    ("run", re.compile(r"\b(?:run|ran|execut|ejecut|corr[ieo])", re.IGNORECASE)),
)
# The verb of an order, not "deleted" or "borraste". In Spanish it can carry a pronoun.
_ORDERS = {
    "delete": r"(?:delete|remove|erase|trash|get rid of|"
    r"(?:borr|elimin|quit|bot|tir)a(?:r|me|melo|lo|la|rlo|rla)?)",
    "move": r"(?:move|rename|put|(?:mueve|mover|renombra|renombrar|pasa|pasar|pon|poner|"
    r"lleva|llevar)(?:me|melo|lo|la)?|cambia(?:r|le)?(?: el)? nombre)",
    "run": r"(?:run|execute|start|launch|(?:ejecuta|corre|prueba|lanza|inicia|abre|"
    r"ejecutar|correr|probar|lanzar|iniciar|abrir)(?:me|melo|lo|la)?)",
}
# What the file should be, said without an order.
_STATED = {
    "delete": rf"(?:want no {_NAME}"
    rf"|(?:no longer|do not|don['’]?t) (?:need|want) {_FILE}{_NAME}{{end}}"
    rf"|ya no (?:necesito|quiero) {_FILE}{_NAME}{{end}}|{_NAME} sobra\b|sobra {_FILE}{_NAME}"
    rf"|{_NAME} (?:should|must|has to|needs to) (?:go away|be (?:deleted|removed|erased))"
    r"|hay que (?:borrar|eliminar|quitar)\b)",
    "move": rf"(?:{_NAME} (?:should|must|has to|needs to) "
    rf"(?:be (?:moved|renamed|called|named|in|inside|under|{_NAME})|live)\b"
    rf"|{_NAME} deberia (?:estar en|llamarse)\b|quiero que {_FILE}{_NAME} se llame\b"
    r"|hay que (?:mover|renombrar)\b)",
    "run": r"(?:hay que (?:ejecutar|correr|probar)\b)",
}
_END = r"(?: ?(?:any ?more|now|here|ya|aqui|mas))* ?(?:$|[,;])"
# How an order begins. A verb after "and" counts only when another order came first.
_POLITE = (
    r"(?:(?:oye|hey|ok|okay|bueno|bro|claude|patchdawn|por favor|porfa|please|pls|now|"
    r"ahora|then|luego|entonces|first|primero|also|tambien|just|solo|y|and|"
    r"(?:can|could|would|will) you|puedes|podrias|"
    r"i['’]d like (?:you )?to|(?:i )?(?:want|need|would like) (?:you )?to|quiero|necesito|quisiera|"
    r"me gustaria)[ ,.:]+)*"
)
_STARTS = (
    r"(?:fix|change|update|create|make|add|write|clean|copy|save|"
    r"arregla|corrige|cambia|actualiza|crea|haz|agrega|anade|escribe|limpia|copia|guarda|"
    + "|".join(_ORDERS.values())
    + ")"
)
# None of these is an order, whatever verb comes after.
_OPEN = re.compile(
    r"\b(?:how|why|what|when|whether|which|who|whom|where|if|unless|suppose|imagine|"
    r"como|cuando|cual|cuales|quien|donde|si|salvo|supon|supongamos|imagina|"
    r"(?:por|para) que|que (?:pasa|pasaria|ocurre|ocurriria|sucede|sucederia|hace|haria))\b"
    r"|^(?:should|is|are|was|does|do|did|has|have|may|might|deberia|debo|es|esta)\b"
)
_NEGATIVE = re.compile(
    r"\b(?:no|not|\w+n['’]t|dont|cannot|never|nunca|jamas|sin|without|avoid|evita\w*|"
    r"ni|nor|neither|tampoco|nadie|nobody|instead|rather|en (?:vez|lugar)|antes|before|"
    r"stop|refuse|forbid|prohib\w+|against)\b"
)
_ASKS_POLITELY = re.compile(
    r"^[ ¿¡]*(?:please |por favor |oye |hey |ok )*"
    r"(?:(?:can|could|will) you|would you please|(?:me )?(?:puedes|podrias))\b"
)
_IN_FOLDER = re.compile(
    r"\b(?:carpeta|directorio)\s+(?P<a>[\w./-]+)|(?P<b>[\w./-]+)\s+(?:folder|directory)\b",
    re.IGNORECASE,
)


_RETURN = re.compile(
    r"\b(?:restor|recover|revert|undo|undelet|restaur|recuper|deshac)", re.IGNORECASE
)


def _ordered(kind, line):
    """Tell whether the person orders this, by the words of the person alone.

    Every sentence is read. A question, a condition or a refusal in any of them is a
    no, because the cost of a missing offer is one more message.
    """
    order = re.compile(rf"{_POLITE}{_ORDERS[kind]}\b")
    later = re.compile(
        rf"{_POLITE}{_STARTS}\b.*?(?:,|;|\by|\band) {_POLITE}{_ORDERS[kind]}\b"
    )
    stated = re.compile(r"\b" + _STATED[kind].replace("{end}", _END))
    if len(line) > 2000:
        return False
    # "Sí" with its accent is a yes. Without it, it is a condition.
    line = _plain(re.sub(r"\bsí\b", "ok", line, flags=re.IGNORECASE))
    found = False
    for part in re.findall(r"(?:[^.!?\n]|[.!?](?=\S))+[.!?]*", line):
        question = part.rstrip().endswith("?") or "¿" in part
        part = " ".join(part.split()).strip(" ¿¡!?.")
        if question and not _ASKS_POLITELY.search(part):
            return False
        rest = stated.sub(" ", part)
        if _OPEN.search(rest) or _NEGATIVE.search(rest):
            return False
        found |= bool(rest != part or order.match(part) or later.match(part))
    return found


def _wants_back(line):
    """The same for a saved version. Here a question can also be a request."""
    line = _plain(line)
    return not (
        _NEGATIVE.search(line)
        or re.search(
            r"\b(?:if|si|why|por que|what (?:would|will|happen)|que (?:pasa|ocurr|suced)\w*)\b",
            line,
        )
    )


def _saved(session, line, reply, names):
    """The /restore for a file that the model says it cannot bring back."""
    from continuum_code.core import returning
    from continuum_code.memory import timeline

    if not _RETURN.search(reply) or not (
        _wants_back(line) if _RETURN.search(line) else returning.sounds(line)
    ):
        return ""
    known = timeline.last(session.store)
    found = [name for name in names if name in known]
    if len(found) != 1 or not timeline.versions(session.store, found[0]):
        return ""
    return f"/restore {_quoted(found[0])}"


def rescue(session, line, reply, claimed):
    """The command for a file job that the model only talked about, or nothing.

    The files come from what the person wrote, never from the reply. The command
    asks before it does anything.
    """
    if session.pending() or not (claimed or _UNABLE.search(reply)):
        return ""
    names = re.findall(_NAME, line, re.IGNORECASE)
    names = list(dict.fromkeys(name.strip("\"'`“”") for name in names))
    if found := _saved(session, line, reply, names):
        return found
    here = [name for name in names if name in session.files]
    kind = next((k for k, verb in _VERBS if verb.search(reply)), "")
    # The words of the model never start an action. The person has to ask for it.
    if len(here) != 1 or not kind or not _ordered(kind, line):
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
