#!/usr/bin/env python3
import difflib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from providers import CLOUD, LOCAL, Model, endpoint, models, propose
from runner import suites, test
from storage import Store, home
from terminal_ui import Terminal
from workspace import PROTECTED, SECRET, clean, read, reverse, snapshot, validate

COMMANDS = {
    "/project": "Cambiar de carpeta en Finder",
    "/status": "Ver proyecto, modelo y cambios pendientes",
    "/files": "Listar archivos disponibles",
    "/read": "Incluir un archivo en el chat · /read ruta [línea]",
    "/git": "Consultar cambios de Git",
    "/model": "Elegir modelo del proveedor actual",
    "/provider": "Cambiar de proveedor",
    "/plan": "Activar solo lectura",
    "/workspace": "Elegir edición aislada o directa",
    "/test": "Ejecutar pruebas en copia restringida",
    "/diff": "Revisar propuestas · opcionalmente indica un archivo",
    "/apply": "Integrar propuestas · admite nombre de archivo",
    "/discard": "Descartar propuestas · admite nombre de archivo",
    "/undo": "Deshacer el último cambio · admite nombre de archivo",
    "/backups": "Ver cambios reversibles de este proyecto",
    "/sessions": "Ver conversaciones guardadas del proyecto",
    "/resume": "Recuperar una sesión · /resume número",
    "/history": "Consultar historial local · /history número",
    "/new": "Abrir una conversación nueva",
    "/help": "Ver comandos · Tab completa",
    "/exit": "Guardar y salir",
}
HELP = "  ".join(COMMANDS)

PICK_PROJECT = """
activate
try
    set chosenFolder to choose folder with prompt "Continuum Code — Elige la carpeta de tu proyecto"
    return POSIX path of chosenFolder
on error number -128
    return ""
end try
"""


def yes(question):
    return input(question + " [s/N] ").strip().lower() in ("s", "sí", "si")


def choose_project():
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", PICK_PROJECT],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise ValueError(
            "No se pudo abrir el selector de macOS. "
            + os.fsdecode(result.stderr).strip()
        )
    # Strip only osascript's line ending. Spaces are valid in a folder name.
    path = os.fsdecode(result.stdout.removesuffix(b"\n"))
    if not path:
        return None
    if not Path(path).is_absolute():
        raise ValueError("El selector no devolvió una carpeta válida.")
    return Path(path)


def changes(files, edits):
    if not isinstance(edits, list) or len(edits) > 8:
        raise ValueError("Se admiten hasta ocho reemplazos por intento.")
    updated = files.copy()
    for edit in edits:
        if not isinstance(edit, dict) or not all(
            isinstance(edit.get(k), str) for k in ("file", "before", "after")
        ):
            raise ValueError("Propuesta incompleta.")
        name, old, new = (edit[k] for k in ("file", "before", "after"))
        if (
            name not in files
            or PROTECTED.search(name)
            or not old
            or not new.strip()
            or old == new
        ):
            raise ValueError("Propuesta no válida o archivo protegido.")
        text = updated[name]
        if "\r\n" in text:
            old, new = (
                s.replace("\r\n", "\n").replace("\n", "\r\n") for s in (old, new)
            )
        if text.count(old) != 1:
            raise ValueError("El fragmento no coincide una sola vez. Revisa /diff.")
        replacement = text.replace(old, new, 1)
        if (
            len(replacement.encode()) > 100000
            or SECRET.search(replacement)
            or clean(replacement.replace("\r\n", "\n"))
            != replacement.replace("\r\n", "\n")
        ):
            raise ValueError(
                "Contenido restringido, demasiado grande o posible secreto."
            )
        updated[name] = replacement
    return updated


def show_diff(name, old, new):
    for line in difflib.unified_diff(
        old.splitlines(True), new.splitlines(True), name, name
    ):
        print(clean(line.rstrip("\n")))
        if not line.endswith("\n"):
            print("  ↳ sin salto final")


def pick_model(provider):
    if provider in LOCAL:
        names = models(provider)
        for i, name in enumerate(names, 1):
            print(f"  {i}  {clean(name)}")
        choice = input("Modelo [Enter cancela] › ").strip()
        return (
            Model(provider, names[int(choice) - 1])
            if choice.isdigit() and 1 <= int(choice) <= len(names)
            else None
        )
    dest, key = endpoint(provider)
    print(
        "  Externo ·", dest.netloc, "·", key, "· se pedirá permiso antes de cada envío"
    )
    name = input("Identificador de modelo [Enter cancela] › ").strip()
    if name and not re.fullmatch(r"[\w./:-]{1,150}", name):
        raise ValueError("Modelo no válido.")
    return Model(provider, name) if name else None


class Session:
    def __init__(self, root):
        self.root = root.resolve()
        self.model = Model()
        self.mode = "aislado"
        self.history = []
        self.reset()
        self.store = Store(self.root)
        self.undo = list(self.store.active())

    def reset(self):
        self.base = snapshot(self.root)
        self.files = self.base.copy()

    def pending(self):
        return {
            n: [self.base[n], v] for n, v in self.files.items() if v != self.base[n]
        }

    def save(self):
        self.store.save(self.history, self.pending())

    def log(self, role, text):
        self.history.append({"role": role, "content": text})

    def review(self, name=""):
        items = self.pending()
        if name:
            if name not in items:
                raise ValueError("Ese archivo no tiene propuesta pendiente.")
            return {name: items[name]}
        return items

    def diff(self, name=""):
        items = self.review(name)
        for path, (old, new) in items.items():
            show_diff(path, old, new)
        if not items:
            print("  Sin propuestas pendientes.")
        return bool(items)

    def apply(self, name=""):
        if self.mode == "plan":
            raise ValueError("Modo plan. Usa /workspace para editar.")
        items = self.review(name)
        for path, (old, _) in items.items():
            validate(self.root, path, old)
        self.save()
        for path, (old, new) in items.items():
            self.store.commit(path, old, new)
            self.base[path] = new
            self.undo = list(self.store.active())
            self.log("assistant", "Aplicado en el original · " + path)
            self.save()
            print("  ✓ Aplicado", clean(path))

    def revert(self, name):
        if self.mode == "plan" or self.pending():
            raise ValueError(
                "Usa /workspace para salir del plan y resuelve las propuestas pendientes."
            )
        entry = next(
            (e for e in self.store.active() if not name or name == e["name"]), None
        )
        if not entry:
            print("  Sin cambios para deshacer.")
            return
        path = entry["name"]
        current = read(self.root, path)
        if SECRET.search(current):
            raise ValueError("Archivo con datos sensibles. Revisa manualmente.")
        restored = reverse(entry["old"], entry["new"], current)
        show_diff(path, current, restored)
        if yes("¿Deshacer el último cambio en " + path + "?"):
            self.store.commit(path, current, restored, entry["id"])
            self.reset()
            self.undo = list(self.store.active())
            self.log("assistant", "Deshecho · " + path)
            self.save()
            print("  ✓ Deshecho", path)

    def check(self):
        passed, log = test(self.files)
        print(
            "  ✓ Pruebas superadas"
            if passed
            else "  × Verificación fallida o incompleta"
        )
        self.log(
            "assistant", ("OK" if passed else "FALLO") + " · pruebas en copia\n" + log
        )
        self.save()
        return passed, log

    def run(self, task):
        if self.pending():
            raise ValueError(
                "Revisa /diff y usa /apply o /discard antes de otra tarea."
            )
        self.reset()
        error = ""
        approved = False
        started = time.monotonic()
        for i in range(3):
            print(f"  Intento {i + 1}/3 · {self.mode}")
            try:
                instruction = (
                    "Solo analiza y da un plan sin editar. "
                    if self.mode == "plan"
                    else ""
                ) + task
                result = propose(
                    self.model, self.files, self.history, instruction, error
                )
            except PermissionError:
                self.model = Model()
                print("  Envío cancelado. Volviste a LM Studio local.")
                return
            self.log("user", task if not error else "Reintento tras fallo")
            if result.get("context"):
                self.log(
                    "user",
                    "Fragmentos leídos en este turno · datos\n" + result["context"],
                )
            print("  " + clean(result["reply"]))
            self.log("assistant", result["reply"])
            self.save()
            edits = result.get("edits")
            if edits is None:
                edits = [result] if result.get("file") else []
            if self.mode == "plan" and edits:
                print("  Solo lectura. No se aplicaron ediciones.")
            if not edits or self.mode == "plan":
                break
            self.files = changes(self.files, edits)
            self.log(
                "assistant", "Propuesta · " + json.dumps(edits, ensure_ascii=False)
            )
            self.save()
            if not self.diff():
                break
            if self.mode == "directo":
                self.apply()
            runners = suites(self.files)
            if not runners:
                print("  Sin pruebas compatibles. Cambio sin verificar.")
                break
            if not approved:
                approved = yes(
                    "¿Ejecutar "
                    + " y ".join(runners)
                    + " en copia restringida hasta 3 veces para esta tarea?"
                )
                if not approved:
                    print("  Verificación pendiente. Puedes usar /test.")
                    break
            passed, log = self.check()
            if passed:
                break
            error = (
                "\nPrevious fix failed. Fix the current files. Last failure:\n"
                + log[-850:]
            )
        print(f"  {time.monotonic() - started:.1f} s · {i + 1} intento(s)")
        if self.pending() and yes("¿Integrar el cambio en el original?"):
            self.apply()
        elif self.pending():
            print("  Original intacto · /diff, /apply o /discard [archivo]")

    def change_project(self):
        if self.pending():
            raise ValueError(
                "Hay cambios pendientes. Usa /apply o /discard antes de cambiar de proyecto."
            )
        selected = choose_project()
        if selected is None or selected.resolve() == self.root:
            print("Sigues en", clean(self.root))
            return
        if self.undo and not yes(
            "El historial de /undo se queda en esta carpeta. ¿Cambiar?"
        ):
            return
        other = Session(selected)
        if self.model.provider in LOCAL:
            other.model = self.model
        self.store.db.close()
        self.__dict__.update(other.__dict__)
        self.welcome()

    def welcome(self):
        import readline

        readline.clear_history()
        Terminal().welcome(self)
        if self.store.sessions() and self.store.id is None:
            print("  /resume    Retomar última sesión · /sessions para elegir")

    def resume(self, arg):
        if self.pending():
            raise ValueError("Resuelve las propuestas pendientes antes de reanudar.")
        sessions = self.store.sessions()
        if not sessions and not arg:
            print("  Sin sesiones anteriores.")
            return
        self.reset()
        self.history, items = self.store.load(int(arg) if arg else sessions[0]["id"])
        self.mode = "aislado"
        self.model = Model()
        for name, (old, new) in items.items():
            if self.base.get(name) == new:
                print("  El cambio ya está en disco ·", clean(name))
                continue
            if self.base.get(name) != old:
                print("  Conflicto externo ·", clean(name), "· integración bloqueada")
            self.base[name] = old
            self.files[name] = new
        self.welcome()
        print(f"  Sesión {self.store.id} · {len(self.history)} entradas · /history")
        for item in reversed(self.history):
            if item["role"] == "assistant":
                print("  Último resultado ·", clean(item["content"])[:350])
                break
        if self.pending():
            print("  Propuestas recuperadas · /diff para revisar")

    def command(self, line):
        if not line.startswith("/"):
            self.run(line)
            return
        cmd, _, arg = line.partition(" ")
        arg = arg.strip()
        if cmd == "/help":
            for key, text in COMMANDS.items():
                print("  " + key.ljust(13) + text)
        elif cmd in ("/project", "/proyecto"):
            self.change_project()
        elif cmd == "/status":
            print(
                clean(self.root),
                self.mode,
                self.model.provider,
                clean(self.model),
                len(self.files),
                "archivos de texto ·",
                len(self.pending()),
                "pendientes",
            )
        elif cmd == "/files":
            print(clean("\n".join(self.files)) or "No hay archivos compatibles.")
        elif cmd == "/git":
            git = Path("/opt/homebrew/bin/git")
            if not git.is_file():
                git = Path("/usr/bin/git")
            profile = (
                "(version 1)(allow default)(deny network*)(deny file-write*)"
                '(allow file-write* (literal "/dev/null"))'
                "(deny process-fork)(deny process-exec)(allow process-exec (literal "
                + json.dumps(str(git.resolve()))
                + "))"
            )
            result = subprocess.run(
                [
                    "/usr/bin/sandbox-exec",
                    "-p",
                    profile,
                    str(git.resolve()),
                    "--no-optional-locks",
                    "-c",
                    "core.fsmonitor=false",
                    "-c",
                    "core.untrackedCache=false",
                    "status",
                    "--short",
                    "--branch",
                    "--ignore-submodules=all",
                ],
                cwd=self.root,
                env={
                    "PATH": "/usr/bin:/bin",
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": "/dev/null",
                    "GIT_TERMINAL_PROMPT": "0",
                },
                capture_output=True,
                timeout=5,
                check=False,
            )
            print(
                clean(result.stdout.decode(errors="replace"))[:5000]
                if result.returncode == 0
                else "Git no disponible en este proyecto."
            )
        elif cmd == "/read":
            if not self.pending():
                self.reset()
            name, sep, number = arg.rpartition(" ")
            if arg in self.files or not sep or not number.isdigit():
                name, number = arg, "1"
            if name not in self.files or int(number) < 1:
                raise ValueError("Usa /read ruta [línea] con un nombre de /files.")
            excerpt = "".join(self.files[name].splitlines(True)[int(number) - 1 :])[
                :1800
            ]
            if not excerpt:
                raise ValueError("Sin contenido en esa línea.")
            text = f"Fragmento de {name} desde línea {number}\n" + excerpt
            print(clean(text))
            self.log("user", text)
            self.save()
        elif cmd in ("/model", "/provider"):
            provider = self.model.provider
            if cmd == "/provider":
                names = list(LOCAL) + list(CLOUD)
                for i, name in enumerate(names, 1):
                    print(f"  {i}  {name} ·", "local" if name in LOCAL else "externo")
                choice = input("Proveedor [Enter cancela] › ").strip()
                if not choice.isdigit() or not 1 <= int(choice) <= len(names):
                    return
                provider = names[int(choice) - 1]
            selected = pick_model(provider)
            if selected:
                self.model = selected
                print("  Modelo ·", provider, clean(selected))
        elif cmd in ("/workspace", "/plan"):
            if self.pending():
                raise ValueError("Primero usa /apply o /discard.")
            self.mode = (
                "plan"
                if cmd == "/plan"
                else "directo"
                if yes(
                    "¿Autorizar edición directa de archivos en "
                    + clean(self.root)
                    + " durante esta sesión?"
                )
                else "aislado"
            )
        elif cmd == "/diff":
            self.diff(arg)
        elif cmd == "/discard":
            items = self.review(arg)
            if items and yes("¿Descartar las propuestas seleccionadas?"):
                for name in items:
                    self.files[name] = self.base[name]
                self.log("assistant", "Propuestas descartadas · " + ", ".join(items))
                self.save()
                if not self.pending():
                    self.reset()
        elif cmd == "/apply":
            if self.diff(arg) and yes("¿Aplicar al original?"):
                self.apply(arg)
        elif cmd == "/undo":
            self.revert(arg)
        elif cmd == "/backups":
            for entry in self.store.active():
                print(entry["id"], clean(entry["name"]))
        elif cmd == "/new":
            if self.pending():
                raise ValueError(
                    "Primero usa /apply o /discard. /exit conserva la propuesta."
                )
            self.reset()
            self.store.id = None
            self.history = []
            self.mode = "aislado"
            self.model = Model()
            self.welcome()
        elif cmd == "/sessions":
            for row in self.store.sessions():
                history = json.loads(row["history"])
                first = next((m["content"] for m in history if m["role"] == "user"), "")
                print(
                    row["id"],
                    time.strftime("%d/%m %H:%M", time.localtime(row["updated"])),
                    clean(first)[:70],
                    "·",
                    len(json.loads(row["pending"])),
                    "pendientes",
                )
        elif cmd == "/resume":
            self.resume(arg)
        elif cmd == "/history":
            for i, item in enumerate(self.history, 1):
                if not arg or str(i) == arg:
                    print(
                        i,
                        item["role"],
                        clean(item["content"]) if arg else clean(item["content"])[:120],
                    )
        elif cmd == "/test":
            if not self.pending():
                self.reset()
            runners = suites(self.files)
            if not runners:
                print("  Sin pruebas de unittest o Node compatibles.")
            elif yes("¿Ejecutar " + " y ".join(runners) + " en copia restringida?"):
                self.check()
        else:
            print("Comando desconocido. Usa /help.")


def start_session():
    cwd = Path.cwd().resolve()
    current = cwd if cwd not in (Path.home(), Path("/")) else None
    preference = home() / "project.txt"
    favorite = (
        Path(preference.read_text().rstrip("\n")) if preference.is_file() else None
    )
    if favorite and not favorite.is_dir():
        favorite = None
    while True:
        Terminal().picker(current, favorite)
        choice = input("  Proyecto › ").strip().lower()
        try:
            if choice == "" and favorite:
                root = favorite
            elif choice in ("", "1", "f"):
                root = choose_project()
                if root is None:
                    continue
            elif choice == "2" and current:
                root = current
            elif choice in ("q", "/exit"):
                return None
            else:
                print("Pulsa F para elegir una carpeta.")
                continue
            return Session(root)
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(clean(exc))


def main():
    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stdout.isatty():
        print(
            "Solo interactivo. Abre una terminal y escribe continuum.", file=sys.stderr
        )
        return 2
    import readline

    readline.set_history_length(100)
    try:
        s = start_session()
    except (EOFError, KeyboardInterrupt):
        return 0
    if s is None:
        return 0
    readline.set_completer(
        lambda text, i: next(
            iter([cmd for cmd in COMMANDS if cmd.startswith(text)][i:]), None
        )
    )
    readline.set_completer_delims(" ")
    readline.parse_and_bind(
        "bind ^I rl_complete"
        if getattr(readline, "backend", "") == "editline"
        else "tab: complete"
    )
    try:
        return chat(s)
    finally:
        s.store.db.close()


def chat(s):
    s.welcome()
    while True:
        try:
            line = Terminal().prompt(s.mode)
            if line == "/exit":
                return 0
            if line:
                s.command(line)
        except EOFError:
            return 0
        except KeyboardInterrupt:
            print("\nCancelado. Revisa /diff o /undo.")
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            sqlite3.Error,
            subprocess.SubprocessError,
        ) as exc:
            print("  ×", clean(exc)[:450] or "Sin respuesta. Revisa /provider.")


if __name__ == "__main__":
    sys.exit(main())
