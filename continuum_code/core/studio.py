"""Optional Tk client for reviewing local proposals. No web server."""

import difflib
import json
import queue
import threading
import time
from pathlib import Path

from continuum_code.core import monitor, usage
from continuum_code.memory import observations
from continuum_code.memory.context_window import Budget, active, memory_change
from continuum_code.models import providers
from continuum_code.terminal.language import said
from continuum_code.workspace.edits import changes, leave_tests
from continuum_code.workspace.workspace import clean

BG, SIDE, INK, SOFT = "#0b111d", "#111b2b", "#e2edfa", "#99adc8"
TEAL, BLUE = "#70ead1", "#92bfff"
MONO = ("DejaVu Sans Mono", 10)


def diff_rows(name, old, new):
    a, b = 0, 0
    for line in difflib.unified_diff(
        (old or "").splitlines(True), new.splitlines(True), name, name
    ):
        if line.startswith("@@"):
            _, start, end, *_ = line.split()
            a, b = int(start[1:].split(",")[0]), int(end[1:].split(",")[0])
            yield "note", line
        elif not a and not b:
            yield "note", line
        else:
            minus, plus = line.startswith("-"), line.startswith("+")
            yield (
                ("del" if minus else "add" if plus else ""),
                (
                    f"{'' if plus else a:>4} {'' if minus else b:>4}  {line.rstrip(chr(10))}\n"
                ),
            )
            a += not plus
            b += not minus


def generate(out, model, files, history, task, options):
    """All database access stays on the UI thread."""
    try:
        with usage.capture() as calls:
            answer = providers.propose(model, files, history, task, **options)
        out.put((history, answer, calls))
    except Exception as exc:  # noqa: BLE001 - always release the UI after worker failure
        out.put(exc)


class Studio:
    def __init__(self, root, folder):
        import tkinter as tk
        from tkinter import messagebox, ttk

        from continuum_code.core.app import Session

        self.tk, self.root, self.alert = tk, root, messagebox
        self.session = Session(folder)
        root.option_add("*Font", "{DejaVu Sans} 10")
        self.out = queue.Queue()
        self.busy = False
        self.meter = monitor.Monitor()
        self.tokens = 0
        self.speed = "—"
        root.title("PatchDawn   /   " + folder.name)
        root.geometry("1150x750")
        root.minsize(960, 540)
        root.configure(bg=BG)
        self.status = tk.StringVar(value="Listo")
        self.load = tk.StringVar()
        self.context = tk.StringVar()
        self.model = tk.StringVar()
        self.name = tk.StringVar(value="Proyecto")

        def label(parent, text, color=INK, size=11):
            options = (
                {"text": text} if isinstance(text, str) else {"textvariable": text}
            )
            return tk.Label(
                parent,
                bg=parent["bg"],
                fg=color,
                font=("DejaVu Sans", size, "bold"),
                anchor="w",
                **options,
            )

        def btn(parent, title, fn, bright=False):
            b = tk.Button(
                parent,
                text=title,
                command=lambda: self.safe(fn),
                bg=TEAL if bright else "#21334a",
                fg=BG if bright else INK,
                relief="flat",
                bd=0,
                padx=11,
                pady=7,
                cursor="hand2",
            )
            b.pack(side="left", padx=3)
            return b

        top = tk.Frame(root, bg=SIDE, padx=16, pady=13)
        top.pack(fill="x")
        label(top, "◈   PatchDawn", TEAL, 15).pack(side="left")
        label(top, self.load, SOFT, 10).pack(side="right")
        bottom = tk.Frame(root, bg=SIDE, padx=16, pady=8)
        bottom.pack(side="bottom", fill="x")
        label(bottom, self.status, TEAL, 10).pack(side="left")
        label(bottom, self.context, SOFT, 10).pack(side="right")
        left = tk.Frame(root, bg=SIDE, padx=12, pady=12)
        left.pack(side="left", fill="y")
        label(left, folder.name[:24], BLUE).pack(fill="x", pady=6)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=SIDE,
            fieldbackground=SIDE,
            foreground=INK,
            rowheight=26,
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", "#25415b")])
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.column("#0", width=205)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.show_file)
        main = tk.Frame(root, bg=BG, padx=16, pady=12)
        main.pack(fill="both", expand=True)
        tools = tk.Frame(main, bg=BG)
        tools.pack(fill="x")
        btn(tools, "Conversación", self.chat)
        btn(tools, "Cambios", self.diff)
        btn(tools, "Reanudar", self.resume)
        btn(tools, "Fijar petición", self.pin)
        btn(tools, "Descartar", self.discard)
        btn(tools, "Aplicar…", self.apply)
        label(main, self.name, SOFT, 10).pack(fill="x", pady=12)
        entry = tk.Frame(main, bg=BG)
        entry.pack(side="bottom", fill="x", pady=6)
        self.models = ttk.Combobox(
            entry, textvariable=self.model, width=22, state="readonly"
        )
        self.models.pack(side="left", padx=3)
        btn(entry, "↻ Ollama", self.discover)
        btn(entry, "Enviar  ↵", self.send, True)
        label(entry, "Solo local", SOFT, 9).pack(side="right")
        self.prompt = tk.Text(
            main,
            bg=SIDE,
            fg=INK,
            insertbackground=TEAL,
            height=3,
            wrap="word",
            font=MONO,
            padx=12,
            pady=10,
            relief="flat",
        )
        self.prompt.pack(fill="x", side="bottom", pady=7)
        self.prompt.bind("<Return>", lambda e: self.enter(e))
        scroll = ttk.Scrollbar(main)
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(
            main,
            bg=BG,
            fg=INK,
            relief="flat",
            font=MONO,
            wrap="word",
            spacing3=4,
            yscrollcommand=scroll.set,
        )
        self.text.pack(fill="both", expand=True)
        scroll.configure(command=self.text.yview)
        for tag, color in (("note", BLUE), ("add", TEAL), ("del", "#ff928e")):
            self.text.tag_configure(tag, foreground=color)
        self.tree_files()
        self.chat()
        self.prompt.focus_set()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def close(self):
        if self.busy and not self.alert.askyesno(
            "PatchDawn", "¿Salir y perder la respuesta en curso?"
        ):
            return
        self.session.store.db.close()
        self.root.destroy()

    def safe(self, fn):
        if self.busy:
            return
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - surface errors at the Tk callback boundary
            self.alert.showerror("PatchDawn", clean(said(exc)))

    def render(self, title, lines):
        self.name.set(title)
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for tag, line in lines:
            self.text.insert("end", line, tag)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def tree_files(self):
        self.tree.delete(*self.tree.get_children())
        pending = self.session.pending()
        for name in sorted(self.session.files):
            parent = ""
            for part in Path(name).parts:
                path = parent + "/" + part if parent else part
                if not self.tree.exists(path):
                    self.tree.insert(
                        parent,
                        "end",
                        iid=path,
                        text=("• " if path in pending else "") + part,
                    )
                parent = path
        self.context.set(
            f"Contexto activo ≈ {Budget().cost(active(self.session.history))} tokens   ·   {len(pending)} {'cambio' if len(pending) == 1 else 'cambios'}"
        )

    def show_file(self, event=None):
        name = self.tree.focus()
        if name in self.session.files:
            self.render(name, [("", self.session.files[name])])

    def chat(self):
        lines = []
        for i, r in enumerate(self.session.history, 1):
            if r.get("excluded") or r.get("checkpoint"):
                continue
            title = "Tú" if r["role"] == "user" else "PatchDawn"
            lines.extend([("note", f"{i:02}  {title}\n"), ("", r["content"] + "\n\n")])
        self.render(
            "Conversación  /  Ollama",
            lines
            or [
                ("add", "¿Qué quieres cambiar?\n\n"),
                (
                    "",
                    "Elige un archivo a la izquierda para leerlo.\nPulsa ↻ Ollama para ver los modelos locales.\n\n",
                ),
                (
                    "note",
                    "Las propuestas se guardan en el chat. Revisa Cambios antes de aplicar.\n",
                ),
            ],
        )
        self.text.see("end")

        self.text.see("end")

    def diff(self):
        rows = []
        for name, (old, new) in self.session.pending().items():
            rows.extend(diff_rows(name, old, new))
        self.render(
            "Cambios  /  antes   después", rows or [("note", "Sin cambios pendientes.")]
        )

    def resume(self):
        self.session.resume("")
        self.tree_files()
        self.chat()

    def pin(self):
        for i, item in reversed(list(enumerate(self.session.history, 1))):
            if item.get("kind") == "request" and not item.get("excluded"):
                action = "unpin" if item.get("pinned") else "pin"
                h, _ = memory_change(self.session.history, action, str(i))
                self.session.save_memory(h)
                self.tree_files()
                self.status.set(
                    "Petición fijada" if action == "pin" else "Petición sin fijar"
                )
                return

    def discard(self):
        s = self.session
        if s.pending() and self.alert.askyesno(
            "PatchDawn",
            "¿Descartar la propuesta sin escribir en el proyecto?",
            default="no",
        ):
            s.files = s.base.copy()
            s.save(step="discarded")
            self.tree_files()
            self.chat()

    def apply(self):
        s = self.session
        if not s.pending():
            return
        self.diff()
        self.root.update_idletasks()
        if self.alert.askyesno(
            "PatchDawn",
            "No se ejecutaron pruebas aquí. ¿Escribir en el proyecto?\n"
            + "\n".join(s.pending()),
            default="no",
        ):
            s.apply(expected=s.files.copy())
            self.tree_files()
            self.diff()

    def discover(self):
        names = list(providers.models("Ollama"))
        self.models.configure(values=names)
        self.model.set(names[0] if names else "")
        self.status.set(f"Ollama · {len(names)} modelos")

    def enter(self, event):
        if event.state & 1:
            return
        self.safe(self.send)
        return "break"

    def send(self):
        s = self.session
        task = self.prompt.get("1.0", "end").strip()
        if not task:
            return
        if not self.model.get():
            self.discover()
        if not self.model.get():
            raise ValueError("Ollama has no local models.")
        if s.pending():
            raise ValueError(
                "Review the proposal or resume it in the terminal with /resume."
            )
        if task.startswith("/"):
            raise ValueError("Use the terminal for commands.")
        s.reset()
        s.model = providers.Model("Ollama", self.model.get())
        options = s.recovery_options()
        self.models.configure(state="disabled")
        self.prompt.configure(state="disabled")
        self.busy = True
        self.start = time.monotonic()
        self.task = task
        threading.Thread(
            target=generate,
            args=(self.out, s.model, s.files.copy(), s.history.copy(), task, options),
            daemon=True,
        ).start()

    def finish(self, data):
        if isinstance(data, Exception):
            raise data
        h, answer, calls = data
        s = self.session
        edits, _ = leave_tests(answer.get("edits", []))
        proposed = changes(s.files, edits) if edits else s.files
        s.history = h
        s.log("user", self.task, kind="request")
        s.log("assistant", answer["reply"], kind="reply")
        if edits:
            s.log(
                "assistant",
                "Proposal · " + json.dumps([{"file": e["file"]} for e in edits]),
                kind="proposal",
                implementation=[s.model.provider, s.model.name],
            )
        s.files = proposed
        s.save(step="proposal" if edits else "reply")
        usage.save(s, calls)
        self.tokens += sum((c[0] or 0) + (c[1] or 0) for c in calls)
        timings = observations.take()
        if timings and timings[-1][-2]:
            self.speed = f"{timings[-1][-1] / timings[-1][-2]:.1f}"
        self.prompt.delete("1.0", "end")
        self.tree_files()
        self.diff() if s.pending() else self.chat()
        self.status.set("Propuesta pendiente" if s.pending() else "Listo")

    def tick(self):
        if self.busy:
            phase = "Generando" if observations.writing() else "Consultando"
            self.status.set(
                f"{phase} · {self.model.get()} · {observations.active()} solicitudes activas · {time.monotonic() - self.start:.0f} s"
            )
            try:
                data = self.out.get_nowait()
            except queue.Empty:
                pass
            else:
                self.busy = False
                self.prompt.configure(state="normal")
                self.models.configure(state="readonly")
                self.status.set("Respuesta recibida")
                self.safe(lambda: self.finish(data))
        self.load.set(
            f"{self.meter.sample()}    ·    {self.tokens} tokens    ·    {self.speed} tok/s"
        )
        self.root.after(250, self.tick)


def main(args):
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    folder = args[0] if args else filedialog.askdirectory(title="PatchDawn")
    if folder:
        Studio(root, Path(folder).resolve(strict=True))
        root.deiconify()
        root.mainloop()
    else:
        root.destroy()
