"""Two interfaces, one storage format. No servers, shells or installed clients."""

import ast
import io
import json
import os
import plistlib
import string
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.core import app, checkup, outcome, profiles, proof
from continuum_code.locales.es import MESSAGES
from continuum_code.memory.storage import Store
from continuum_code.models.providers import Model
from continuum_code.terminal import (
    console_view,
    discovery,
    help_topics,
    language,
    settings,
    terminal_ui,
)
from continuum_code.terminal.preferences import Preferences


class Spanish(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root / "private"
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.root),
                CONTINUUM_HOME=str(self.data),
                LANG="es_MX.UTF-8",
                LC_ALL="",
                LC_MESSAGES="",
                NO_COLOR="1",
            )
        )
        self.enterContext(
            patch("socket.socket.connect", side_effect=AssertionError("network"))
        )
        self.enterContext(
            patch("subprocess.Popen", side_effect=AssertionError("process"))
        )
        self.enterContext(patch.object(console_view, "_active", None))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))

    def store(self):
        store = Store(self.root, profile=profiles.Profile().scope)
        self.addCleanup(store.db.close)
        return store

    def test_detection_fallback_and_override(self):
        self.assertEqual(language.current(), "es")
        self.assertFalse(self.data.exists())
        self.assertEqual(
            language.t("An unknown text with {name}", name="{code}"),
            "An unknown text with {code}",
        )
        self.assertEqual(
            language.plural(0, "1 text file", "{count} text files"),
            "0 archivos de texto",
        )
        self.assertEqual(
            language.plural(1, "1 text file", "{count} text files"),
            "1 archivo de texto",
        )
        self.assertEqual(
            language.plural(2, "1 text file", "{count} text files"),
            "2 archivos de texto",
        )
        os.environ["LC_MESSAGES"] = "en-US"
        self.assertEqual(language.current(), "en")
        os.environ["LC_ALL"] = "es-419"
        self.assertEqual(language.current(), "es")
        os.environ["LC_ALL"] = "zz"
        self.assertEqual(language.current(), "en")
        language.command("es")
        self.assertEqual(language.current(), "es")
        self.assertEqual((self.data / "language").stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(ValueError, "Usa /language"):
            language.command("unknown")
        self.assertEqual(language.current(), "es")
        language.command("auto")
        self.assertEqual(language.current(), "en")
        self.assertFalse((self.data / "language").exists())

    def test_apple_fallback_without_spawning_defaults(self):
        path = self.root / "Library/Preferences/.GlobalPreferences.plist"
        path.parent.mkdir(parents=True)
        path.write_bytes(plistlib.dumps({"AppleLanguages": ["es-MX", "en-US"]}))
        with (
            patch.object(language.sys, "platform", "darwin"),
            patch.dict(os.environ, LANG=""),
        ):
            self.assertEqual(language.current(), "es")
            os.environ["LANG"] = "C"
            self.assertEqual(language.current(), "en")

    def test_unsafe_preference_is_never_followed(self):
        outside = self.root / "outside"
        outside.write_bytes(b"en\n")
        outside.chmod(0o600)
        self.data.mkdir(mode=0o700)
        (self.data / "language").symlink_to(outside)
        self.assertEqual(language.current(), "es")
        for code in ("en", "auto"):
            with self.assertRaisesRegex(ValueError, "no es seguro"):
                language.save(code)
        self.assertEqual(outside.read_bytes(), b"en\n")
        self.assertTrue((self.data / "language").is_symlink())

    def test_open_v12_4_0_chat_and_switch_without_rewriting_preferences(self):
        # Row exported by v12.4.0 (6e37ab0), with a per-test project key.
        raw = (
            '[{"role": "user", "content": "Model {name}"}, '
            '{"role": "assistant", "content": "Proposal · example.py"}, '
            '{"role": "assistant", "content": "Applied to original · example.py"}, '
            '{"role": "assistant", "content": "Undone · example.py"}, '
            '{"role": "assistant", "content": "FAILED · example.py"}]'
        )
        store = self.store()
        self.assertEqual(store.key, Store.identity(self.root))
        with store.db:
            store.db.execute(
                "INSERT INTO chats(id,project,updated,history,pending,revision) VALUES(1,?,1798175167,?,'[]',0)",
                (store.key, raw),
            )
        prefs = Preferences(store)
        prefs.update({"attempts": 2})
        path = prefs.paths["global"]
        original = path.read_bytes()
        store.db.close()
        for code in ("es", "en", "auto"):
            language.command(code)
            reopened = self.store()
            self.assertEqual(reopened.load(1), (json.loads(raw), []))
            self.assertEqual(
                reopened.db.execute("SELECT history FROM chats WHERE id=1").fetchone()[
                    0
                ],
                raw,
            )
            self.assertEqual(path.read_bytes(), original)
            reopened.db.close()

    def test_permission_answers_keep_default_deny(self):
        for code in ("es", "en"):
            language.save(code)
            for value in ("s", "sí", "y", "yes", "SÍ", "", "no", "other"):
                with patch.object(console_view, "approval", return_value=value):
                    self.assertEqual(
                        app.yes("¿Aplicar?"), value not in ("", "no", "other")
                    )

    def test_settings_dispatch_and_menu_search(self):
        store = self.store()
        session = SimpleNamespace(
            store=store,
            preferences=Preferences(store),
            available_commands=lambda: app.COMMANDS,
        )
        menu = settings.Menu(session, "General")
        for key in "/idioma":
            menu.handle(key)
        self.assertEqual(menu.rows()[0][1], "Idioma")
        self.assertEqual(menu.handle("\n"), "language")
        with (
            patch.object(settings, "simple", return_value="language"),
            patch.object(console_view, "ask", return_value="1"),
        ):
            settings.open_menu(session, "General", None)
        self.assertEqual(menu.value("language"), "English")
        with patch.object(console_view, "ask", return_value="2"):
            settings.open_menu(session, settings.tab("Language"), None)
        self.assertEqual(menu.value("language"), "Español")
        with patch.object(console_view, "ask", return_value=""):
            language.command()
        self.assertEqual(language.current(), "es")
        self.assertEqual(settings.tab("Apariencia"), "Appearance")

    def test_switch_in_library_and_study_keeps_stored_data(self):
        from continuum_code.knowledge import answers, library, study

        store = self.store()
        s = SimpleNamespace(store=store, model=Model("OpenAI", "example"))
        library.command(s, "", None)
        self.assertIn("Tu biblioteca está vacía", self.out.getvalue())
        self.assertIn("presentaciones", self.out.getvalue())
        self.assertIn("Aún no hay avances", next(study.progress(store)))
        with self.assertRaisesRegex(ValueError, "Elige un modelo local con /setup"):
            answers.require_local(s, "/library")
        before = store.db.total_changes
        language.command("en")
        library.command(s, "", None)
        self.assertIn("Your library is empty", self.out.getvalue())
        self.assertIn("No progress yet", next(study.progress(store)))
        self.assertEqual(store.db.total_changes, before)

    def test_verdicts_and_actions_are_translated_only_on_display(self):
        from continuum_code.knowledge import library, research, sources, study

        templates = [
            library.USAGE,
            study.USAGE,
            research.USAGE,
            research.ASK,
            *research.VERDICTS.values(),
            *research.NOTES.values(),
            *(v.about for v in sources.SERVICES.values()),
            *(v for _, v in research.GROUPS),
            *(v for _, v in research.SHOWN),
        ]
        self.assertFalse(set(templates) - MESSAGES.keys())
        self.assertIn("1 día", study._wait(1))
        self.assertIn("2 días", study._wait(2))
        self.assertEqual(
            language.t(research.VERDICTS["checked"], s=2),
            "Lo respaldan 2 fuentes independientes",
        )
        self.assertEqual(
            research.VERDICTS["checked"], "Supported by {s} independent sources"
        )
        with self.assertRaisesRegex(ValueError, "Usa /study"):
            study.command(SimpleNamespace(store=self.store()), "wrong", None)

    def test_diagnostics_without_running_a_probe(self):
        model = Model("LM Studio", "Model")
        with patch.object(checkup.providers, "models", return_value=[]):
            finding = checkup.server(SimpleNamespace(model=model))
        self.assertIn("no tiene modelos", finding.text)
        checkup.finish(None, [finding], False)
        self.assertIn("1 asunto por revisar", self.out.getvalue())
        self.assertIn("/fit", self.out.getvalue())
        checkup.command(None, "auto", None, None)
        self.assertIn("Revisar al iniciar", self.out.getvalue())
        with self.assertRaisesRegex(ValueError, "Usa /doctor"):
            checkup.command(None, "other", None, None)

    def test_spanish_at_40_80_and_120_columns(self):
        store = self.store()
        session = SimpleNamespace(
            root=self.root,
            store=store,
            preferences=Preferences(store),
            model="Model",
            files=["file"],
            available_commands=lambda: app.COMMANDS,
        )
        for width in (40, 80, 120):
            with (
                self.subTest(width=width),
                patch(
                    "shutil.get_terminal_size",
                    return_value=os.terminal_size((width, 30)),
                ),
                patch.object(terminal_ui.Terminal, "banner", return_value=0),
                patch.object(console_view, "frame") as frame,
                redirect_stdout(io.StringIO()) as stream,
            ):
                terminal = terminal_ui.Terminal()
                terminal.picker(None)
                terminal.simple_welcome(session)
                terminal.modes()
                lines = stream.getvalue()
                self.assertIn("Proyecto", lines)
                self.assertIn("Model", lines)  # opaque model name
                self.assertIn("Conversar", lines)
                self.assertNotIn("Work on code", lines)
                self.assertLessEqual(max(map(len, lines.splitlines())), width)
                ui = SimpleNamespace(
                    width=width,
                    bottom=28,
                    margin=0,
                    color_mode="mono",
                    options={"ascii": False},
                )
                settings.Menu(session, "General").draw(ui)
                panel = frame.call_args.args[0]
                self.assertIn("AJUSTES", panel)
                self.assertIn("Idioma", panel)
                self.assertNotIn("Settings", panel)
                settings.PermissionMenu("ask").draw(ui)
                permissions = frame.call_args.args[0]
                self.assertIn("PERMISOS", permissions)
                self.assertIn("sin pruebas", permissions)
                self.assertIn("permiso para usar la red", permissions)
                self.assertNotIn("untested", permissions)

    def test_spanish_help_preserves_commands(self):
        for name, text in help_topics.TOPICS.items():
            with (
                self.subTest(topic=name),
                patch.object(console_view, "details") as pager,
            ):
                help_topics.show(name)
                lines = pager.call_args.args[0]
                self.assertLessEqual(max(map(len, lines)), 38)
                self.assertNotEqual(lines[0], text.splitlines()[0])
                self.assertEqual(
                    [
                        line.split()[0]
                        for line in text.splitlines()
                        if line.startswith("/")
                    ],
                    [line.split()[0] for line in lines if line.startswith("/")],
                )

    def test_quick_help_and_commands_at_three_widths(self):
        for project in (True, False):
            for line in discovery.quick_start(project):
                if line:
                    # The quick help comes translated already.
                    self.assertIn(line, MESSAGES.values())
                    self.assertLessEqual(len(line), 40)
        descriptions = {k: language.t(v) for k, v in app.COMMANDS.items()}
        for width in (40, 80, 120):
            lines = list(app.command_lines(descriptions.items(), width))
            self.assertTrue(all(len(line) <= width for line in lines))
            for command in descriptions:
                self.assertTrue(
                    any(line.strip().split()[0] == command for line in lines), command
                )

    def test_ways_back_and_receipts_have_every_text_in_spanish(self):
        root = Path(app.__file__).parents[1]
        for name in (
            "core/proof.py",
            "core/outcome.py",
            "core/returning.py",
            "memory/rewind.py",
            "memory/timeline.py",
            "workspace/file_ops.py",
            "workspace/placing.py",
            "workspace/restore.py",
            "workspace/time_machine.py",
        ):
            for node in ast.walk(ast.parse((root / name).read_text("utf-8"))):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                called = getattr(node.func, "id", "")
                texts = {"t": node.args[:1], "plural": node.args[1:3]}.get(called, ())
                for text in texts:
                    if isinstance(text, ast.Constant):
                        self.assertIn(text.value, MESSAGES, name)

    def test_a_saved_text_is_translated_with_its_fields(self):
        said = "The AI says it made {a}.py. There is no such file."
        self.assertEqual(
            language.saved(said, outcome.SAID),
            "La IA dice que creó {a}.py. Ese archivo no existe.",
        )
        self.assertEqual(language.saved("Something new", outcome.SAID), "Something new")

    def test_a_saved_copy_of_a_receipt_stays_in_english(self):
        body = {
            "request": "",
            "command": "/move",
            "started": 0,
            "seconds": 1,
            "state": outcome.VERIFIED,
            "patchdawn": "1",
            "python": "3",
            "system": "x",
            "levels": {
                "files": {"state": outcome.GOOD, "why": "Written and read back"}
            },
            "files": [{"name": "a.py", "did": "created", "on_disk": "as written"}],
            "false_claims": ["The AI says it made b.py. There is no such file."],
            **{
                key: []
                for key in [
                    "waiting",
                    "missing",
                    "checks",
                    "runs",
                    "answers",
                    "models",
                    "errors",
                    "to_check",
                ]
            },
        }
        shown = str(list(proof.sections(body)))
        self.assertIn("comprobado en el disco", shown)
        self.assertIn("Ese archivo no existe", shown)
        copy = proof.markdown({"id": 1, "digest": "0" * 64, "body": json.dumps(body)})
        self.assertIn("checked on disk", copy)
        self.assertIn("There is no such file", copy)
        self.assertNotIn("comprobado", copy)

    def test_catalog_parameters_and_coverage(self):
        def fields(text):
            return sorted(
                (name, spec, conv)
                for _, name, spec, conv in string.Formatter().parse(text)
                if name is not None
            )

        for key, text in MESSAGES.items():
            self.assertTrue(text.strip(), key)
            self.assertEqual(fields(key), fields(text), key)
        keys = [
            *app.COMMANDS.values(),
            *discovery.GROUPS,
            *discovery.DOES.values(),
            *settings.TABS,
            *profiles.DESCRIPTIONS.values(),
            *terminal_ui.HIGHLIGHTS,
            *help_topics.TOPICS.values(),
            checkup.USAGE,
        ]
        for group, rows in (settings.PAGES | settings.SUBPAGES).items():
            for _, label, hint in rows:
                keys.append(hint)
                if group != settings.WORLDS:
                    keys.append(label)
        for row in settings.PERMISSIONS.values():
            keys.extend(row)
        source = Path(__file__).resolve().parents[2] / "continuum_code"
        for path in source.rglob("*.py"):
            if path.parent.name not in ("core", "knowledge", "terminal"):
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in ("t", "plural")
                ):
                    literals = node.args[:1] if node.func.id == "t" else node.args[1:3]
                    keys.extend(
                        arg.value
                        for arg in literals
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    )
        self.assertFalse(set(keys).difference(MESSAGES), set(keys).difference(MESSAGES))
