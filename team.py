"""Coordinate independent local calls. Only the CLI can stage a change or run suites."""

import ast
import hashlib
import json
import time

from context_window import Budget
from exclusions import Exclusions
from parallel_edits import messages, replacement, tasks
from providers import LOCAL, ask, models, usable_model
from review import check_sensitive, review_messages, review_text
from runner import describe_suites, suites, test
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
                "Diseña pruebas de caja negra usando la especificación dada. Es suficiente "
                'para los ejemplos, nunca necesitas el código. Devuelve JSON con "cases" y "reply". '
                'Propón tres casos distintos. Cada caso tiene dos cadenas. "args" '
                'contiene la lista JSON de argumentos posicionales. "expected" contiene '
                'el resultado en JSON. Para restar 8 y 3 usa {"args":"[8,3]","expected":"5"}. '
                "Incluye el ejemplo solicitado. Si se compara con un umbral entero N, "
                "elige las entradas en orden ascendente N-1, N, N+1. Comprueba que haya "
                "una por debajo y otra por encima. Conserva el número de argumentos. "
                "No incluyas nombres de variables, archivos ni comentarios como argumentos. "
                "En reply explica en una frase qué comprobar. Si hay un ejemplo numérico, "
                "debes incluirlo. Nunca solicites archivos. No has ejecutado pruebas."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {"archivo": name, "objetivo": goal}, ensure_ascii=False
            ),
        },
    ]


def changed_arity(name, before, after):
    """Check simple module-level functions only. No imports or evaluation."""
    if not name.endswith(".py"):
        return None
    try:
        left, right = ast.parse(before).body, ast.parse(after).body
        if len(left) != len(right):
            return None
        changed = [(a, b) for a, b in zip(left, right) if ast.dump(a) != ast.dump(b)]
    except (ValueError, SyntaxError, RecursionError):
        return None
    if len(changed) != 1:
        return None
    old, new = changed[0]
    if not isinstance(old, ast.FunctionDef) or not isinstance(new, ast.FunctionDef):
        return None
    args = new.args
    if (
        old.name != new.name
        or old.decorator_list
        or new.decorator_list
        or args.defaults
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
    ):
        return None
    return len(args.posonlyargs) + len(args.args)


def suggested_cases(result, arity=None):
    """Render data only. Never evaluate suggestions or interpolate them into tests."""
    items = result.get("cases")
    if not isinstance(items, list) or len(items) > 3:
        raise ValueError("Lista de ejemplos inválida.")
    note = reply_text(result)
    check_sensitive(note)
    rows = []
    seen = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"args", "expected"}:
            raise ValueError("Caso incompleto.")
        fields = []
        for key in ("args", "expected"):
            raw = item[key]
            if not isinstance(raw, str) or len(raw) > 300:
                raise ValueError("Valor de ejemplo inválido.")
            value = json.loads(raw)
            text = json.dumps(
                value, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            if not text.isprintable() or len(text) > 300:
                raise ValueError("Valor de ejemplo inválido.")
            check_sensitive(raw, text, str(value))
            if key == "args":
                if not isinstance(value, list) or (
                    arity is not None and len(value) != arity
                ):
                    raise ValueError("Argumentos incompatibles.")
                arity = len(value)
            fields.append(text)
        args, expected = fields
        if args in seen:
            raise ValueError("Ejemplo repetido.")
        seen.add(args)
        rows.append(f"Entrada · {args} → Esperado · {expected}")
    if not rows:
        rows.append("Sin ejemplos concretos.")
    return "\n".join([*rows, note])


def tasks_for_team(arg):
    if arg == "pair" or (arg.startswith("pair ") and arg.count(" | ") != 1):
        jobs = tasks(arg[4:].strip(), command="/team pair")
        if jobs and jobs[0][0] == jobs[1][0]:
            raise ValueError(
                "Elige dos archivos distintos. Para dos zonas del mismo archivo usa /parallel."
            )
        return jobs
    if arg:
        name, _, goal = arg.partition(" | ")
    else:
        print(
            "  /team archivo | objetivo · /team pair para dos archivos · /team last recupera el informe"
        )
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
    return [(name, goal)]


def show_last(session):
    for entry in reversed(session.history):
        if "team" in entry:
            report = entry["team"]
            rules = Exclusions(session.root)
            paths = report.get("paths") or [report["path"]]
            if any(rules.blocked(path) for path in paths):
                raise ValueError("El archivo del informe está excluido.")
            print("  Informe histórico · no comprueba el estado actual")
            for line in "\n".join(report["steps"]).splitlines():
                print("  │", clean(line))
            print(
                f"  {report['calls']}/{4 * len(paths)} consultas iniciadas · {report['elapsed']:.1f} s de consulta"
            )
            return
    print("  Sin informes de equipo en esta sesión.")


class Team:
    def __init__(self, session, jobs):
        self.session = session
        self.jobs = jobs
        self.limit = 4 * len(jobs)
        self.model, self.mode = session.model, session.mode
        self.base = snapshot(session.root)
        if any(name not in self.base for name, _ in jobs):
            raise ValueError("Archivo ausente, excluido o sensible. Revisa /files.")
        self.edit_prompts = {
            name: messages(name, goal, self.base[name]) for name, goal in jobs
        }
        self.proposed = {}
        self.steps = [f"{self.model.provider} · {self.model}"]
        self.steps.extend(f"{name} · {goal}" for name, goal in jobs)
        self.initial_history = list(session.history)
        self.elapsed = 0
        self.calls = 0

    def pending(self, updates):
        return {name: [self.base[name], text] for name, text in updates.items()}

    def guard(self, *, project=False):
        s = self.session
        if self.model != s.model or self.mode != s.mode:
            raise ValueError("Cambió el modelo o el modo autorizado.")
        with s.store.exclusive():
            s.store.check_revision()
            for name, _ in self.jobs:
                validate(s.root, name, self.base[name])
            if s.pending() != self.pending(self.proposed):
                raise ValueError("Las propuestas cambiaron durante la tarea.")
            if project and snapshot(s.root) != self.base:
                raise ValueError("El proyecto cambió. Revisa /diff y las pruebas.")

    def record(self, summary, *, proposal=None, verified=None):
        # Update the same checkpoint. Free-form model output stays in metadata
        # on the local machine and is never part of the next agent's prompt.
        s = self.session
        steps = self.steps + [summary]
        paths = [name for name, _ in self.jobs]
        new = self.proposed if proposal is None else proposal
        files = {**self.base, **new}
        entry = {
            "role": "assistant",
            "content": f"Equipo · {', '.join(paths)} · {summary.splitlines()[0]}",
            "team": {
                "path": paths[
                    0
                ],  # Older clients expect this field for single-file reports.
                "paths": paths,
                "steps": steps,
                "calls": self.calls,
                "elapsed": self.elapsed,
                "verified": verified,
                "snapshot": fingerprint(files) if verified else None,
            },
        }
        # The synchronous command owns the last two entries until it returns.
        history = list(self.initial_history)
        command = "/team pair " if len(paths) == 2 else "/team "
        args = " | ".join(f"{name} | {goal}" for name, goal in self.jobs)
        history.append({"role": "user", "content": command + args})
        if new:
            entry["implementation"] = [self.model.provider, self.model.name]
        history.append(entry)
        self.guard()
        s.store.save(history, self.pending(new))
        s.history, s.base, s.files = history, self.base, files
        self.proposed, self.steps = new, steps
        for line in summary.splitlines():
            print("  │", line)

    def query(self, label, prompt, **options):
        remaining = SECONDS - self.elapsed
        if remaining <= 0 or self.calls >= self.limit:
            raise DeadlineReached
        print(f"  [{self.calls + 1}/{self.limit}] {label} · Ctrl+C cancela", flush=True)
        start = time.monotonic()
        try:
            with deadline(remaining):
                self.guard()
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
        for name, goal in self.jobs:
            prompt = messages_for("plan", name, self.base[name], goal)
            result = self.query(
                f"Arquitectura · {name}",
                prompt,
                review_only=True,
                output_limit=OUTPUT_LIMIT,
            )
            plan = reply_text(result)
            check_sensitive(plan)
            self.record(f"Plan sugerido · {name}\n" + plan)

        # Only persist the complete set. A failure on the second edit must
        # never leave the first one available to /apply.
        updates = {}
        edits = []
        for name, _ in self.jobs:
            result = self.query(
                f"Implementación · {name}",
                self.edit_prompts[name],
                edit_path=name,
                output_limit=1200,
            )
            new = replacement(name, self.base[name], result, changes).proposed
            if len(new.encode()) > MAX_BYTES:
                raise ValueError("La propuesta excede el límite de revisión.")
            updates[name] = new
            edits.extend(result["edits"])
        changes(self.base, edits)
        self.record("Propuesta guardada · sin integrar", proposal=updates)
        self.session.preview()

        for name, goal in self.jobs:
            self.review(name, goal)

    def review(self, name, goal):
        result = self.query(
            f"Diseño de pruebas · {name}",
            test_prompt(name, goal),
            design_cases=True,
            review_only=True,
            output_limit=OUTPUT_LIMIT,
        )
        arity = changed_arity(name, self.base[name], self.proposed[name])
        try:
            cases = suggested_cases(result, arity)
        except (ValueError, RecursionError):
            cases = "Casos omitidos · respuesta inválida, repetida o sensible."
            if arity is not None:
                cases += f" Argumentos posicionales esperados · {arity}."
        self.record(
            f"Casos sugeridos solo a partir del objetivo · {name} · sin ejecutar\n"
            + cases
        )

        prompt, evidence = review_messages(
            name, goal, self.base[name], self.proposed[name]
        )
        if arity is not None:
            prompt[0]["content"] += (
                f" En example usa un arreglo JSON de {arity} argumentos posicionales."
            )
        result = self.query(
            f"Revisión · {name}",
            prompt,
            review_only=True,
            review_lines=tuple(evidence),
            output_limit=OUTPUT_LIMIT,
        )
        try:
            opinion = review_text(result, evidence)
            if arity is not None:
                example = json.loads(result["example"])
                if not isinstance(example, list) or len(example) != arity:
                    raise ValueError("Ejemplo incompatible.")
        except (ValueError, RecursionError):
            self.record(f"Revisión incompleta · respuesta inválida o sensible · {name}")
        else:
            self.record(f"Opinión del revisor · {name}\n" + opinion)

    def verify(self, confirm):
        runners = suites(self.base)
        if not runners:
            self.record("Sin pruebas compatibles · cambio sin verificar")
            return
        names = describe_suites(self.base)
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
            ("Propuesta", {**self.base, **self.proposed}),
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


CHECK_VERSION = "v2:"


def fingerprint(files):
    """Identify the exact text tree passed to the test runner."""
    # A passing rc.4 run may have missed nested unittest files.
    digest = hashlib.sha256()
    for path, text in sorted(files.items()):
        for value in (path, text):
            data = value.encode()
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
    return CHECK_VERSION + digest.hexdigest()


def latest_check(history):
    """A later /test supersedes only the check for its own team proposal."""
    check = None
    for entry in reversed(history):
        if "pending_test" in entry and check is None:
            check = (entry["pending_test"], entry.get("tested_snapshot"))
        if "implementation" in entry:
            if "team" in entry:
                report = entry["team"]
                return check or (report.get("verified"), report.get("snapshot"))
            return check or (None, None)
    return None


def apply_question(session, name):
    check = latest_check(session.history)
    if check is None:
        return "¿Aplicar al original?"
    passed, tested = check
    warnings = []
    if name and len(session.pending()) > 1:
        warnings.append(
            "Integración parcial. Las pruebas del conjunto no cubren este cambio por separado."
        )
    if passed is False:
        warnings.append("Pruebas fallidas o incompletas.")
    elif not passed or not tested or not tested.startswith(CHECK_VERSION):
        warnings.append("Propuesta sin verificar.")
    elif not warnings:
        current = snapshot(session.root)
        for path, (_, new) in session.review(name).items():
            current[path] = new
        if fingerprint(current) != tested:
            warnings.append("El proyecto cambió desde las pruebas. Repite /test.")
    if warnings:
        return " ".join(warnings) + " ¿Aplicar al original de todos modos?"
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
    jobs = tasks_for_team(arg)
    if not jobs:
        return
    team = Team(session, jobs)
    team.guard()
    print("  Equipo local ·", team.steps[0])
    for line in team.steps[1:]:
        print("  ·", line)
    print("  Plan → edición → diseño de pruebas → revisión → pruebas opcionales")
    print(
        f"  {team.limit} consultas independientes · {SECONDS} s compartidos · sin historial ni herramientas"
    )
    print(
        "  Cada consulta recibe solo su objetivo y su ruta, con original o fragmentos según el rol."
    )
    if len(jobs) == 2:
        print("  Dos archivos · propuesta conjunta · pruebas sobre el conjunto")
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
            f"  {team.calls}/{team.limit} consultas iniciadas · {team.elapsed:.1f} s de consulta · /team last"
        )
        if session.pending():
            print("  Sin integrar · /diff · /test · /apply · /discard")
