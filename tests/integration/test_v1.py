import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as c
from continuum_code.execution import runner
from continuum_code.memory.storage import Store
from continuum_code.models import providers as ai
from continuum_code.workspace.workspace import redact, snapshot


class Project(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve()
        self.root = self.base / "Pruebas con ñ"
        self.root.mkdir()
        config = patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "private"))
        config.start()
        self.addCleanup(config.stop)
        self.a = self.root / "a.py"
        self.b = self.root / "b.py"
        self.a.write_text("# manual\nx=1\n")
        self.b.write_text("y=1\n")
        self.s = self.session()

    def session(self, root=None):
        s = c.Session(root or self.root)
        self.addCleanup(s.store.db.close)
        return s

    def test_project_isolation(self):
        self.s.command("/read a.py")
        other = self.base / "other"
        other.mkdir()
        second = self.session(other)
        self.assertFalse(second.store.sessions())
        with self.assertRaises(ValueError):
            second.command(f"/resume {self.s.store.id}")

    def test_reopen_without_permissions(self):
        self.s.mode = "direct"
        self.s.files["a.py"] = "x=3\n"
        self.s.save()
        other = self.session()
        other.command("/resume")
        self.assertEqual(other.mode, "isolated")
        self.assertEqual(other.files["a.py"], "x=3\n")
        self.assertIn("manual", self.a.read_text())
        self.a.write_text("# editado en otro editor")
        with self.assertRaises(ValueError):
            other.apply()
        self.assertEqual(self.a.read_text(), "# editado en otro editor")

    def test_multi_and_selective(self):
        first = self.a.read_text()
        edits = [{"file": n, "before": "1", "after": "2"} for n in ["a.py", "b.py"]]
        self.s.files = c.changes(self.s.files, edits)
        self.s.apply("b.py")
        self.assertEqual(self.a.read_text(), first)
        self.s.apply("a.py")
        self.a.write_text(self.a.read_text() + "# manual posterior\n")
        other = self.session()
        with patch("builtins.input", return_value="s"):
            other.command("/undo a.py")
        self.assertEqual(self.a.read_text(), first + "# manual posterior\n")
        self.assertEqual(self.b.read_text(), "y=2\n")
        self.assertEqual(len(other.store.active()), 1)

    def test_multi_preflight(self):
        self.s.files.update({"a.py": "a=5", "b.py": "b=5"})
        self.b.write_text("cambio")
        with self.assertRaises(ValueError):
            self.s.apply()
        self.assertEqual(self.a.read_text(), "# manual\nx=1\n")

    def test_conflict_undo(self):
        self.s.files["a.py"] = "x=3\n"
        self.s.apply()
        self.a.write_text("x=6\n")
        with self.assertRaises(ValueError):
            self.s.command("/undo")
        self.assertEqual(self.a.read_text(), "x=6\n")

    def test_refuse_then_reopen(self):
        with (
            patch.object(
                c,
                "propose",
                return_value={
                    "edits": [{"file": "a.py", "before": "1", "after": "2"}],
                    "reply": "Editar",
                },
            ),
            patch("builtins.input", return_value="n"),
        ):
            self.s.run("corrige")
        self.assertEqual(self.a.read_text(), "# manual\nx=1\n")
        other = self.session()
        other.command("/resume")
        with patch("builtins.input", return_value="s"):
            other.command("/discard")
        self.assertFalse(other.pending())
        self.assertEqual(other.files["a.py"], self.a.read_text())

    def test_test_refusal(self):
        (self.root / "test_core.py").write_text("pass")
        with (
            patch.object(
                c,
                "propose",
                return_value={
                    "edits": [{"file": "a.py", "before": "1", "after": "2"}],
                    "reply": "Editar",
                },
            ),
            patch("builtins.input", side_effect=["n", "n"]),
            patch.object(c, "test") as checks,
        ):
            self.s.run("corrige")
            checks.assert_not_called()
        self.assertIn("x=1", self.a.read_text())

    def test_no_plan_writes(self):
        self.s.command("/plan")
        with patch.object(
            c,
            "propose",
            return_value={
                "reply": "Plan",
                "edits": [{"file": "a.py", "before": "1", "after": "5"}],
            },
        ):
            self.s.run("corrige")
        self.assertFalse(self.s.pending())
        self.assertIn("x=1", self.a.read_text())

    def test_crash_after_replace(self):
        script = """import os,sys
from pathlib import Path
from continuum_code.memory.storage import Store
s=Store(Path(sys.argv[1]))
s.finish=lambda *args:os._exit(99)
s.commit("b.py","y=1\\n","y=2\\n")
"""
        result = subprocess.run(
            [sys.executable, "-c", script, str(self.root)],
            check=False,
            cwd=Path(__file__).resolve().parents[2],
        )
        self.assertEqual(result.returncode, 99)
        self.assertEqual(self.b.read_text(), "y=2\n")
        other = self.session()
        self.assertEqual(len(other.store.active()), 1)
        with patch("builtins.input", return_value="s"):
            other.command("/undo")
        self.assertEqual(self.b.read_text(), "y=1\n")

    def test_database_migration(self):
        old = self.base / "legacy"
        old.mkdir(mode=0o700)
        db = sqlite3.connect(old / "sessions.sqlite3")
        db.executescript(
            "CREATE TABLE chats(id INTEGER PRIMARY KEY, project TEXT, updated REAL, history TEXT, pending TEXT); PRAGMA user_version=1;"
        )
        with db:
            db.execute(
                "INSERT INTO chats VALUES(42,?,0,?,?)",
                (self.s.store.key, '[{"role":"user","content":"mensaje"}]', "{}"),
            )
        db.close()
        with patch.dict(os.environ, CONTINUUM_HOME=str(old)):
            store = Store(self.root)
            self.addCleanup(store.db.close)
            self.assertEqual(store.load(42)[0][0]["content"], "mensaje")
            self.assertFalse(store.active())

    def test_hardlinks_and_symlinks(self):
        outside = self.base / "secret.py"
        outside.write_text("valor")
        (self.root / "link.py").symlink_to(outside)
        os.link(outside, self.root / "other.py")
        self.assertEqual(set(snapshot(self.root)), {"a.py", "b.py"})
        self.s.files["a.py"] = "abc"
        self.a.unlink()
        self.a.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.s.apply()
        self.assertEqual(outside.read_text(), "valor")

    def test_protected_files(self):
        for n in (
            "test_a.py",
            "src/demo.test.js",
            "AGENTS.md",
            "tests/unit.py",
            "src/feature.spec.ts",
        ):
            with self.assertRaises(ValueError):
                c.changes({n: "a"}, [{"file": n, "before": "a", "after": "b"}])

    def test_optimistic_save(self):
        self.s.command("/read b.py")
        other = self.session()
        other.command("/resume")
        self.s.command("/read a.py")
        with self.assertRaises(ValueError):
            other.save()

    def test_three_attempt_ceiling(self):
        (self.root / "test_a.py").write_text("pass")
        edits = [
            {
                "edits": [{"file": "a.py", "before": str(i), "after": str(i + 1)}],
                "reply": "editar",
            }
            for i in (1, 2, 3)
        ]
        with (
            patch.object(c, "test", return_value=(False, "fallo")) as check,
            patch.object(c, "propose", side_effect=edits) as proposal,
            patch("builtins.input", side_effect=["s", "n"]),
        ):
            self.s.run("corrige")
        self.assertEqual(check.call_count, 3)
        self.assertEqual(proposal.call_count, 3)
        self.assertIn("x=1", self.a.read_text())

    @unittest.skipUnless(os.path.isfile("/usr/bin/git"), "Git unavailable")
    def test_git(self):
        subprocess.run(["/usr/bin/git", "init", "-q"], cwd=self.root, check=True)
        with patch("builtins.print") as output:
            self.s.command("/git")
        self.assertIn("a.py", str(output.call_args))

    @unittest.skipUnless(runner.node_executable(), "Node unavailable")
    def test_node_sandbox(self):
        code = f"""const test=require('node:test'), fs=require('fs'), assert=require('node:assert/strict');
test('deny write and read',()=>{{
assert.throws(()=>fs.writeFileSync('blocked','x'));
assert.throws(()=>fs.readFileSync({json.dumps(str(self.a))}));
}});"""
        self.assertTrue(runner.test({"file.test.js": code})[0])

    def test_secret_file(self):
        (self.root / "settings.py").write_text('api_key="sensitive"')
        self.assertNotIn("settings.py", snapshot(self.root))

    def test_full_history(self):
        self.s.log("user", "no modificar pruebas")
        for i in range(600):
            self.s.log("user", str(i) + " antiguo" * 100)
        self.s.log("assistant", "FAILED · JSON inválido")
        self.s.save()
        summary = ai.compact(self.s.history, 32000 - 2048)
        text = json.dumps(summary, ensure_ascii=False)
        self.assertIn("no modificar pruebas", text)
        self.assertIn("JSON inválido", text)
        self.assertLess(len(text.encode()), 32000)
        self.assertEqual(len(self.session().store.load(self.s.store.id)[0]), 602)


class Transport(unittest.TestCase):
    def test_no_fallback(self):
        with (
            patch.object(
                ai.http.client, "HTTPConnection", side_effect=ConnectionRefusedError()
            ),
            patch.object(ai.http.client, "HTTPSConnection") as external,
        ):
            with self.assertRaises((OSError, ValueError)):
                ai.propose(ai.Model(), {}, [], "hola")
            external.assert_not_called()

    def test_bearer_and_quoted(self):
        for text in (
            "Authorization: Bearer dummy-value",
            'API_KEY="dummy-value"',
            "password = dummy-value",
            "sk-dummy-value",
            '{"token":"dummy-value"}',
        ):
            self.assertNotIn("dummy-value", redact(text))

    def test_cancel_cloud(self):
        with (
            patch.dict(os.environ, OPENAI_API_KEY="dummy"),
            patch("builtins.input", return_value="n"),
            patch.object(ai, "request") as call,
        ):
            with self.assertRaises(PermissionError):
                ai.propose(ai.Model("OpenAI", "example"), {}, [], "hola")
            call.assert_not_called()

    def test_cloud_simulation(self):
        fixture = '{"reply":"Listo","read":"","edits":[]}'
        reply = {
            "choices": [{"message": {"content": fixture}}],
            "content": [{"type": "text", "text": fixture}],
        }
        for name, (_, variable) in ai.CLOUD.items():
            with (
                self.subTest(provider=name),
                patch.dict(
                    os.environ,
                    {
                        variable: "dummy-access-1234",
                        "CONTINUUM_API_URL": "https://example.invalid/chat",
                    },
                ),
                patch("builtins.input", return_value="s"),
                patch.object(ai, "request", return_value=reply) as call,
            ):
                history = [
                    {
                        "role": "user",
                        "content": "no modificar pruebas, sk-fakeToken00000001 dummy-access-1234",
                    }
                ]
                ai.propose(
                    ai.Model(name, "model"),
                    {"unrelated.py": "sensitive_file"},
                    history,
                    "continúa",
                )
                payload = json.dumps(call.call_args.args[2])
                for secret in ("fakeToken", "sensitive_file", "dummy-access-1234"):
                    self.assertNotIn(secret, payload)
                self.assertIn("no modificar pruebas", payload)
                self.assertIn("fakeToken", history[0]["content"])

    def test_malformed(self):
        with (
            patch.object(
                ai, "request", return_value={"choices": [{"message": {"content": "{"}}]}
            ),
            self.assertRaises(ValueError),
        ):
            ai.propose(ai.Model(), {}, [], "hola")

    def test_read_loop(self):
        with (
            patch.object(
                ai, "ask", return_value={"read": "a.py", "edits": [], "reply": ""}
            ) as ask,
            self.assertRaises(ValueError),
        ):
            ai.propose(ai.Model(), {"a.py": "x=1"}, [], "read-only")
        self.assertEqual(ask.call_count, 2)
