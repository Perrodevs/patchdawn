"""Presentación de la sesión interactiva de Continuum Code."""

import os
import shutil
import sys
import unicodedata

VERSION = "2.0.0-rc.11"
LOGO = (
    " ▄█████  ▄████▄  ██▄  ██ ███████ ██ ██▄  ██ ██   ██ ██   ██ ██▄   ▄██",
    "██▀     ██▀  ▀██ ███▄ ██   ██▀   ██ ███▄ ██ ██   ██ ██   ██ ███▄ ▄███",
    "██      ██    ██ ██▀█▄██   ██    ██ ██▀█▄██ ██   ██ ██   ██ ██▀███▀██",
    "██▄     ██▄  ▄██ ██ ▀███   ██    ██ ██ ▀███ ██▄ ▄██ ██▄ ▄██ ██  ▀  ██",
    " ▀█████  ▀████▀  ██  ▀██   ██    ██ ██  ▀██  ▀███▀   ▀███▀  ██     ██",
)
SMALL_LOGO = (
    "█▀▀ █▀█ █▄ █ ▀█▀ █ █▄ █ █ █ █ █ █▄ ▄█",
    "█   █ █ █ ▀█  █  █ █ ▀█ █ █ █ █ █ ▀ █",
    "▀▀▀ ▀▀▀ ▀  ▀  ▀  ▀ ▀  ▀ ▀▀▀ ▀▀▀ ▀   ▀",
)
LILAC, BLUE, MUTED = 183, 117, 103


def fit(value, width):
    """Keep paths on one terminal line, including wide characters."""
    if width < 1:
        return ""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    cells = 0
    for index, char in enumerate(text):
        cells += 2 if unicodedata.east_asian_width(char) in "WF" else 1
        if cells > width:
            return text[: max(0, index - 1)] + "…"
    return text


class Terminal:
    def __init__(self):
        size = shutil.get_terminal_size()
        self.width = max(1, min(120, size.columns - 2))
        self.height = size.lines
        self.color = (
            sys.stdout.isatty()
            and os.getenv("TERM") != "dumb"
            and not os.getenv("NO_COLOR")
        )

    def ink(self, text, color):
        return f"\033[38;5;{color}m{text}\033[0m" if self.color else text

    def rule(self, left, right=""):
        if self.width < len(left) + 3:
            return self.ink(fit(left, self.width), LILAC)
        if len(left) + len(right) + 8 > self.width:
            right = ""
        left = fit(left, self.width)
        line = "─" * max(0, self.width - len(left) - len(right) - 2)
        return (
            self.ink(left, LILAC) + self.ink(f" {line} ", MUTED) + self.ink(right, BLUE)
        )

    def picker(self, cwd, favorite=None):
        print("\n" + self.rule("∞  Continuum Code", VERSION))
        for key, label in [
            ("Enter", favorite.name if favorite else None),
            (
                "F" if favorite else "Enter",
                "Elegir proyecto en Finder" if self.width >= 36 else "Abrir Finder",
            ),
            ("2", f"Usar {cwd.name}" if cwd else None),
            ("q", "Salir"),
        ]:
            if label:
                print(
                    "  "
                    + self.ink(f"[{key}]".ljust(9), BLUE)
                    + fit(label, self.width - 11)
                )

    def welcome(self, session):
        from console_view import GRAY, PURPLE, active, emit, paint

        if active():
            emit("\033[r\033[H\033[2J")
            print(
                "  "
                + paint("∞", PURPLE)
                + "  "
                + paint("Continuum Code", "1")
                + paint("  (" + VERSION + ")", GRAY)
            )
            print("     " + paint(fit(session.root, self.width - 6), GRAY))
            print("     " + paint(fit(str(session.model), self.width - 6), "38;5;223"))
            print("  Permisos · " + paint(session.mode, PURPLE))
            return
        self.simple_welcome(session)

    def simple_welcome(self, session):
        print()
        logo = LOGO if self.height >= 20 and self.width >= len(LOGO[0]) else SMALL_LOGO
        if self.width < len(logo[0]) or self.height < 13:
            logo = ("∞ CONTINUUM",)
        for row, color in zip(logo, (183, 147, 111, 117, 159)):
            print(self.ink(fit(row, self.width).center(self.width), color))
        print()
        print(
            self.rule(
                "∞  Continuum Code",
                getattr(session.model, "provider", "LM Studio") + " · " + VERSION,
            )
        )
        count = len(session.files)
        files = "1 archivo" if count == 1 else f"{count} archivos"
        for label, value in (
            ("Proyecto", session.root.name),
            ("Modelo", session.model),
            ("Contenido", files + (" de texto" if self.width >= 35 else "")),
        ):
            print("  " + self.ink(label.ljust(11), BLUE) + fit(value, self.width - 13))
        print()
        hints = [
            ("/project", "Cambiar carpeta"),
            ("/setup", "Configurar modelo"),
            ("/doctor", "Revisar conexión"),
            ("/skills", "Ver habilidades"),
            ("/workspace", "Modo de edición"),
            ("/help", "Ver comandos"),
            ("/mcp", "Herramientas locales"),
            ("/plugins", "Plugins del proyecto"),
            ("/team", "Coordinar agentes"),
            ("/agents", "Subagentes locales"),
            ("/test", "Probar en copia"),
            ("/review", "Segunda opinión"),
            ("/parallel", "Edición en paralelo"),
            ("/status", "Propuestas y sesión"),
        ]
        if self.height < 15:
            print("  " + self.ink(fit("/help   Ver comandos", self.width - 2), LILAC))
            return
        columns = 2 if self.width >= 68 else 1
        for i in range(0, len(hints), columns):
            print(
                "".join(
                    "  "
                    + self.ink(cmd.ljust(11), LILAC)
                    + fit(label, self.width // columns - 13).ljust(
                        self.width // columns - 13
                    )
                    for cmd, label in hints[i : i + columns]
                ).rstrip()
            )

    def workspace(self):
        from console_view import active

        if active():
            print(
                "\n  1  Aislado · revisar antes de aplicar   [Enter]\n  2  Local · edición directa autorizada\n  3  Plan · solo lectura"
            )
            return input("  Modo › ").strip().lower()
        print("\n" + self.rule("◇ Espacio de trabajo", "/workspace para cambiar"))
        for key, label in [
            ("1", "Aislado   · Revisa con /diff y confirma con /apply  [Enter]"),
            ("2", "Local     · Crea y edita directamente en tu carpeta"),
            ("3", "Plan      · Solo lectura"),
        ]:
            print("  " + self.ink(f"[{key}] ", BLUE) + fit(label, self.width - 6))
        return input("  Modo › ").strip().lower()

    def prompt(self, mode, percent=0):
        left = "◇ " + (
            "local · directo" if mode == "directo" and self.width >= 48 else mode
        )
        meter = f"Contexto ~{percent}%"
        if self.width >= 70:
            filled = percent // 10
            meter = (
                " / comandos · Tab completa  "
                + "▪" * filled
                + "▫" * (10 - filled)
                + " "
                + meter
            )
        if self.width < len(left) + len(meter) + 8:
            meter = f"~{percent}%"
        print("\n" + self.rule(left, meter))
        # Let readline measure the editable prompt without escape sequences.
        return input("  ❯ ").strip()
