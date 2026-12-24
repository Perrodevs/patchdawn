"""Offline command discovery. Suggestions never dispatch a command."""

import difflib
import unicodedata

# Keep common actions close together in both the slash menu and /help all.
GROUPS = {
    "Conversations": "chats history resume new rename sessions btw copy",
    "Preferences": "profile theme settings help ambient effects exit",
    "Models": "setup model provider doctor fit eval benchmark",
    "Session": "status permissions privacy offline context compact memory activity resources",
    "Project": "project files read finder git commit branch index refs deps rules languages workspace",
    "Changes": "plan diff pick why replay test container check web review apply discard pause undo backups rewind batch export",
    "Tasks": "goal away tasks continue cancel rollback",
    "Agents and servers": "agents team parallel fleet nodes monitor route router",
    "Extensions": "skills skill explain hints hook plugins plugin mcp",
}

# Keywords are for discovery only. Even an exact keyword needs confirmation.
KEYWORDS = {
    "/chats": "buscar ver conversaciones conversacion charla chats saved find search",
    "/history": "historial mensajes mensaje messages",
    "/resume": "continuar reabrir recuperar ultimo retomar reopen last",
    "/new": "nuevo nueva empezar start",
    "/rename": "nombre titulo renombrar llamar name title",
    "/btw": "pregunta temporal temporary",
    "/copy": "copiar respuesta clipboard",
    "/profile": "perfil perfiles companion personalidad",
    "/theme": "temas tema fondo mundos background worlds",
    "/settings": "ajustes configuracion opciones banner color colores appearance",
    "/help": "ayuda comandos guia commands guide",
    "/exit": "salir cerrar quit",
    "/ambient": "animacion movimiento motion",
    "/effects": "efectos",
    "/setup": "configurar instalacion conectar ollama studio",
    "/model": "modelo modelos cambiar models",
    "/provider": "proveedor servidores",
    "/doctor": "diagnostico conexion connection",
    "/status": "estado informacion",
    "/permissions": "permisos acceso approvals",
    "/privacy": "privacidad",
    "/offline": "internet red sinconexion",
    "/memory": "memoria recordar",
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
    "/tasks": "tareas",
    "/goal": "objetivos meta",
}

EXAMPLES = {
    "/chats": "/chats pizza",
    "/history": "/history 1  or  /history search pizza",
    "/rename": "/rename Pizza ideas",
    "/resume": "/resume Pizza ideas",
    "/sessions": "/sessions search pizza",
    "/btw": "/btw How do rainbows form?",
    "/profile": "/profile Companion",
    "/settings": "/settings Banner",
    "/theme": "/theme Original",
    "/help": "/help chats  or  /help all",
    "/ambient": "/ambient off",
    "/effects": "/effects off",
    "/offline": "/offline on",
    "/permissions": "/permissions ask",
    "/memory": "/memory project",
    "/context": "/context summary",
    "/pick": "/pick app.py",
    "/commit": "/commit app.py",
    "/branch": "/branch new search-box",
    "/read": "/read README.md  (see /files)",
    "/refs": "/refs main",
    "/goal": "/goal new Add a search box",
    "/eval": "/eval show 1",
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


def matches(commands, query):
    """Rank names before keywords. Never search arguments or other profiles."""
    query = query.strip().lstrip("/").casefold()
    if len(query) > 40:
        return []
    word = "".join(
        c for c in unicodedata.normalize("NFD", query) if not unicodedata.combining(c)
    )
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
    return difflib.get_close_matches(prefix, ordered, n=3, cutoff=0.74)


def quick_start(project):
    lines = [
        "Getting started · type a message or / for commands",
        "  /chats     Find chats by words you wrote",
        "  /history   Read this chat",
        "  /new       Start another chat",
        "  /rename    Give this chat a name",
        "  /setup     Connect LM Studio or Ollama",
        "  /theme     Preview backgrounds",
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
        "  /help chats   Find and name chats",
        "  /help topics  Offline guides",
        "  /help all     All commands by task",
    ]
    return lines
