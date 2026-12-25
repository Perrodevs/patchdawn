"""Offline command discovery. Suggestions never dispatch a command."""

import difflib
import math
import re
import unicodedata
from functools import lru_cache

from continuum_code.terminal.language import t
from continuum_code.terminal.phrases import ASKS, DOES, SAME, STOP

# Keep common actions close together in both the slash menu and /help all.
GROUPS = {
    "Conversations": "chats history resume new rename favorite archive fork sessions btw copy",
    "Preferences": "profile theme settings language help ambient effects exit",
    "Models": "setup model provider doctor tune fit eval benchmark",
    "Session": "status permissions privacy offline context compact library study research remember memory activity resources",
    "Project": "project files read run move delete finder git commit branch map index refs deps rules languages workspace",
    "Changes": "plan diff pick why replay test container check web review apply discard pause undo redo timeline restore proof backups rewind batch export",
    "Tasks": "goal away tasks continue cancel rollback",
    "Agents and servers": "agents team parallel fleet nodes monitor route router",
    "Extensions": "skills skill explain hints hook plugins plugin mcp",
}

KNOWN = frozenset(" ".join(GROUPS.values()).split())

# Keywords are for discovery only. Even an exact keyword needs confirmation.
KEYWORDS = {
    "/chats": "buscar ver conversaciones conversacion charla chats saved find search",
    "/history": "historial mensajes mensaje messages",
    "/resume": "continuar reabrir recuperar ultimo retomar reopen last",
    "/new": "nuevo nueva empezar start",
    "/rename": "nombre titulo renombrar llamar name title",
    "/favorite": "favorito favoritos estrella fijar star pin",
    "/archive": "archivar ocultar guardar hide",
    "/fork": "bifurcar ramificar duplicar copia branch duplicate",
    "/btw": "pregunta temporal temporary",
    "/copy": "copiar respuesta clipboard",
    "/profile": "perfil perfiles companion personalidad",
    "/theme": "temas tema fondo mundos background worlds",
    "/language": "idioma español ingles english spanish cambiar interfaz",
    "/settings": "ajustes configuracion opciones banner color colores appearance",
    "/help": "ayuda comandos guia commands guide",
    "/exit": "salir cerrar quit",
    "/ambient": "animacion movimiento motion",
    "/effects": "efectos",
    "/setup": "configurar instalacion conectar ollama studio",
    "/model": "modelo modelos cambiar models",
    "/provider": "proveedor servidores",
    "/doctor": "diagnostico conexion connection chequeo revision checkup repair",
    "/status": "estado informacion",
    "/permissions": "permisos acceso approvals",
    "/privacy": "privacidad",
    "/offline": "internet red sinconexion",
    "/memory": "memoria recordar",
    "/remember": "recuerda recordar sobremi gustos preferencias personal about me",
    "/context": "contexto tokens lleno fijar excluir panel",
    "/library": "biblioteca documentos pdf word apuntes citas fuentes documents notes sources quotes",
    "/study": "estudiar tarjetas examen repasar repaso cuestionario flashcards exam review cards practice",
    "/research": "investigar investigacion fuentes comparar web wikipedia referencias sources compare references searxng reddit",
    "/tune": "rendimiento velocidad rapido lento recomendar performance speed slow",
    "/map": "mapa arquitectura estructura rutas dependencias impacto architecture routes",
    "/project": "proyecto carpeta folder",
    "/files": "archivos listar",
    "/commit": "guardar git confirmar save",
    "/branch": "rama ramas git worktree copia",
    "/read": "archivo leer abrir",
    "/plan": "planificar lectura",
    "/diff": "cambios revisar changes",
    "/pick": "elegir partes trozos hunks parts comment comentar",
    "/test": "pruebas probar tests",
    "/container": "contenedor maquina virtual aislar docker linux vm isolation",
    "/why": "origen porque motivo quien linea blame reason black box",
    "/replay": "repetir sesion pasos historia caja negra",
    "/away": "noche ausente cola planes largo night queue unattended batch energia",
    "/explain": "explicar entender aprender understand learn quiz pregunta",
    "/hints": "pistas ayuda aprender learn tutor guide",
    "/hook": "automatismo automatizar formateador formatter format automation regla",
    "/mcp": "conectar servidor herramientas externas tools servers",
    "/apply": "aplicar",
    "/undo": "deshacer revertir",
    "/redo": "rehacer recuperar",
    "/timeline": "historial versiones puntos punto linea tiempo comparar history versions checkpoint compare",
    "/restore": "restaurar recuperar version anterior original recover version",
    "/proof": "recibo comprobante evidencia comprobado receipt evidence verified proof",
    "/run": "ejecutar correr programa script",
    "/move": "mover renombrar archivo carpeta",
    "/delete": "borrar eliminar archivo",
    "/tasks": "tareas",
    "/goal": "objetivos meta",
}

EXAMPLES = {
    "/chats": "/chats pizza",
    "/history": "/history 1  or  /history search pizza",
    "/rename": "/rename Pizza ideas",
    "/resume": "/resume Pizza ideas",
    "/sessions": "/sessions search pizza",
    "/favorite": "/favorite 3",
    "/archive": "/archive 3",
    "/fork": "/fork 4",
    "/btw": "/btw How do rainbows form?",
    "/profile": "/profile Companion",
    "/settings": "/settings Banner",
    "/language": "/language es",
    "/theme": "/theme Aurora",
    "/help": "/help find a chat  or  /help all",
    "/ambient": "/ambient off",
    "/effects": "/effects off",
    "/offline": "/offline on",
    "/permissions": "/permissions ask",
    "/memory": "/memory project",
    "/context": "/context messages",
    "/remember": "/remember I study at night",
    "/map": "/map impact src/app.py",
    "/pick": "/pick app.py",
    "/commit": "/commit app.py",
    "/branch": "/branch new search-box",
    "/read": "/read README.md  (see /files)",
    "/refs": "/refs main",
    "/timeline": "/timeline save before the redesign",
    "/restore": "/restore index.html",
    "/proof": "/proof check 12",
    "/run": "/run main.py",
    "/move": "/move old.py src/new.py",
    "/delete": "/delete notes.txt",
    "/goal": "/goal new Add a search box",
    "/eval": "/eval case add",
    "/library": "/library ask What does chapter 2 say?",
    "/study": "/study new 10",
    "/research": "/research deep Is coffee healthy?",
    "/tune": "/tune setup",
    "/why": "/why src/app.py:12",
    "/replay": "/replay 3",
    "/away": "/away start 8 battery=30",
    "/explain": "/explain src/app.py",
    "/hints": "/hints on",
    "/hook": "/hook add ruff format {files}",
    "/container": "/container use python:3.14-slim",
}


def groups(commands):
    for label, words in GROUPS.items():
        names = ["/" + word for word in words.split() if "/" + word in commands]
        if names:
            yield label, names


# Spanish "resumir" and English "resume" would share a root and mean the opposite.
ROOTS = {"resumir": "summar", "resumen": "summar", "summary": "summar"}
# Longest first. Enough to join "buscar", "busca" and "buscando", or "chat" and "chats".
ENDINGS = """
    amientos imientos amiento imiento aciones iciones acion icion iendolo andolo iendo
    ando arlos arlas erlos erlas irlos irlas arlo arla erlo erla irlo irla arme erme irme
    aron ieron adas idas ados idos ada ida ado ido ations ation ings ing ions ion ers er
    ed ar ir es as os a e o s
"""
ENDS = ENDINGS.split()
MAX_QUERY = 120
# One example phrase that fits well counts more than words spread over several.
BEST = 0.75
# Below LEAST nothing is offered. Below DOUBT the words may be meant for the model.
LEAST = 0.25
DOUBT = 0.45
# An example made of one word this frequent, such as "chat", is not a request.
COMMON = 3.2
QUOTED = re.compile(r"[\"“«]([^\"“”«»]{2,60})[\"”»]")
FILE = re.compile(r"\b[\w-]+\.(?:[a-z]{1,4}|java|swift)\b", re.IGNORECASE)
# These two take the words to look for. The rest of a phrase never becomes input.
SEARCHES = ("/chats", "/history search")
ASK_MODEL = "To ask the model instead, send it as a message without the /."
NEEDS_PROJECT = "This needs a project. Switch with /profile Balanced."


def flat(text):
    """Fold case and accents. Callers keep the original text for arguments."""
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(c)
    )


def stem(word):
    if word in ROOTS:
        return ROOTS[word]
    for end in ENDS:
        if len(word) - len(end) >= 3 and word.endswith(end):
            return word[: -len(end)]
    return word


def words(text):
    return re.findall(r"[^\W_]+", text)


def terms(text):
    return [stem(w) for w in words(flat(text)) if w not in STOP]


@lru_cache(maxsize=1)
def index():
    """Build the vocabulary on the first phrase, never during startup."""
    kin = {}
    for line in SAME:
        family = {stem(word) for word in line.split()}
        for word in family:
            kin.setdefault(word, set()).update(family)
    entries = {}
    for text, asks in ASKS.items():
        phrases = [set(terms(ask)) for ask in asks.split(";")]
        whole = [frozenset(words(flat(ask))) for ask in asks.split(";")]
        name = text.strip()
        extra = set(terms(name[1:] + " " + KEYWORDS.get(name, "")))
        entries[text] = (phrases, extra.union(*phrases), whole)
    counts = {}
    for _, vocabulary, _ in entries.values():
        for word in vocabulary:
            counts[word] = counts.get(word, 0) + 1
    weight = {word: math.log(1 + len(entries) / n) for word, n in counts.items()}
    return kin, entries, weight


def close(a, b):
    """One slip in a short word, two in a long one. Swapped letters count once."""
    limit = 2 if len(a) > 6 else 1
    if abs(len(a) - len(b)) > limit:
        return False
    before, row = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            cost = min(row[j] + 1, current[j - 1] + 1, row[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        before, row = row, current
    return row[-1] <= limit


@lru_cache(maxsize=256)
def rank(query):
    """Score every action for a phrase. Return the unknown words apart."""
    kin, entries, weight = index()
    asked, unknown, missed = {}, [], 0
    for raw in words(query):
        word = flat(raw)
        if word in STOP:
            continue
        root = stem(word)
        forms = {root: 1.0}
        forms.update((other, 0.7) for other in kin.get(root, ()) if other != root)
        forms = {form: value for form, value in forms.items() if form in weight}
        if not forms and len(root) > 3:
            forms = {
                other: 0.6
                for other in weight
                if len(other) > 3
                and other[0] == root[0]
                and (other.startswith(root) or len(root) > 4 and close(root, other))
            }
        if forms:
            asked[root] = forms
        elif root in kin:
            missed += 1
        else:
            unknown.append(raw)
    said = frozenset(words(flat(query)))
    scale = {
        root: max(weight[form] * value for form, value in forms.items())
        for root, forms in asked.items()
    }
    total = sum(scale.values()) or 1
    known = math.sqrt(len(asked) / max(1, len(asked) + len(unknown) + missed))
    found = []
    for order, (text, (phrases, vocabulary, whole)) in enumerate(entries.items()):
        cover = {
            root: value
            for root, forms in asked.items()
            if (value := max((forms.get(word, 0) for word in vocabulary), default=0))
        }
        # Questions such as "what is this" are made of words the search skips.
        same = max(len(said & ask) / len(said | ask) for ask in whole)
        best = 0
        for ask in phrases if cover else ():
            if len(ask) == 1 and weight[next(iter(ask))] < COMMON:
                continue
            hit = 0
            used = set()
            for root, forms in asked.items():
                value = max((forms.get(word, 0) for word in ask), default=0)
                if value:
                    hit += scale[root] * value
                    used.update(word for word in ask if word in forms)
            if hit:
                rest = sum(weight[word] for word in ask - used)
                best = max(best, hit / (total + 0.35 * rest))
        spread = sum(scale[root] * value for root, value in cover.items()) / total
        score = BEST * best + (1 - BEST) * spread
        if text not in SEARCHES or missed or len(cover) < len(asked):
            # Words nobody uses for an action are usually a subject, not a request.
            score *= known
        if same >= 0.5:
            score += same
        if score >= LEAST:
            found.append((-score, order, text))
    return tuple((text, -score) for score, _, text in sorted(found)), tuple(unknown)


def command(text):
    return text.partition(" ")[0]


def phrase(commands, query, limit=3, subject=True):
    """Suggest up to three actions for a phrase. Names of other profiles stay out."""
    query = query.strip()
    if not query or len(query) > MAX_QUERY or "/" in query or not query.isprintable():
        return []
    quoted = QUOTED.search(query)
    if quoted:
        # Quoted words are what to look for, never part of the request.
        words_left = " ".join((query[: quoted.start()] + query[quoted.end() :]).split())
        others = phrase(commands, words_left, limit) if words_left else []
        others = [text for text in others if command(text) != "/chats"]
        return ["/chats " + quoted[1].strip(), *others][:limit]
    ranked, unknown = rank(query)
    floor = ranked[0][1] * 0.55 if ranked else 0
    found = []
    for text, score in ranked:
        if score < floor or len(found) == limit:
            break
        if command(text.strip()) not in commands:
            continue
        if text in SEARCHES and unknown:
            text += " " + remembered(query, unknown)
        found.append(text)
    name = FILE.search(query) if "/read" in commands else None
    if name:
        others = [text for text in found if text != "/read "]
        found = ["/read " + name[0], *others][:limit]
    # A phrase that is mostly a subject may be something the person wrote once.
    listed = any(command(text) == "/chats" for text in found)
    if subject and unknown and not (name or listed) and unsure(query):
        found = ["/chats " + remembered(query, unknown), *found][:limit]
    return found


def unsure(query):
    """Tell whether the words may be a question for the model, not for the help."""
    ranked, _ = rank(query.strip().lstrip("/"))
    return not ranked or ranked[0][1] < DOUBT


def remembered(query, unknown):
    """Keep the last words nobody uses for an action, if they were side by side."""
    last = unknown[-1]
    run = [last]
    raw = words(query)
    at = len(raw) - 1 - raw[::-1].index(last)
    while at and raw[at - 1] in unknown:
        at -= 1
        run.insert(0, raw[at])
    return " ".join(run)


def elsewhere(commands, query):
    """Tell whether the best action exists but needs a project profile."""
    query = query.strip().lstrip("/")
    if not query or len(query) > MAX_QUERY or "/" in query:
        return False
    ranked, _ = rank(query)
    return bool(ranked) and command(ranked[0][0].strip()) not in commands


def describe(commands, text):
    if text.startswith("/history search"):
        return DOES["/history search"]
    return DOES.get(text) or commands[command(text.strip())]


def example(text):
    """Return something to type. A complete suggestion is its own example."""
    text = text.strip()
    if text == "/history search":
        return text + " pizza"
    if text in DOES or " " in text:
        return text
    return EXAMPLES.get(text, "")


def choices(commands, text):
    """List what the menu offers. A known command keeps its arguments as typed."""
    name, space, rest = text.partition(" ")
    if space and (name[1:] in KNOWN or name == "/proyecto"):
        if name == "/help" and len(rest.split()) > 1:
            return phrase(commands, rest)
        return []
    return matches(commands, text)


def matches(commands, query, subject=False):
    """Rank names, then keywords, then the way people ask for each action."""
    query = query.strip().lstrip("/").strip()
    word = flat(query)
    if len(word.split()) > 1:
        # An unknown command with arguments may still be a typo of its name.
        return phrase(commands, query) or (
            [] if "/" in query else typos(commands, "/" + word.split()[0])
        )
    if len(word) > 40:
        return []
    ordered = [name for _, names in groups(commands) for name in names]
    known = set(ordered)
    ordered.extend(name for name in commands if name not in known)
    if not word:
        return ordered
    prefix = "/" + word
    direct = [name for name in ordered if name.startswith(prefix)]
    if prefix in direct:
        direct.remove(prefix)
        direct.insert(0, prefix)
    if len(word) < 3:
        return direct
    related = [
        name
        for name in ordered
        if name not in direct
        and any(value.startswith(word) for value in KEYWORDS.get(name, "").split())
    ]
    if direct or related:
        return direct + related
    near = typos(ordered, prefix)
    # A mistyped name with a dash or a number is not a word to look for.
    if near or not word.isalpha():
        return near
    return phrase(commands, query, subject=subject)


def typos(names, prefix):
    return difflib.get_close_matches(prefix, list(names), n=3, cutoff=0.74)


def quick_start(project):
    lines = [
        "Getting started · just write what you want",
        "  Why is the sky blue?        The AI answers",
        "  search the web for bees     Looks and cites",
        "  I want to study my notes    Makes cards",
        "  change the theme            Opens it",
        "  It asks before it does anything.",
        "",
        "  The same with commands · type / to see them",
        "  /chats     Find chats by words you wrote",
        "  /new       Start another chat",
        "  /research  Look for answers on the web",
        "  /library   Ask your own documents",
        "  /study     Learn with cards and exams",
        "  /setup     Connect LM Studio or Ollama",
    ]
    if project:
        lines += [
            "  /files     See project files",
            "  /diff      Review suggested edits",
        ]
    lines += [
        "  /profile   Switch profiles",
        "  /exit      Save and quit",
        "",
        "  Not sure? Say it in your own words, in English or Spanish.",
        "  /help find a chat",
        "",
        "  /help chats   Find and name chats",
        "  /help topics  Offline guides",
        "  /help all     All commands by task",
    ]
    return [t(line) for line in lines]
