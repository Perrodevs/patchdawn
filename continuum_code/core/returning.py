"""Messages that sound like going back without saying exactly to what.

`intents` answers the exact ones. Here a message only gets an offer: the saved
version is shown first and the person decides. No sends the message to the AI, so a
wrong guess costs one key. The texts always come from the journal, never from a model.
"""

import re

from continuum_code.core import intents, outcome
from continuum_code.memory import timeline
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean

_LONGEST = 160
_OLD = (
    r"(?:viej[oa]s?|anterior(?:es)?|previ[oa]s?|original(?:es)?|pasad[oa]|inicial|"
    r"de antes|del principio|que (?:tenia|teniamos|habia)(?: antes)?)"
)
_OLD_EN = r"(?:old|older|previous|earlier|original|first|last|former|initial)"
_WHOLE = r"(?:version|estado|pagina|sitio|web|archivos?|la|el|lo|los|nombre|name|page|site|files?|one|state)"
# Something of before, and the thing is a whole file, the page or its name.
_SIGNAL = re.compile(
    rf"\b(?:{_WHOLE}|@) {_OLD}\b"
    rf"|\b{_OLD_EN} (?:@|version|one|page|site|files?|state|name)\b"
    r"|\b(?:igual|tal cual|como|identic[oa])(?: que| a)?(?: como)? "
    r"(?:antes|estaba|era|la de antes|al principio)\b"
    r"|\b(?:how|the way|like|as) (?:it|that|this|things|@|(?:the|my) \w+) "
    r"(?:was|were|looked|used to)\b"
    r"|\b(?:want|need|get|give me|bring|put|have|take) (?:me )?"
    r"(?:it|that|@|(?:the|my) (?:\w+ )?(?:page|site|files?|version|one)) back\b"
    r"|\b(?:restaur|recuper|restablec|revert|reviert|restor|recover|undelet|devuelv)\w* "
    r"(?:it|that|(?:el |la |los |las |the |my |mi |mis )?(?:@|archivos?|pagina|sitio|version|"
    r"page|site|files?))(?!\w)"
    r"|\b(?:recuperal|restaural|restablecel|devuelvemel)[oa]s?\b"
    r"|(?:@|\b(?:pagina|archivo|version)) de vuelta\b"
)
# Those words also appear in new work, in questions and about other things.
_OTHER = re.compile(
    r"^(?:como (?!estaba|antes|era)|que |cual|cuando|donde|por ?que|cuant|quien|how |what|"
    r"why|when|which|where|who|is |are |does|did |was |were |explic|explain|dime|tell me|"
    r"compar|muestra|ensena|show)"
    # Not wanted.
    r"|\b(?:no|not|don['’]?t|nunca|never|sin|without) (?:\w+ ){0,2}"
    r"(?:restaur|recuper|vuelv|volv|regres|revert|reviert|deshag|restor|undo|go|bring|"
    r"quier|want|like|gust)"
    # New text, code or design.
    r"|\b(?:diga|digan|ponga|says?|saying|call|called|llam|titulad|texto|text|boton|button|enlace|"
    r"link|parrafo|paragraph|heading|encabezado|funcion|function|clase|class|metodo|method|"
    r"script|api|endpoint|comando|command|commit|git|branch|rama|database|datos|backup|"
    r"respaldo|copia|contrasen|password|cuenta|account|carrito|cart|menu|titulo|title|"
    r"color|fondo|background|estilo|style|fuente|font|imagen|image|linea|line|seccion|"
    r"section|agreg|anad|crea|escrib|implement|program|genera|constru|add|creat|writ|build|"
    r"design|disen|traduc|translat|arregl|fix|corrig|correct)"
    # One page in particular, which has no file name here.
    r"|\bpagina (?:de (?!antes|ayer|hoy|hace)|principal|del? inicio)|"
    r"\b(?:login|about|contact|home|landing|main|sign\w*|checkout|admin|user|users) (?:page|site)\b"
    # Other things of the program and of the computer.
    r"|\b(?:chat|conversa|tema|theme|modelo|model|patchdawn|sesion|session|perfil|profile|"
    r"ajuste|setting|mensaje|message|python|node|macos|windows|librer|librar|dependen|"
    r"paquete|package|internet)"
    r"|[\"“”«»`:]"
)
# Going back and something more, or only to a part of it. The AI has to write that.
_MORE = re.compile(
    r"\b(?:pero|but|except\w*|salvo|menos|solo|solamente|only|just|parte|part|if|si|"
    r"cuando|when)\b"
    r"|\b(?:y|and|then|luego|despues)(?: \w+)? (?:cambi|pon|haz|agreg|quit|then|chang|mak|"
    r"add|put|remov|hag|que|to)"
)
_NAMED = re.compile(r"\b(?:nombre|name)\b")
_JUST_NOW = re.compile(
    r"\bantes de (?:ped|que|tu|est|es[eo]|hac)|\bbefore (?:you|i|that|this|your|my|asking)\b"
    r"|\bhace un momento\b|\ba moment ago\b"
)


def _read(line, longest=_LONGEST):
    """The message as (plain words, names of files), or None when it is not simple."""
    text = " ".join(line.split()).strip("¿¡ ").rstrip(" .!?…")
    plain = intents._plain(text)
    if not text or len(text) > longest or not text.isprintable():
        return None
    if len(plain) != len(text):
        return None
    names = [
        text[m.start() : m.end()].strip("\"'`“”")
        for m in re.finditer(intents._NAME, plain)
    ]
    return re.sub(intents._NAME, "@", plain), names


def sounds(line):
    """Tell whether a message, also a long one, only asks for an earlier version."""
    found = _read(line, 1000)
    return bool(found and _SIGNAL.search(found[0]) and not _MORE.search(found[0]))


def _recorded(known, name):
    """The recorded files that a typed name can mean."""
    if name in known:
        return [name]
    return [k for k in known if k.rpartition("/")[2].casefold() == name.casefold()]


def maybe(session, line):
    """The command to offer. Empty means the waiting proposal. None, the AI."""
    if line.startswith("/") or session.profile.chat:
        return None
    if not (found := _read(line)):
        return None
    text, names = found
    if not _SIGNAL.search(text) or _OTHER.search(text) or _MORE.search(text):
        return None
    store = session.store
    known = timeline.last(store)
    if session.pending():
        return "" if all(name in session.pending() for name in names) else None
    if not known:
        return None
    moments = timeline.moments(store)
    if names:
        files = [n for name in names for n in _recorded(known, name)]
        if len(files) != 1:
            return None
    elif _NAMED.search(text):
        # A name comes back by undoing the move, and only when that was the last thing.
        return "/undo" if moments[-1].title == t(timeline.KINDS["move"]) else None
    elif re.search(intents._PAGE, text):
        kind = "!" if intents._FIRST.search(text) else ""
        kind = kind or ("<" if _previous(text) else "")
        return intents._going_back(
            session, intents.Intent("restore", (), "page" + kind)
        )
    else:
        files = list(known) if len(known) == 1 else moments[-1].files
        if len(files) > 1:
            if len(moments) == 1 or intents._FIRST.search(text):
                return "/restore 0"
            return f"/restore {len(moments) - 1}" if _previous(text) else "/restore"
    if not timeline.versions(store, files[0]):
        return None
    name = intents._quoted(files[0])
    if intents._FIRST.search(text):
        return f"/restore 0 {name}"
    return f"/restore {name}" + (" previous" if _previous(text) else "")


def _previous(text):
    return bool(_JUST_NOW.search(text) or intents._BEFORE_LAST.search(text))


def offer(session, line, reject, yes):
    """Show the way back first. False sends the message to the AI as always."""
    try:
        command = maybe(session, line)
    except (OSError, ValueError, RuntimeError):
        return False  # A file that cannot be read now is a matter for the AI.
    if command is None:
        return False
    if not command:
        reject(session, yes)
        return True
    print(t("  This sounds like going back · {command}", command=clean(command)))
    print(t("  Say no and the AI reads your message instead."))
    before = outcome.mark(session.store)
    try:
        session._command(command)
    except (OSError, ValueError, RuntimeError) as exc:
        print("  ×", clean(said(exc))[:300])
    if outcome.mark(session.store) != before:
        return True
    print(t("  The AI reads your message now."))
    session.declined_return = line  # Asking the same twice would only annoy.
    return False


def instead(session, line, reply, proposed, since, yes):
    """The command to use in place of a text that the AI only calls restored.

    Called before the person approves it. No keeps the text of the AI.
    """
    if not (outcome.says_returned(reply) and sounds(line)):
        return ""
    if session.__dict__.get("declined_return") == line:
        return ""
    texts = {n: t for n, t in proposed.items() if t != session.files.get(n)}
    names = [
        name
        for name in outcome.unlike(session, texts, since)
        if timeline.writes(session.store, name=name)
    ]
    if not names:
        return ""
    shown = clean(", ".join(names[:4]))
    print(
        t("  ▲ Not a restored version · {shown} · the AI wrote it again", shown=shown)
    )
    if not yes(t("Use a version saved before instead? No keeps the text of the AI.")):
        return ""
    return f"/restore {intents._quoted(names[0])}" if len(names) == 1 else "/restore"


def choose(session, names):
    """Ask which file, when a message can mean several. Empty means none."""
    if not session.interactive:
        return ""
    print(t("  Which one?"))
    for number, name in enumerate(names[:9], 1):
        print(f"  {number} · {clean(name)}")
    answer = view.ask(t("  Number? [Enter to cancel] › ")).strip()
    if answer.isdecimal() and 1 <= int(answer[:3]) <= len(names[:9]):
        return names[int(answer) - 1]
    return ""


def taken(name):
    """Tell whether a point with this name could be taken for something else."""
    return any(
        intents.read(f"{before} {name}")
        for before in (
            "restaura",
            "restaura la",
            "vuelve a la",
            "restore",
            "go back to the",
        )
    )
