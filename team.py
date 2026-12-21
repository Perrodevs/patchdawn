"""Coordinate independent local calls. Only the CLI can stage a change or run suites."""

import json
import time

from context_window import Budget
from exclusions import Exclusions
from parallel_edits import messages, replacement
from providers import LOCAL, ask, models, usable_model
from review import check_sensitive, review_messages, review_text
from runner import suites, test
from subagents import (
    MAX_BYTES,
    OUTPUT_LIMIT,
    SECONDS,
    DeadlineReached,
    deadline,
    messages_for,
    reply_text,
)
from workspace import PROTECTED, clean, redact, safe_name, snapshot, validate


def test_prompt(name, goal):
    # Build the test oracle from requirements alone. The original can be faulty.
    return [
        {
            "role": "system",
            "content": (
                'Devuelve solo JSON {"reply":"..."}. Diseña tres casos distintos '
                "en español, uno por línea. Usa solo el objetivo como especificación. "
                "Indica entrada, resultado esperado y motivo. Empieza por el ejemplo dado. "
                "Después prueba un límite y un valor adyacente que distingan dos implementaciones "
                "plausibles. Comprueba cada resultado. No inventes reglas de validación. "
                "Si falta información, indica qué falta. No propongas cambios ni herramientas. "
                "No has visto ni ejecutado el código."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {"archivo": name, "objetivo": goal}, ensure_ascii=False
            ),
        },
    ]


def task(arg):
    if arg:
        name, _, goal = arg.partition(" | ")
    else:
        print("  /team archivo | objetivo · /team last recupera el informe")
        name = input("  Archivo existente [Enter cancela] › ").strip()
        if not name:
            return None
        goal = input("  Objetivo y ejemplo esperado [Enter cancela] › ").strip()
        if not goal:
            return None
    name, goal = name.strip(), goal.strip()
    if not safe_name(name) or PROTECTED.search(name):
        raise ValueError("Elige un archivo editable de /files.")
    if not goal or not goal.isprintable() or len(goal) > 500:
        raise ValueError("Usa /team archivo | objetivo de 1 a 500 caracteres.")
    check_sensitive(name, goal)
    return name, goal


def show_last(session):
    for entry in reversed(session.history):
        if "team" in entry:
            report = entry["team"]
            if Exclusions(session.root).blocked(report["path"]):
                raise ValueError("El archivo del informe está excluido.")
            print("  Informe histórico · no comprueba el estado actual")
            for line in "\n".join(report["steps"]).splitlines():
                print("  │", clean(line))
            print(
                f"  {report['calls']}/4 consultas iniciadas · {report['elapsed']:.1f} s de consulta"
            )
            return
    print("  Sin informes de equipo en esta sesión.")


class Team:
    def __init__(self, session, name, goal):
        self.session = session
        self.name, self.goal = name, goal
        self.model, self.mode = session.model, session.mode
        self.base = snapshot(session.root)
        if name not in self.base:
            raise ValueError("Archivo ausente, excluido o sensible. Revisa /files.")
        self.source = self.base[name]
        self.edit_prompt = messages(name, goal, self.source)
        self.proposed = None
        self.steps = [f"{self.model.provider} · {self.model} · {name} · {goal}"]
        self.initial_history = list(session.history)
        self.elapsed = 0
        self.calls = 0

    def guard(self, *, project=False):
        s = self.session
        if self.model != s.model or self.mode != s.mode:
            raise ValueError("Cambió el modelo o el modo autorizado.")
        with s.store.exclusive():
            s.store.check_revision()
            validate(s.root, self.name, self.source)
            expected = (
                {}
                if self.proposed is None
                else {self.name: [self.source, self.proposed]}
            )
            if s.pending() != expected:
                raise ValueError("Las propuestas cambiaron durante la tarea.")
            if project and snapshot(s.root) != self.base:
                raise ValueError("El proyecto cambió. Revisa /diff y las pruebas.")

    def record(self, summary, *, proposal=None, verified=None):
        # Update the same checkpoint. Free-form model output stays in metadata
        # on the local machine and is never part of the next agent's prompt.
        s = self.session
        steps = self.steps + [summary]
        entry = {
            "role": "assistant",
            "content": f"Equipo · {self.name} · {summary.splitlines()[0]}",
            "team": {
                "path": self.name,
                "steps": steps,
                "calls": self.calls,
                "elapsed": self.elapsed,
                "verified": verified,
            },
        }
        # The synchronous command owns the last two entries until it returns.
        history = list(self.initial_history)
        history.append({"role": "user", "content": f"/team {self.name} | {self.goal}"})
        if proposal is not None or self.proposed is not None:
            entry["implementation"] = [self.model.provider, self.model.name]
        history.append(entry)
        files = self.base.copy()
        new = proposal if proposal is not None else self.proposed
        pending = {}
        if new is not None:
            files[self.name] = new
            pending[self.name] = [self.source, new]
        self.guard()
        s.store.save(history, pending)
        s.history, s.base, s.files = history, self.base, files
        self.proposed, self.steps = new, steps
        for line in summary.splitlines():
            print("  │", line)

    def query(self, label, prompt, **options):
        remaining = SECONDS - self.elapsed
        if remaining <= 0 or self.calls >= 4:
            raise DeadlineReached
        print(f"  [{self.calls + 1}/4] {label} · Ctrl+C cancela", flush=True)
        start = time.monotonic()
        try:
            with deadline(remaining):
                budget = Budget.for_model(self.model)
                if budget.cost(prompt) > budget.capacity:
                    raise ValueError("La consulta excede el contexto del modelo local.")
                if self.model.name not in models(self.model.provider):
                    raise ValueError("Modelo local no disponible. Revisa /doctor.")
                self.guard()
                self.calls += 1
                result = ask(self.model, prompt, **options)
        finally:
            self.elapsed += time.monotonic() - start
        self.guard()
        return result

    def analyze(self, changes):
        prompt = messages_for("plan", self.name, self.source, self.goal)
        result = self.query(
            "Arquitectura", prompt, review_only=True, output_limit=OUTPUT_LIMIT
        )
        plan = reply_text(result)
        check_sensitive(plan)
        self.record("Plan sugerido\n" + plan)

        result = self.query(
            "Implementación", self.edit_prompt, edit_path=self.name, output_limit=1200
        )
        new = replacement(self.name, self.source, result, changes).proposed
        if len(new.encode()) > MAX_BYTES:
            raise ValueError("La propuesta excede el límite de revisión.")
        changes(self.base, result["edits"])
        self.record("Propuesta guardada · sin integrar", proposal=new)
        self.session.diff()

        prompt = test_prompt(self.name, self.goal)
        result = self.query(
            "Diseño de pruebas", prompt, review_only=True, output_limit=OUTPUT_LIMIT
        )
        cases = reply_text(result)
        check_sensitive(cases)
        self.record(
            "Casos sugeridos solo a partir del objetivo · sin ejecutar\n" + cases
        )

        prompt, evidence = review_messages(self.name, self.goal, self.source, new)
        result = self.query(
            "Revisión",
            prompt,
            review_only=True,
            review_lines=tuple(evidence),
            output_limit=OUTPUT_LIMIT,
        )
        try:
            opinion = review_text(result, evidence)
        except ValueError:
            self.record("Revisión incompleta · respuesta inválida o sensible")
        else:
            self.record("Opinión del revisor\n" + opinion)

    def verify(self, confirm):
        runners = suites(self.base)
        if not runners:
            self.record("Sin pruebas compatibles · cambio sin verificar")
            return
        names = " y ".join(runners)
        print(
            "  Solo se ejecutan las pruebas del proyecto. Revisa el código antes de aceptar."
        )
        if not confirm(
            f"¿Ejecutar {names} en dos copias restringidas, antes y después?"
        ):
            self.record("Pruebas rechazadas · cambio sin verificar")
            return
        for label, files in (
            ("Antes", self.base),
            ("Propuesta", {**self.base, self.name: self.proposed}),
        ):
            self.guard(project=True)
            print(f"  {label} · {names}", flush=True)
            passed, _ = test(files, self.session.root)
            self.guard(project=True)
            outcome = "superadas" if passed else "fallo o ejecución incompleta"
            self.record(
                f"{label} · {outcome} · {names}",
                verified=passed if label == "Propuesta" else None,
            )
        print(
            "  Cobertura limitada a las pruebas existentes. Revisa los casos sugeridos."
        )


def apply_question(history):
    """Warn about the latest check of this batch, even after reopening the CLI."""
    checked = None
    for entry in reversed(history):
        if "pending_test" in entry and checked is None:
            checked = entry["pending_test"]
        if "implementation" in entry:
            if "team" in entry:
                if checked is None:
                    checked = entry["team"].get("verified")
                if checked is False:
                    return "Pruebas fallidas o incompletas. ¿Aplicar al original de todos modos?"
                if checked is None:
                    return (
                        "Propuesta sin verificar. ¿Aplicar al original de todos modos?"
                    )
            break
    return "¿Aplicar al original?"


def team_command(session, arg, confirm, changes):
    if arg == "last":
        show_last(session)
        return
    if session.mode not in ("aislado", "directo") or session.pending():
        raise ValueError("Elige un modo de edición sin propuestas pendientes.")
    model = session.model
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError("El equipo requiere un modelo local. Usa /setup.")
    check_sensitive(model.name)
    job = task(arg)
    if not job:
        return
    team = Team(session, *job)
    team.guard()
    print("  Equipo local ·", team.steps[0])
    print("  Plan → edición → diseño de pruebas → revisión → pruebas opcionales")
    print(
        f"  4 consultas independientes · {SECONDS} s compartidos · sin historial ni herramientas"
    )
    print(
        "  Se envían el objetivo, el archivo original y fragmentos propuestos según el rol."
    )
    print("  Una propuesta aislada · /apply requiere confirmación incluso en Local")
    print("  /team last conserva el informe en el historial local.")
    if not confirm("¿Autorizar estas consultas al modelo local?"):
        print("  Cancelado antes del envío.")
        return
    team.record("Consultas locales autorizadas")
    try:
        team.analyze(changes)
        team.verify(confirm)
    except (KeyboardInterrupt, DeadlineReached, OSError, ValueError) as exc:
        status = "Interrumpido"
        if isinstance(exc, KeyboardInterrupt):
            status = "Cancelado"
        elif isinstance(exc, DeadlineReached):
            status = "Tiempo agotado"
        if isinstance(exc, (OSError, ValueError)):
            print("  ×", redact(clean(exc))[:300])
        team.record(f"{status} · verificación incompleta")
    finally:
        print(
            f"  {team.calls}/4 consultas iniciadas · {team.elapsed:.1f} s de consulta · /team last"
        )
        if session.pending():
            print("  Sin integrar · /diff · /test · /apply · /discard")
