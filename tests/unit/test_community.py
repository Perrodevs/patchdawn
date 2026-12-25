"""First-run, privacy, portability and packaging checks without a live model."""

import io
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session, changes
from continuum_code.core.onboarding import preferred_model, remember_model
from continuum_code.execution.runner import node_executable, run_suite
from continuum_code.models.providers import Model, ask, models
from continuum_code.workspace.workspace import snapshot, validate
from install import MODULES, install


class Community(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.project = self.base / "Un proyecto"
        self.project.mkdir()
        self.state = self.base / "user"
        env = patch.dict(os.environ, CONTINUUM_HOME=str(self.state))
        env.start()
        self.addCleanup(env.stop)
        self.s = Session(self.project)
        self.addCleanup(self.s.store.db.close)

    def test_setup_remembers_local_only(self):
        with (
            patch("builtins.input", side_effect=["2", "1"]),
            patch(
                "continuum_code.models.providers.request",
                return_value={"models": [{"name": "small:1b"}]},
            ),
        ):
            self.s.command("/setup")
        self.assertEqual(preferred_model(), Model("Ollama", "small:1b"))
        self.s.mode = "direct"
        self.s.command("/new")
        self.assertEqual(self.s.mode, "isolated")
        self.assertEqual(self.s.model, preferred_model())
        self.assertEqual((self.state / "model.json").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            remember_model(Model("OpenAI", "x"))
        (self.state / "model.json").write_text('{"provider":"OpenAI","name":"x"}')
        self.assertEqual(preferred_model(), Model())

    def test_unusable_server_listing(self):
        for payload in [None, {}, {"models": ""}]:
            with (
                patch("continuum_code.models.providers.request", return_value=payload),
                self.assertRaises(ValueError),
            ):
                models("Ollama")
        with patch(
            "continuum_code.models.providers.request",
            return_value={
                "models": [
                    None,
                    {},
                    {"name": "xx:cloud"},
                    {"name": "abc", "remote_host": "example.invalid"},
                    {"name": "\n"},
                    {"name": "embed-1"},
                    {"name": "coder"},
                    {"name": "coder"},
                ]
            },
        ):
            self.assertEqual(models("Ollama"), ["coder"])

    def test_setup_cancel(self):
        with (
            patch("builtins.input", return_value=""),
            patch("continuum_code.models.providers.request") as call,
        ):
            self.s.command("/setup")
        call.assert_not_called()
        self.assertFalse((self.state / "model.json").exists())

    def test_doctor_offline(self):
        with (
            patch(
                "continuum_code.core.onboarding.models",
                side_effect=ValueError("sin conexión"),
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.s.command("/doctor details")
        self.assertIn("127.0.0.1", output.getvalue())
        self.assertIn("/setup", output.getvalue())
        self.assertEqual(self.s.history, [])

    def test_doctor_cloud_does_not_contact_provider(self):
        self.s.model = Model("OpenAI", "model")
        with patch("continuum_code.models.providers.request") as request:
            self.s.command("/doctor details")
        request.assert_not_called()

    def test_fake_telemetry_removed(self):
        body = json.dumps(
            {"reply": "hola", "edits": [], "prompt_tokens": 1, "context": "malformed"}
        )
        with patch(
            "continuum_code.models.providers.request",
            return_value={"choices": [{"message": {"content": body}}]},
        ):
            answer = ask(Model(), [])
        self.assertEqual(answer, {"reply": "hola", "edits": []})

    def test_exclude_nested(self):
        (self.project / ".gitignore").write_text(
            "/hidden/\nlogs/**/local*.txt\n*.json\n!ok.json\n"
        )
        (self.project / "src").mkdir()
        (self.project / "src/.continuumignore").write_text("# private\ninternal.py\n")
        for item in (
            "hidden/a.py",
            "logs/local.txt",
            "logs/prod/local-1.txt",
            "src/internal.py",
            "src/foo.json",
            "src/main.py",
            "ok.json",
        ):
            path = self.project / item
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("ok")
        self.assertEqual(snapshot(self.project), {"src/main.py": "ok"})
        for item in (
            "HIDDEN/new.py",
            "logs/local2.txt",
            "src/internal.py",
            "src/new.json",
        ):
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate(self.project, item, None)

    def test_exclusions_changed(self):
        self.s.files["notes.txt"] = "content"
        self.s.save()
        (self.project / ".continuumignore").write_text("notes.txt")
        with self.assertRaises(ValueError):
            self.s.apply()
        with (
            patch("continuum_code.core.app.test") as runner,
            self.assertRaises(ValueError),
        ):
            self.s.check()
        runner.assert_not_called()
        other = Session(self.project)
        self.addCleanup(other.store.db.close)
        with self.assertRaises(ValueError):
            other.resume("")
        self.assertIsNone(other.store.id)
        self.assertFalse((self.project / "notes.txt").exists())
        self.assertIn("notes.txt", self.s.store.load(self.s.store.id)[1])

    def test_ignores_never_follow_links(self):
        path = self.project / ".gitignore"
        (self.project / "example.txt").write_text("excluded?")
        path.symlink_to(self.base / "other")
        with self.assertRaises((OSError, ValueError)):
            snapshot(self.project)

    def test_no_path_conflicts_in_one_batch(self):
        for names in [
            ("a.py", "A.py"),
            ("a.py", "a.py/file.py"),
            ("a.py/file.py", "a.py"),
            ("é.py", "e\u0301.py"),
        ]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                changes(
                    {}, [{"file": n, "before": "", "after": "content"} for n in names]
                )

    def test_no_project_node(self):
        for folder in (self.project, self.base):
            (folder / "node").write_text("not executable code")
            (folder / "node").chmod(0o700)
        with patch.dict(
            os.environ, PATH=os.pathsep.join([".", str(self.project), str(self.base)])
        ):
            self.assertEqual(node_executable(self.project), str(self.base / "node"))

    def test_missing_sandbox(self):
        with (
            patch("continuum_code.execution.runner.os.access", return_value=False),
            patch("continuum_code.execution.runner.subprocess.Popen") as launch,
        ):
            self.assertFalse(run_suite({}, "node")[0])
        launch.assert_not_called()

    def test_isolated_install_upgrade_remove(self):
        path = self.base / "bin con espacios" / "continuum"
        install(path)
        with zipfile.ZipFile(path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                set(archive.namelist()), {n + ".py" for n in MODULES} | {"__main__.py"}
            )
        install(path)
        result = subprocess.run(
            [str(path)],
            input=b"",
            env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home())},
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        install(path, remove=True)
        self.assertFalse(path.exists())
        path.write_text("otro programa")
        with self.assertRaises(ValueError):
            install(path)
        self.assertEqual(path.read_text(), "otro programa")
