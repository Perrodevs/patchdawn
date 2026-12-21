"""User-invoked text procedures. Every operation goes through the current session."""

import re
from dataclasses import dataclass

from workspace import SECRET, clean

NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


@dataclass(frozen=True)
class Skill:
    prompt: str
    edit: bool = False

    @property
    def label(self):
        return "edición según modo" if self.edit else "solo lectura"


BUILTINS = {
    "revisar": Skill(
        "Revisa el código. Prioriza errores reproducibles, posibles regresiones y casos sin pruebas. Indica archivo, evidencia y una sugerencia concreta por hallazgo. Distingue lo observado de lo que no pudiste comprobar."
    ),
    "pruebas": Skill(
        "Prepara una lista breve de pruebas para el código. Para cada caso indica entrada, resultado esperado y qué error detectaría. No afirmes haber ejecutado pruebas."
    ),
    "explicar": Skill(
        "Explica el flujo principal paso a paso usando los archivos disponibles. Cita funciones reales e incluye un ejemplo de entrada y salida. Indica si el fragmento no permite confirmar un detalle."
    ),
    "corregir": Skill(
        "Corrige el error descrito con el cambio mínimo. Respeta las pruebas existentes y explica la causa. Devuelve la propuesta de edición para que Continuum pueda verificarla.",
        True,
    ),
}


def validate_skill(name, prompt):
    if (
        not NAME.fullmatch(name)
        or name in BUILTINS
        or name in ("add", "show", "remove")
    ):
        raise ValueError(
            "Elige otro nombre de hasta 32 caracteres con minúsculas, números, - o _. Empieza con una letra."
        )
    if (
        not prompt.strip()
        or len(prompt) > 1200
        or not prompt.isprintable()
        or prompt.startswith("/")
        or SECRET.search(prompt)
    ):
        raise ValueError(
            "Usa una instrucción de texto sin comandos ni secretos de hasta 1200 caracteres."
        )


def find(db, name):
    if name in BUILTINS:
        return BUILTINS[name]
    row = db.execute(
        "SELECT prompt,editable FROM skills WHERE name=?", (name,)
    ).fetchone()
    if row is None:
        raise ValueError("Habilidad desconocida. Consulta /skills.")
    validate_skill(name, row[0])
    return Skill(row[0], bool(row[1]))


def names(db):
    return [
        *BUILTINS,
        *(
            r[0]
            for r in db.execute("SELECT name FROM skills ORDER BY name")
            if NAME.fullmatch(r[0])
        ),
    ]


def save(db, name, prompt, edit):
    validate_skill(name, prompt)
    with db:
        saved = db.execute(
            "INSERT OR IGNORE INTO skills(name,prompt,editable) VALUES (?,?,?)",
            (name, prompt, int(edit)),
        )
        if not saved.rowcount:
            raise ValueError(
                "Ese nombre ya existe. Usa otro o retira la habilidad con /skill remove."
            )


def skill_command(session, arg, confirm):
    db = session.store.db
    action, _, rest = arg.strip().partition(" ")
    rest = rest.strip()
    if not action:
        print("  Habilidades · /skill nombre [tarea o archivo]")
        for key in names(db):
            skill = find(db, key)
            source = "incluida" if key in BUILTINS else "personal"
            print(f"  {key:14} · {skill.label} · {source}")
        print("  /skill show nombre · /skill add nombre · /skill remove nombre")
        return
    if action == "add":
        validate_skill(rest, "instrucción")
        print("  Se guardará para tus proyectos en esta Mac. Omite datos privados.")
        prompt = input("  Instrucción › ").strip()
        if not prompt:
            return
        validate_skill(rest, prompt)
        edit = confirm("¿Permitir que proponga ediciones cuando el modo lo permita?")
        save(db, rest, prompt, edit)
        print(f"  ✓ Guardada · /skill {rest} · {Skill(prompt, edit).label}")
        return
    if action in ("show", "remove"):
        skill = find(db, rest)
        print(f"  {clean(rest)} · {skill.label}\n  {clean(skill.prompt)}")
        if action == "remove":
            if rest in BUILTINS:
                raise ValueError("Las habilidades incluidas se conservan.")
            if confirm("¿Retirar esta habilidad personal de todos tus proyectos?"):
                with db:
                    result = db.execute(
                        "DELETE FROM skills WHERE name=? AND prompt=? AND editable=?",
                        (rest, skill.prompt, int(skill.edit)),
                    )
                    if not result.rowcount:
                        raise ValueError(
                            "La habilidad cambió en otra sesión. Revisa /skills."
                        )
                print("  ✓ Retirada ·", rest)
        return
    skill = find(db, action)
    if action == "corregir" and not rest:
        raise ValueError(
            "Indica el problema. Ejemplo · /skill corregir El total suma en vez de multiplicar."
        )
    readonly = not skill.edit or session.mode == "plan"
    print(f"  ◇ {action} · {'solo lectura' if readonly else session.mode}")
    task = skill.prompt
    if rest:
        task += "\nPetición del usuario · " + rest
    if session.pending() and readonly:
        task += (
            "\nRevisa la propuesta pendiente sin aplicarla. Archivos propuestos · "
            + ", ".join(session.pending())
        )
    session.run(task, read_only=readonly)
