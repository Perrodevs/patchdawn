import io
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.models.providers import messages_for
from continuum_code.workspace.workspace import has_secret, redact, snapshot


class Privacy(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = base / "project"
        self.root.mkdir()
        self.key = "opaque-access-value-00"
        self.enterContext(
            patch.dict(
                os.environ, CONTINUUM_HOME=str(base / "home"), OPENAI_API_KEY=self.key
            )
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.source = self.root / "calc.py"
        self.source.write_text("special_marker = 17")
        self.s = Session(self.root)
        self.addCleanup(self.s.store.db.close)

    def test_default_filters(self):
        for i, value in enumerate(
            [
                self.key,
                "postgresql://demo:example@host/db",
                "glpat-12345678901234",
                "eyJ1234567890.abcdefghijkl.123456789",
                "session-eyJ1234567890.abcdefghijkl.123456789",
            ]
        ):
            self.assertTrue(has_secret(value))
            self.assertNotIn(value, redact(value))
            (self.root / f"source{i}.txt").write_text(value)
        for name in (
            "id_rsa.txt",
            "service-account.json",
            "cookies.txt",
            self.key + ".py",
        ):
            (self.root / name).write_text("private")
        self.assertEqual(list(snapshot(self.root)), ["calc.py"])

    def test_repeated_token_prefix_is_scanned_in_linear_time(self):
        # Quadratic matching takes several seconds on each of these inputs.
        for suffix in ("", ".", ".short.short"):
            with self.subTest(suffix=suffix):
                start = time.perf_counter()
                self.assertFalse(has_secret("eyJ-" * 25_000 + suffix))
                self.assertLess(time.perf_counter() - start, 1)

    def test_new_history_and_test_output(self):
        self.s.log("user", "Consider " + self.key)
        (self.root / "test_one.py").write_text("pass")
        self.s.refresh()
        with (
            patch("builtins.input", return_value="y"),
            patch(
                "continuum_code.core.app.test",
                return_value=(False, "private-trace " + self.key),
            ),
        ):
            self.assertTrue(self.s.authorize())
            passed, log = self.s.check()
        self.assertFalse(passed)
        self.assertIn("private-trace", log)
        self.assertNotIn(self.key, log)
        saved = self.s.store.db.execute("SELECT history FROM chats").fetchone()[0]
        self.assertNotIn(self.key, saved)
        self.assertNotIn("private-trace", saved)
        self.assertIn("unittest", saved)

    def test_explicit_read_rechecks_scope_preserving_history(self):
        self.s.command("/read calc.py")
        before = repr(self.s.history)
        self.assertIn("special_marker", before)
        self.s.files["other.py"] = "x=2"
        (self.root / ".continuumignore").write_text("calc.py")
        with self.assertRaises(ValueError):
            self.s.command("/read calc.py")
        self.assertNotIn("calc.py", self.s.files)
        outbound = messages_for("continue", self.s.history, "", "", files=self.s.files)
        self.assertNotIn("special_marker", str(outbound))
        self.assertEqual(before, repr(self.s.history))

    def test_legacy_records_are_local(self):
        history = [
            {"role": "assistant", "content": "Proposal · private-trace"},
            {
                "role": "user",
                "content": "Snippets read this turn · data\nprivate-trace",
                "kind": "context",
            },
            {
                "role": "assistant",
                "content": "FAILED private-trace",
                "test_result": False,
            },
        ]
        self.assertNotIn(
            "private-trace", str(messages_for("go", history, "", "", files={}))
        )
        self.assertIn("private-trace", str(history))

    def test_automatic_reads_log_only_paths(self):
        answer = {
            "reply": "OK",
            "edits": [],
            "context": self.source.read_text(),
            "context_paths": ["calc.py"],
        }
        with patch("continuum_code.core.app.propose", return_value=answer):
            self.s.run("inspect calc.py", read_only=True)
        self.assertIn("calc.py", str(self.s.history))
        self.assertNotIn("special_marker", str(self.s.history))

    def test_syntax_is_not_a_credential(self):
        for text in (
            "max_tokens = 100",
            '{"max_tokens": 800, "prompt_tokens": 0}',
            "session.prompt_tokens = 20",
            "def f(token: str): pass",
            "if token == end: pass",
            "password: string;",
            "http://localhost:8080/v1",
            "http://127.0.0.1:1234",
        ):
            with self.subTest(text=text):
                self.assertFalse(has_secret(text))
                self.assertEqual(text, redact(text))

    def test_doubtful_literals_stay_private(self):
        for text in (
            'password = "correcthorse"',
            'password: str = "correcthorse"',
            'token == "correcthorse"',
            "password=1234",
            'password =\n  "correcthorse"',
            "http://local:correcthorse@localhost:8080",
            "token=demo",
            'max_tokens="correcthorse"',
            "max_tokens=1234abc",
            "max_tokens = 2; secret=correcthorse",
            "max_tokens = 10\npassword=correcthorse",
            "max_tokens = 10\n" + self.key,
        ):
            with self.subTest(text=text):
                self.assertTrue(has_secret(text))
                self.assertNotIn("correcthorse", redact(text))
                self.assertNotIn(self.key, redact(text))

    def test_scan_keeps_importable_config_and_counts_hidden_files(self):
        (self.root / "config.py").write_text("max_tokens = 100")
        (self.root / "hidden.py").write_text("password='demo'")
        self.s.reset()
        with redirect_stdout(io.StringIO()) as out:
            self.s.command("/files")
        self.assertIn("config.py", out.getvalue())
        self.assertNotIn("hidden.py", out.getvalue())
        self.assertIn("1 file(s) omitted", out.getvalue())
        from continuum_code.execution.runner import test

        passed, log = test(
            {
                **self.s.files,
                "test_config.py": (
                    "import config, unittest\nclass Check(unittest.TestCase):\n"
                    "    def test_limit(self): self.assertEqual(config.max_tokens, 100)\n"
                ),
            }
        )
        self.assertTrue(passed, log)

    def test_masked_password_stays_in_copy_and_cannot_be_written(self):
        from continuum_code.core.app import changes

        path = self.root / "config.py"
        value = "correcthorse"
        original = f"count = 3\npassword = '{value}'\n"
        path.write_text(original)
        (self.root / "test_config.py").write_text(
            "import config, unittest\nclass Check(unittest.TestCase):\n"
            "    def test_mask(self): self.assertEqual(config.password, '[REDACTED]')\n"
        )
        self.s.reset()
        self.assertEqual(
            self.s.files["config.py"], original.replace(value, "[REDACTED]")
        )
        with (
            redirect_stdout(io.StringIO()) as out,
            patch("builtins.input", return_value="y"),
        ):
            self.s.command("/files")
            self.assertTrue(self.s.authorize())
            passed, log = self.s.check()
        self.assertTrue(passed, log)
        self.assertNotIn(value, out.getvalue())
        self.assertIn("config.py · lines 2", out.getvalue())
        for old, new in (
            ("[REDACTED]", value),
            ("count", "number"),
            ("count", "[REDACTED]"),
        ):
            with self.assertRaises(ValueError):
                changes(
                    self.s.files, [{"file": "config.py", "before": old, "after": new}]
                )
        with self.assertRaises(ValueError):
            changes({}, [{"file": "new.py", "before": "", "after": "[REDACTED]"}])
        self.assertEqual(path.read_text(), original)

    def test_stronger_or_repeated_secrets_still_exclude_whole_file(self):
        path = self.root / "config.py"
        for text in (
            "password='unusual'\na='unusual'",
            "password='testvalue'\nsecret=private",
            "password='testvalue'\n" + self.key,
            "password='mixed123'",
            "password='testvalue' + 'more'",
            'password="testvalue"\n' + "sk-" + "a" * 24,
        ):
            path.write_text(text)
            self.assertNotIn("config.py", snapshot(self.root))
        with patch.dict(os.environ, OPENAI_API_KEY="configuredvalue"):
            path.write_text("password = 'configuredvalue'")
            self.assertNotIn("config.py", snapshot(self.root))

    def test_masked_source_never_sends_original_literal(self):
        from continuum_code.integrations.nodes.node_registry import Node
        from continuum_code.memory.context_window import Budget
        from continuum_code.models.providers import Model, propose

        value = "correcthorse"
        (self.root / "config.py").write_text(f"password='{value}'\ncount=10\n")
        self.s.reset()
        node = Node("example", "http://127.0.0.1:1234/v1")
        for model in (
            Model(),
            Model("OpenAI", "demo"),
            Model("node:example", "demo", node),
        ):
            with (
                patch(
                    "continuum_code.models.providers.ask",
                    return_value={"reply": "OK", "edits": []},
                ) as ask,
                patch(
                    "continuum_code.models.providers.approve_cloud", return_value=True
                ) as approved,
                patch.object(Budget, "for_model", return_value=Budget()),
            ):
                propose(model, self.s.files, [], "Read config.py")
                self.assertNotIn(value, str(ask.call_args))
                self.assertNotIn(value, str(approved.call_args))
                if model.provider == "LM Studio":
                    self.assertIn("[REDACTED]", str(ask.call_args))

    def test_simple_calls_and_urls_with_ports(self):
        for source in (
            "tokens = text.split()",
            "api_key = os.getenv('X')",
            "password: str = getpass()",
            "http://localhost:8080/a@b",
        ):
            self.assertFalse(has_secret(source), source)
        for source in (
            "https://user:pa/ss@host/x",
            "password = os.getenv('X', 'default')",
            "token = text.split() + 'example'",
        ):
            self.assertTrue(has_secret(source), source)

    def test_ordinary_code_about_tokens_is_not_hidden(self):
        for source in (
            "token = peek()",
            "token = tokens[index]",
            "token = self.next()  # one more",
            "token = await client.refresh(user)",
            "const token = lexer.next();",
            "let token = tokens.pop().unwrap();",
            "token: str | None = None",
            "tokens = []",
            "self.token = token",
            "password = config.password",
            "password = os.environ['APP_PASSWORD']",
            "token = os.environ.get('APP_TOKEN')",
            "if token == '(':",
            'while (token !== "}") {',
            r"tokens = re.findall(r'\d+|\(|\)', text)",
            "while tokens:\n    if ready:\n        pass",
            "if not token:\n    value = tokens.pop()",
        ):
            with self.subTest(source=source):
                self.assertFalse(has_secret(source))
                self.assertFalse(has_secret(source + "\nvalue = 1\n"))
        for source in (
            "token = correcthorse",
            "password = correct.horse",
            "password=peek()",
            "token = decrypt('correcthorse')",
            "token = peek() or 'correcthorse'",
            "token = value  # was 'correcthorse'",
            "token = None if x else 'correcthorse'",
            "password = os.environ.get('X', 'correcthorse')",
            "self.token = correcthorse",
            "password:\n  correcthorse",
            "tokens = ['correcthorse']",
            "tokens = load('sk-" + "a" * 20 + "')",
            "if token == 'correcthorse':",
            "token = peek()\npassword = correcthorse",
        ):
            with self.subTest(source=source):
                self.assertTrue(has_secret(source))

    def test_token_scans_stay_linear(self):
        for text in ("token = a" + "." * 50_000, "token = f(" * 10_000):
            start = time.perf_counter()
            has_secret(text)
            self.assertLess(time.perf_counter() - start, 1)

    def test_url_scans_do_not_rescan_repeated_prefixes(self):
        text = "https://a:" * 10_000
        start = time.perf_counter()
        self.assertFalse(has_secret(text))
        self.assertEqual(redact(text), text)
        self.assertLess(time.perf_counter() - start, 1)
        for password in ("pa/ss", "p" * 4096, "pa/" + "s" * 4096):
            url = f"https://user:{password}@host/x"
            self.assertTrue(has_secret(url))
            self.assertNotIn(password, redact(url))
        self.assertFalse(has_secret("http://localhost:8080/a@b"))
        self.assertTrue(has_secret(text + " password=demo"))

    def test_literal_marker_allows_unrelated_edits_and_indexing(self):
        from continuum_code.core.app import changes

        original = 'MARK = "[REDACTED]"\ncount = 2\n'
        self.source.write_text(original)
        self.s.reset()
        self.s.command("/index count")
        self.assertIn("calc.py", self.s.index.entries)
        edit = {"file": "calc.py", "before": "count = 2", "after": "count = 3"}
        proposed = changes(self.s.files, [edit])
        self.assertEqual(proposed["calc.py"], original.replace("2", "3"))
        for key in ("before", "after"):
            with self.assertRaisesRegex(ValueError, "marker"):
                changes(self.s.files, [{**edit, key: "[REDACTED]"}])
        self.source.write_text("password = 'correcthorse'\ncount = 2\n")
        self.s.reset()
        self.s.command("/index count")
        self.assertNotIn("calc.py", self.s.index.entries)
        with self.assertRaisesRegex(ValueError, "masked"):
            changes(self.s.files.copy(), [edit])
