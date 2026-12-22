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

from context_window import (
    Budget,
    active,
    condense,
    percentage,
    projected,
    search_history,
    show_summary,
)
from exclusions import Exclusions, canonical
from mcp_client import Client
from mcp_commands import ACTIONS, mcp_command
from onboarding import doctor, preferred_model, remember_model
from parallel_edits import parallel_command
from plugins import complete as plugin_complete
from plugins import plugin_command
from procedures import names as skill_names
from procedures import skill_command
from providers import (
    CLOUD,
    LOCAL,
    Model,
    endpoint,
    excerpts,
    models,
    propose,
    system_message,
)
from review import review_command
from runner import describe_suites, suites, test
from storage import Store, home
from subagents import ACTIONS as AGENT_ACTIONS
from subagents import agents_command
from team import apply_question, fingerprint, latest_check, team_command
from terminal_ui import Terminal
from web_assets import missing_assets, normalize_links, split_page
from workspace import (
    PROTECTED,
    SECRET,
    clean,
    read,
    reverse,
    safe_name,
    snapshot,
    validate,
)

COMMANDS = {
    "/team": "Coordinar una corrección · /team pair para dos archivos",
    "/parallel": "Dos ediciones locales en paralelo con vista previa conjunta",
    "/review": "Revisar una propuesta con otro modelo · /review archivo",
    "/agents": "Revisión y diseño de pruebas con subagentes locales",
    "/plugins": "Listar plugins del proyecto",
    "/plugin": "Instalar y usar extensiones locales · /plugin demo",
    "/mcp": "Conectar herramientas locales · /mcp demo",
    "/skills": "Listar habilidades incluidas y personales",
    "/skill": "Usar una habilidad · /skill revisar [archivo]",
    "/setup": "Elegir y recordar un modelo local",
    "/doctor": "Diagnosticar el servidor, el modelo y las pruebas",
    "/project": "Cambiar de carpeta en Finder",
    "/status": "Ver proyecto, modelo y cambios pendientes",
    "/context": "Ver uso y reserva · /context resumen",
    "/compact": "Resumir sin borrar el historial",
    "/permissions": "Cambiar permisos de edición · /workspace",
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
    "/history": "Historial · /history número · /history buscar texto",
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
    existing = {canonical(n) for n in files}
    directories = {
        canonical(str(folder)) for name in files for folder in Path(name).parents
    }
    for edit in edits:
        if not isinstance(edit, dict) or not all(
            isinstance(edit.get(k), str) for k in ("file", "before", "after")
        ):
            raise ValueError("Propuesta incompleta.")
        name, old, new = (edit[k] for k in ("file", "before", "after"))
        if (
            not safe_name(name)
            or PROTECTED.search(name)
            or not new.strip()
            or old == new
        ):
            raise ValueError("Propuesta no válida o archivo protegido.")
        if not old:
            parents = {canonical(str(folder)) for folder in Path(name).parents}
            if (
                canonical(name) in existing
                or canonical(name) in directories
                or parents.intersection(existing)
            ):
                raise ValueError(
                    f"{name} ya existe. Se requiere una edición específica."
                )
            existing.add(canonical(name))
            directories.update(parents)
            replacement = new
        else:
            if name not in updated:
                raise ValueError("El archivo a editar no está disponible.")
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
    if len(updated) > 1500 or sum(map(len, updated.values())) > 8000000:
        raise ValueError("La propuesta supera el límite de tamaño del proyecto.")
    return updated


def show_diff(name, old, new):
    for line in difflib.unified_diff(
        (old or "").splitlines(True),
        (new or "").splitlines(True),
        name if old is not None else "/dev/null",
        name if new is not None else "/dev/null",
    ):
        print(clean(line.rstrip("\n")))
        if not line.endswith("\n"):
            print("  ↳ sin salto final")


def pick_model(provider, *, exclude=None):
    if provider in LOCAL:
        names = [n for n in models(provider) if Model(provider, n) != exclude]
        if not names and exclude:
            print("  No hay otro modelo disponible en ese servidor.")
            return None
        if not names:
            print(
                "  No se encontraron modelos de chat. Carga uno en el servidor y usa /setup."
            )
            return None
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
        self.mcp = Client()
        self.agent_report = None
        self.root = root.resolve()
        self.model = preferred_model()
        self.mode = "aislado"
        self.history = []
        self.prompt_tokens = None
        self.interactive = False
        self.reset()
        self.store = Store(self.root)
        self.undo = list(self.store.active())

    def choose_mode(self):
        self.mode = "aislado"
        while True:
            choice = Terminal().workspace()
            if choice in ("", "1", "a", "aislado"):
                return
            if choice in ("2", "local", "l", "directo"):
                if yes(
                    "¿Autorizar edición directa de archivos en "
                    + clean(self.root)
                    + " durante esta sesión?"
                ):
                    self.mode = "directo"
                return
            if choice in ("3", "p", "plan"):
                self.mode = "plan"
                return
            print("  Elige 1, 2 o 3.")

    def context_status(self, detail=False, manual=False):
        limits = Budget.for_model(self.model)
        excerpt = ""
        if self.model.provider in LOCAL:
            excerpt, _ = excerpts(self.files, "", "", limits)
        system = system_message(excerpt)
        fixed = projected([], limits, system)
        try:
            if condense(self.history, limits, limits.capacity - fixed, manual):
                self.save()
            elif manual:
                print("  La conversación ya es breve. Se conserva completa.")
        except ValueError as exc:
            print("  ×", clean(exc))
        used = fixed + limits.cost(active(self.history))
        percent = percentage(used, limits.capacity)
        if detail:
            print(
                f"  Contexto usado ~{percent}% · ~{used} de {limits.capacity} tokens de entrada · ~{max(0, limits.capacity - used)} libres"
            )
            print(
                f"  Sistema y selección prevista ~{fixed} · conversación ~{used - fixed} · Entradas activas {len(active(self.history))}"
            )
            print(
                f"  Ventana {limits.window} ({'detectada' if limits.detected else 'estimada'}) · respuesta {limits.reserve} · margen {limits.window - limits.reserve - limits.capacity}"
            )
            print(
                "  Estimación previa al mensaje. El texto y los archivos elegidos pueden variar."
            )
            if self.prompt_tokens is not None:
                print(
                    f"  Última entrada reportada por el modelo · {self.prompt_tokens} tokens"
                )
            print(
                f"  Resúmenes guardados {sum(bool(i.get('checkpoint')) for i in self.history)} · /history conserva los originales"
            )
        return percent

    def reset(self):
        self.base = snapshot(self.root)
        self.files = self.base.copy()

    def pending(self):
        return {
            n: [self.base.get(n), v]
            for n, v in self.files.items()
            if v != self.base.get(n)
        }

    def save(self):
        self.store.save(self.history, self.pending())

    def log(self, role, text, **metadata):
        self.history.append({"role": role, "content": text, **metadata})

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

    def stage_plugin(self, plugin, command, path, old, new):
        if self.pending() or self.mode == "plan":
            raise ValueError(
                "Se requiere un modo de edición sin propuestas pendientes."
            )
        # Refresh only the authorized file. Integration rechecks the original on disk.
        validate(self.root, path, old)
        base = {**self.base, path: old}
        self.files = changes(base, [{"file": path, "before": old, "after": new}])
        self.base = base
        self.log("assistant", f"Propuesta del plugin {plugin} · {command} · {path}")
        self.history[-1]["implementation"] = None
        try:
            self.save()
        except BaseException:
            self.history.pop()
            self.files = self.base.copy()
            raise
        self.diff(path)
        print("  Original intacto · /apply para integrar o /discard para descartar")

    def apply(self, name=""):
        if self.mode == "plan":
            raise ValueError("Modo plan. Usa /workspace para editar.")
        items = self.review(name)
        for path, (old, _) in items.items():
            validate(self.root, path, old)
        self.save()
        for path, (old, new) in items.items():
            try:
                self.store.commit(path, old, new)
            finally:
                # Ctrl+C may arrive after the file replacement. Use the same
                # durable acknowledgement for normal and interrupted writes.
                event = self.store.applied_event()
                if event:
                    self.base[path] = new
                    self.history.append(event)
                    self.undo = list(self.store.active())
            if not event:
                raise ValueError(
                    "Revisa /backups y vuelve a abrir la sesión antes de continuar."
                )
            print("  ✓ Creado" if old is None else "  ✓ Aplicado", clean(path))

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
        question = (
            "¿Retirar el archivo creado " + path + "?"
            if restored is None
            else "¿Deshacer el último cambio en " + path + "?"
        )
        if yes(question):
            self.store.commit(path, current, restored, entry["id"])
            self.reset()
            self.undo = list(self.store.active())
            self.log("assistant", "Deshecho · " + path)
            self.save()
            print("  ✓ Deshecho", path)

    def check(self):
        exclusions = Exclusions(self.root)
        if any(exclusions.blocked(name) for name in self.files):
            raise ValueError(
                "Cambiaron las exclusiones. Revisa las propuestas antes de ejecutar pruebas."
            )
        passed, log = test(self.files, self.root)
        print(
            "  ✓ Pruebas superadas"
            if passed
            else "  × Verificación fallida o incompleta"
        )
        self.log(
            "assistant",
            ("OK" if passed else "FALLO") + " · pruebas en copia\n" + log,
            test_result=passed,
        )
        if self.pending():
            self.history[-1]["pending_test"] = passed
            if passed and latest_check(self.history) is not None:
                self.history[-1]["tested_snapshot"] = fingerprint(self.files)
        self.save()
        return passed, log

    def complete_site(self, task, edits):
        proposed = changes(self.files, edits)
        if split_page(task, edits) or normalize_links(task, edits, proposed):
            proposed = changes(self.files, edits)
        pages = {
            k: v
            for k, v in proposed.items()
            if k not in self.files and k.lower().endswith(".html")
        }
        if not pages:
            return proposed
        for _ in range(2):
            missing = missing_assets(pages, proposed)
            if not missing:
                return proposed
            if self.model.provider not in LOCAL or len(edits) + len(missing) > 8:
                break
            for name in missing:
                validate(self.root, name, None)
            print("  ↳ Faltan recursos ·", ", ".join(missing), flush=True)
            request = (
                f"Original request: {task}\nHTML already created. Create ONLY the missing linked files: "
                + ", ".join(missing)
                + ". Match the HTML exactly. Each must use before empty. Do not repeat the HTML."
            )
            followup = propose(self.model, pages, [], request)
            self.prompt_tokens = followup.get("prompt_tokens")
            extra = followup["edits"]
            if not extra or any(
                not isinstance(e, dict)
                or e.get("file") not in missing
                or e.get("before") != ""
                for e in extra
            ):
                break
            proposed = changes(proposed, extra)
            edits.extend(extra)
        if missing_assets(pages, proposed):
            raise ValueError(
                "La página quedó incompleta. No se aplicó el lote. Faltan "
                + ", ".join(missing_assets(pages, proposed))
            )
        return proposed

    def run(self, task, *, read_only=False):
        read_only = read_only or self.mode == "plan"
        if self.pending() and not read_only:
            raise ValueError(
                "Revisa /diff y usa /apply o /discard antes de otra tarea."
            )
        if not self.pending():
            self.reset()
        elif read_only:
            rules = Exclusions(self.root)
            if any(rules.blocked(name) for name in self.files):
                raise ValueError(
                    "Las exclusiones cambiaron. Revisa /diff o /discard antes de seguir."
                )
        error = ""
        approved = False
        started = time.monotonic()
        for i in range(3):
            print(f"  Intento {i + 1}/3 · {'solo lectura' if read_only else self.mode}")
            previous = len(self.history)
            try:
                instruction = (
                    "Solo analiza y responde sin editar. " if read_only else ""
                ) + task
                result = propose(
                    self.model, self.files, self.history, instruction, error
                )
            except PermissionError:
                self.model = preferred_model()
                print("  Envío cancelado. Volviste al modelo local.")
                return
            finally:
                if len(self.history) > previous:
                    self.save()
            self.prompt_tokens = result.get("prompt_tokens")
            self.log(
                "user", task if not error else "Reintento tras fallo", kind="request"
            )
            if result.get("context"):
                self.log(
                    "user",
                    "Fragmentos leídos en este turno · datos\n" + result["context"],
                    kind="context",
                )
            print("  " + clean(result["reply"]))
            self.log("assistant", result["reply"], kind="reply")
            self.save()
            edits = result.get("edits")
            if edits is None:
                edits = [result] if result.get("file") else []
            if read_only and edits:
                print("  Solo lectura. No se aplicaron ediciones.")
            if not edits and not read_only:
                print(
                    "  Sin cambios propuestos · ningún archivo escrito en este intento."
                )
            if not edits or read_only:
                break
            proposed = self.complete_site(task, edits)
            for path in {edit["file"] for edit in edits}:
                validate(self.root, path, self.base.get(path))
            self.files = proposed
            self.log(
                "assistant", "Propuesta · " + json.dumps(edits, ensure_ascii=False)
            )
            self.history[-1]["implementation"] = [self.model.provider, self.model.name]
            self.save()
            if not self.diff():
                break
            if self.mode == "directo":
                self.apply()
            touched = {edit["file"] for edit in edits}
            if all(
                Path(n).suffix.lower() in (".html", ".js", ".css", ".mjs")
                for n in touched
            ) and not "node" in suites(self.files):
                print(
                    "  Web · sin pruebas de Node detectadas. Verificación en navegador pendiente."
                )
                break
            runners = suites(self.files)
            if not runners:
                print("  Sin pruebas compatibles. Cambio sin verificar.")
                break
            if not approved:
                approved = yes(
                    "¿Ejecutar "
                    + describe_suites(self.files)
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
        if read_only:
            return
        if self.pending():
            print(
                "  Para consultar a otro modelo antes de integrar, responde n y usa /review."
            )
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
        other.interactive = self.interactive
        if self.model.provider in LOCAL:
            other.model = self.model
        self.mcp.close()
        self.store.db.close()
        self.__dict__.update(other.__dict__)
        self.welcome()

    def welcome(self):
        import readline

        self.prompt_tokens = None
        readline.clear_history()
        Terminal().welcome(self)
        if self.store.id is None and self.store.latest_id() is not None:
            print("  /resume    Retomar última sesión · /sessions para elegir")

        if self.interactive and not self.pending():
            self.choose_mode()

    def resume(self, arg):
        if self.pending():
            raise ValueError("Resuelve las propuestas pendientes antes de reanudar.")
        # Another terminal may have stopped after this one was opened.
        with self.store.exclusive():
            self.store.recover()
            self.undo = list(self.store.active())
            number = int(arg) if arg else self.store.latest_id()
        if number is None:
            print("  Sin sesiones anteriores.")
            return
        self.reset()
        previous = (self.store.id, self.store.rev)
        try:
            history, items = self.store.load(number)
            rules = Exclusions(self.root)
            if any(rules.blocked(name) for name in items):
                raise ValueError(
                    "La sesión tiene propuestas ahora excluidas. Se conserva intacta. Revisa las reglas o usa /new."
                )
        except BaseException:
            self.store.id, self.store.rev = previous
            raise
        self.mcp.close()
        self.agent_report = None
        self.history = history
        self.mode = "aislado"
        self.model = preferred_model()
        for name, (old, new) in items.items():
            if self.base.get(name) == new:
                print("  El cambio ya está en disco ·", clean(name))
                continue
            if self.base.get(name) != old:
                print("  Conflicto externo ·", clean(name), "· integración bloqueada")
            if old is None:
                self.base.pop(name, None)
            else:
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
        if cmd in ("/help", "/") or (
            cmd not in COMMANDS
            and cmd != "/proyecto"
            and any(k.startswith(cmd) for k in COMMANDS)
        ):
            prefix = "/" if cmd == "/help" else cmd
            ui = Terminal()
            print(ui.rule("◇ Comandos", "Tab completa · / + prefijo filtra"))
            for key, text in COMMANDS.items():
                if key.startswith(prefix):
                    print("  " + ui.ink(key.ljust(15), 117) + text)
        elif cmd == "/context" and arg:
            if arg != "resumen":
                raise ValueError("Usa /context o /context resumen.")
            show_summary(self.history)
        elif cmd in ("/context", "/compact"):
            self.context_status(True, cmd == "/compact")
        elif cmd in ("/project", "/proyecto"):
            self.change_project()
        elif cmd == "/status":
            if self.store.id is not None:
                print(
                    f"  Sesión {self.store.id} · /resume {self.store.id} para retomarla"
                )
            for name, (old, _) in self.pending().items():
                try:
                    validate(self.root, name, old)
                except (OSError, ValueError, RuntimeError):
                    print("  Conflicto o ruta bloqueada ·", clean(name))
                else:
                    print("  Pendiente ·", clean(name))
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
            self.context_status(True)
            mcp_command(self, "list", yes)
        elif cmd == "/mcp":
            mcp_command(self, arg, yes)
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
            self.log("user", text, kind="excerpt")
            self.save()
        elif cmd == "/team":
            team_command(self, arg, yes, changes)
        elif cmd == "/parallel":
            parallel_command(self, arg, yes, changes, show_diff)
        elif cmd == "/review":
            review_command(self, arg, pick_model, yes)
        elif cmd == "/agents":
            agents_command(self, arg, yes)
        elif cmd in ("/plugins", "/plugin"):
            plugin_command(self, arg, yes)
        elif cmd in ("/skills", "/skill"):
            skill_command(self, arg, yes)
        elif cmd == "/doctor":
            doctor(self)
            mcp_command(self, "list", yes)
        elif cmd == "/setup":
            print("  [1] LM Studio     [2] Ollama (experimental)")
            choice = input("Servidor local [Enter cancela] › ").strip()
            if choice not in ("1", "2"):
                return
            selected = pick_model("LM Studio" if choice == "1" else "Ollama")
            if selected:
                remember_model(selected)
                self.model = selected
                self.prompt_tokens = None
                print("  ✓ Modelo local guardado ·", selected.provider, clean(selected))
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
                self.prompt_tokens = None
                self.model = selected
                print("  Modelo ·", provider, clean(selected))
        elif cmd in ("/workspace", "/permissions", "/plan"):
            if self.pending():
                raise ValueError("Primero usa /apply o /discard.")
            if cmd == "/plan":
                self.mode = "plan"
            else:
                self.choose_mode()
        elif cmd == "/diff":
            self.diff(arg)
        elif cmd == "/discard":
            items = self.review(arg)
            if items and yes("¿Descartar las propuestas seleccionadas?"):
                for name in items:
                    if self.base.get(name) is None:
                        self.files.pop(name)
                        self.base.pop(name, None)
                    else:
                        self.files[name] = self.base[name]
                self.log("assistant", "Propuestas descartadas · " + ", ".join(items))
                self.save()
                if not self.pending():
                    self.reset()
        elif cmd == "/apply":
            if self.diff(arg):
                question = apply_question(self, arg)
                if yes(question):
                    if question != apply_question(self, arg):
                        raise ValueError(
                            "El proyecto cambió al confirmar. Revisa /diff y repite /test."
                        )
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
            self.mcp.close()
            self.agent_report = None
            self.store.id = None
            self.history = []
            self.mode = "aislado"
            self.model = preferred_model()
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
            if arg.partition(" ")[0] == "buscar":
                search_history(self.history, arg.partition(" ")[2])
            elif arg:
                if not arg.isdecimal() or not 1 <= int(arg) <= len(self.history):
                    raise ValueError("Usa /history número o /history buscar texto.")
                item = self.history[int(arg) - 1]
                print(int(arg), item["role"], clean(item["content"]))
            else:
                for i, item in enumerate(self.history, 1):
                    print(i, item["role"], clean(item["content"][:120]))
        elif cmd == "/test":
            pending = self.pending()
            if not pending:
                self.reset()
            elif latest_check(self.history) is not None:
                # Re-test the current project plus the outstanding team edits.
                base = snapshot(self.root)
                for name, (old, _) in pending.items():
                    validate(self.root, name, old)
                    if base.get(name) != old:
                        raise ValueError("El proyecto cambió. Revisa /diff.")
                self.base = base
                self.files = {**base, **{n: new for n, (_, new) in pending.items()}}
            runners = suites(self.files)
            if not runners:
                print("  Sin pruebas de unittest o Node compatibles.")
            elif yes(
                "¿Ejecutar " + describe_suites(self.files) + " en copia restringida?"
            ):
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
    except (OSError, ValueError, sqlite3.Error) as exc:
        print("  × Inicio interrumpido ·", clean(exc), file=sys.stderr)
        return 1
    if s is None:
        return 0

    def complete(text, index):
        prefix = readline.get_line_buffer()[: readline.get_begidx()].strip()
        choices = COMMANDS if not prefix else ()
        if prefix == "/team":
            choices = ["last", "pair", *s.files]
        elif prefix == "/team pair":
            choices = s.files
        elif prefix == "/agents":
            choices = AGENT_ACTIONS
        elif prefix in ("/agents pending", "/review"):
            choices = s.pending()
        elif prefix in ("/parallel", "/agents run", "/agents review", "/agents tests"):
            choices = s.files
        elif prefix.split(" ", 1)[0] in ("/plugin", "/plugins"):
            if (
                prefix.startswith(("/plugin run ", "/plugins run "))
                and len(prefix.split()) == 4
            ):
                choices = s.files
            else:
                choices = plugin_complete(s.store, prefix)
        elif prefix == "/mcp":
            choices = ACTIONS
        elif prefix in ("/mcp call", "/mcp file", "/mcp show"):
            choices = s.mcp.tools
        elif prefix in ("/skill", "/skills"):
            choices = [*skill_names(s.store.db), "add", "show", "remove"]
        elif prefix in ("/skill show", "/skill remove"):
            choices = skill_names(s.store.db)
        matching = [cmd for cmd in choices if cmd.startswith(text)]
        return matching[index] if index < len(matching) else None

    readline.set_completer(complete)
    readline.set_completer_delims(" ")
    readline.parse_and_bind(
        "bind ^I rl_complete"
        if getattr(readline, "backend", "") == "editline"
        else "tab: complete"
    )
    try:
        return chat(s)
    finally:
        s.mcp.close()
        s.store.db.close()


def chat(s):
    s.interactive = True
    try:
        s.welcome()
    except (EOFError, KeyboardInterrupt):
        return 0
    while True:
        try:
            try:
                percent = s.context_status()
            except (OSError, ValueError, sqlite3.Error) as exc:
                print("  ×", clean(exc))
                percent = 100
            line = Terminal().prompt(s.mode, percent)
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
