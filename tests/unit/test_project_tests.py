"""Approval, identity and results of the project test command. No project code runs."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import compiled_tests, dependencies, project_tests
from continuum_code.models import evaluation

NODE = "/opt/example/bin/node"


class Cleanup(unittest.TestCase):
    """The cleanup may only reach its own run. Nothing is stopped here."""

    def test_a_missing_folder_never_matches_other_programs(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (base / "run").mkdir()
        (base / "outside").mkdir()
        for scratch, decoy in (
            (base / "run", base / "missing"),
            (base / "missing", base / "outside"),
            (base / "run", base / "outside"),
        ):
            with self.subTest(scratch=scratch.name, decoy=decoy.name):
                self.assertEqual(project_tests._members(scratch, decoy), [])


class Project(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.base, self.root = base, base / "shop"
        self.root.mkdir()
        self.node = base / "node"
        self.node.write_text("")
        self.enterContext(
            patch.object(dependencies, "node_executable", return_value=str(self.node))
        )
        self.yes = self.enterContext(patch.object(app, "yes", return_value=True))

    def write(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def package(self, script="checker --quick", **values):
        self.write("package.json", json.dumps({"scripts": {"test": script}, **values}))
        self.write("package-lock.json", '{"lockfileVersion": 3}')
        self.write("fees.test.js", "")
        self.write(
            "node_modules/checker/package.json", '{"bin": {"checker": "cli.js"}}'
        )
        self.write("node_modules/checker/cli.js", "#!/usr/bin/env node\n")
        folder = self.root / "node_modules/.bin"
        folder.mkdir(exist_ok=True)
        if not (folder / "checker").is_symlink():
            (folder / "checker").symlink_to("../checker/cli.js")

    def session(self):
        session = app.Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def resolve(self, request=None, files=None):
        return dependencies.resolve(self.root, files or {}, request)


class Resolution(Project):
    def test_simple_script_needs_no_shell(self):
        self.package("NODE_ENV=test checker --quick 'two words'")
        plan = self.resolve()
        tool = "./node_modules/checker/cli.js"
        self.assertEqual(plan.argv, (str(self.node), tool, "--quick", "two words"))
        self.assertEqual(plan.env, {"NODE_ENV": "test"})
        self.assertFalse(plan.shell)
        self.assertEqual(plan.folders, (self.root / "node_modules",))

    def test_shell_script_is_declared(self):
        self.package("checker && checker --all")
        plan = self.resolve()
        self.assertTrue(plan.shell)
        self.assertNotIn("/bin/ps", plan.executables)

    def test_aliases_hooks_and_installers(self):
        self.package("npm run unit")
        scripts = {"test": "npm run unit", "unit": "checker", "preunit": "echo"}
        self.write("package.json", json.dumps({"scripts": scripts}))
        plan = self.resolve()
        self.assertIn("checker/cli.js", plan.argv[1])
        self.assertIn("Hooks not run · preunit", plan.notes)
        for script in ("npm ci && checker", "npx checker", "yarn install; checker"):
            self.package(script)
            with self.assertRaisesRegex(ValueError, "package manager"):
                self.resolve()
        for script in ("npm test", 'echo "Error: no test specified" && exit 1'):
            self.package(script)
            self.assertEqual(dependencies.detect(self.root, {}), [])

    def test_typed_commands_never_reach_a_shell(self):
        self.package()
        request = dependencies.parse("checker '; rm -rf /' $(id)")
        self.assertEqual(self.resolve(request).argv[2:], ("; rm -rf /", "$(id)"))
        for text in ("npm install", "pip install x", "uv run pytest", "", "a 'b"):
            with self.subTest(text), self.assertRaises(ValueError):
                dependencies.parse(text)
        for text in ("make test", "/bin/ps ax", "../checker", "cargo install x"):
            with self.subTest(text), self.assertRaises(ValueError):
                self.resolve(dependencies.parse(text))
        self.assertEqual(
            dependencies.parse("./node_modules/.bin/checker -q"), ["checker", "-q"]
        )

    def test_pnpm_launcher_resolves_to_its_program(self):
        self.package()
        store = self.root / "node_modules/.pnpm/runner@1/node_modules/runner"
        store.mkdir(parents=True)
        (store / "package.json").write_text('{"bin": "run.cjs"}')
        (store / "run.cjs").write_text("")
        (self.root / "node_modules/runner").symlink_to(store)
        self.write("node_modules/.bin/runner", "#!/bin/sh\nexec node run.cjs\n")
        self.assertEqual(
            self.resolve(["runner"]).argv[1],
            "./node_modules/.pnpm/runner@1/node_modules/runner/run.cjs",
        )

    def test_links_outside_are_refused(self):
        self.package()
        outside = self.base / "linked"
        outside.mkdir()
        link = self.root / "node_modules/linked"
        link.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "point outside node_modules.*linked"):
            self.resolve()
        link.unlink()
        nested = self.root / "node_modules/checker/deep"
        nested.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "checker/deep"):
            self.resolve()
        nested.unlink()
        # A link that leads nowhere is common in published packages.
        nested.symlink_to(self.base / "missing")
        self.resolve()
        whole = self.root / "node_modules"
        whole.rename(self.base / "elsewhere")
        whole.symlink_to(self.base / "elsewhere")
        with self.assertRaisesRegex(ValueError, "node_modules is a link"):
            self.resolve()

    def test_workspace_package_uses_the_copy(self):
        self.package()
        self.write("packages/fees/index.js")
        (self.root / "node_modules/fees").symlink_to("../packages/fees")
        plan = self.resolve(files={"packages/fees/index.js": ""})
        self.assertIn(("node_modules/fees", "packages/fees"), plan.links)

    def test_package_names_are_not_credentials(self):
        self.package(dependencies={"jsonwebtoken": "^9.0.2"})
        self.assertIn("package.json", self.resolve().extras)
        for value in (
            {"config": {"password": "horse-battery"}},
            {"dependencies": {"a": "git+https://ana:horse@example.com/a.git"}},
        ):
            self.package(**value)
            self.assertNotIn("package.json", dependencies.extras(self.root, {})[0])

    def test_python_editable_installs(self):
        venv = self.root / ".venv"
        site = venv / "lib/python3.14/site-packages"
        site.mkdir(parents=True)
        (venv / "bin").mkdir()
        (venv / "pyvenv.cfg").write_text("home = /opt/example/bin\n")
        python = self.base / "runtime/bin/python3.14"
        python.parent.mkdir(parents=True)
        python.write_text("")
        (venv / "bin/python").symlink_to(python)
        self.write(".venv/bin/pytest", "#!/bin/sh\n'''exec' \"/a b/python\" \"$0\"\n")
        (site / "shop.pth").write_text(str(self.root / "src") + "\n")
        plan = self.resolve(["pytest", "-q"])
        self.assertEqual(plan.argv, ("./.venv/bin/python", "./.venv/bin/pytest", "-q"))
        self.assertEqual(plan.python_path, ("src",))
        finder = site / "__editable___shop_finder.py"
        finder.write_text(
            f"MAPPING: dict = {{'shop': {str(self.root / 'lib/shop')!r}}}"
        )
        self.assertEqual(self.resolve(["python"]).python_path, ("src", "lib"))
        finder.write_text(f"MAPPING = {{'other': {str(self.base / 'other')!r}}}")
        with self.assertRaisesRegex(ValueError, "point outside .venv"):
            self.resolve(["pytest"])

    def test_cargo_checks_every_crate(self):
        rustc = self.base / "toolchain/bin/rustc"
        rustc.parent.mkdir(parents=True)
        for name in ("rustc", "cargo"):
            rustc.with_name(name).write_text("")
        clang = self.base / "tools/usr/bin/clang"
        clang.parent.mkdir(parents=True)
        clang.write_text("")
        home = self.base / "cargo"
        cache = home / "registry/cache/index.crates.io-1"
        cache.mkdir(parents=True)
        (cache / "fees-1.0.0.crate").write_bytes(b"crate")
        lock = (
            '[[package]]\nname="shop"\nversion="0.1.0"\n[[package]]\nname="fees"\n'
            f'version="1.0.0"\nsource="{dependencies.REGISTRY}"\nchecksum="%s"\n'
        )
        with (
            patch.object(compiled_tests, "executable", return_value=str(rustc)),
            patch.object(compiled_tests, "CLT", self.base / "tools"),
            patch.dict(os.environ, CARGO_HOME=str(home)),
        ):
            with self.assertRaisesRegex(ValueError, "Cargo.lock is missing"):
                self.resolve(["cargo", "test"])
            self.write("Cargo.lock", lock % dependencies.digest(b"crate"))
            plan = self.resolve(["cargo", "test", "--lib"])
            self.assertEqual(plan.argv[1:], ("test", "--locked", "--offline", "--lib"))
            self.assertFalse(plan.folders)
            scratch = self.base / "run"
            scratch.mkdir()
            project_tests._copy(plan, {}, scratch)
            self.assertTrue(
                (
                    scratch / "cargo" / cache.relative_to(home) / "fees-1.0.0.crate"
                ).is_file()
            )
            (cache / "fees-1.0.0.crate").write_bytes(b"changed")
            other = self.base / "second"
            other.mkdir()
            with self.assertRaisesRegex(ValueError, "does not match Cargo.lock"):
                project_tests._copy(plan, {}, other)
            self.write("Cargo.lock", (lock % "0").replace("registry+", "git+"))
            with self.assertRaisesRegex(ValueError, "cargo vendor"):
                self.resolve(["cargo", "test"])


class Approval(Project):
    def approve(self):
        self.package()
        session = self.session()
        session.command("/test setup")
        self.yes.reset_mock()
        return session

    def test_decline_show_and_forget(self):
        self.package()
        session = self.session()
        self.yes.return_value = False
        with patch("builtins.print") as shown:
            session.command("/test setup")
        text = " ".join(str(c) for c in shown.call_args_list)
        for part in ("checker/cli.js --quick", "node_modules", "10 minutes", "native"):
            self.assertIn(part, text)
        self.assertIsNone(project_tests.approved(session.store))
        self.yes.return_value = True
        session.command("/test setup checker --all")
        self.assertIn("--all", project_tests.approved(session.store)["command"])
        session.command("/test show")
        session.command("/test forget")
        self.assertIsNone(project_tests.approved(session.store))
        with self.assertRaisesRegex(ValueError, "Use /test"):
            session.command("/test remove")

    def test_any_change_needs_a_new_approval(self):
        session = self.approve()
        project_tests.current(session, session.files)
        changes = {
            "lockfiles": ("package-lock.json", '{"lockfileVersion": 2}'),
            "test script": (
                "package.json",
                '{"scripts": {"test": "checker  --quick"}}',
            ),
            "dependencies": ("node_modules/checker/package.json", '{"bin": "cli.js"}'),
            "tool": ("node_modules/checker/cli.js", "#!/usr/bin/env node\n//x"),
        }
        for part, (name, text) in changes.items():
            path = self.root / name
            original, info = path.read_text(), path.stat()
            path.write_text(text)
            session.reset()
            with (
                self.subTest(part),
                patch.object(project_tests, "execute") as execute,
                self.assertRaisesRegex(ValueError, f"changed · .*{part}"),
            ):
                session.command("/test")
            execute.assert_not_called()
            path.write_text(original)
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        session.reset()
        project_tests.current(session, session.files)
        self.node.write_text("new")
        with self.assertRaisesRegex(ValueError, "executable"):
            project_tests.current(session, session.files)

    def test_proposed_script_cannot_reuse_the_approval(self):
        session = self.approve()
        files = {**session.files, "package.json": '{"scripts": {"test": "node x.js"}}'}
        with self.assertRaisesRegex(ValueError, "changed"):
            project_tests.current(session, files)

    def test_change_during_the_question(self):
        self.package()
        session = self.session()

        def answer(question):
            self.write("package-lock.json", "{}")
            return True

        self.yes.side_effect = answer
        with self.assertRaisesRegex(ValueError, "Nothing approved"):
            session.command("/test setup")
        self.assertIsNone(project_tests.approved(session.store))

    def test_run_uses_the_approved_command_and_records_the_result(self):
        session = self.approve()
        with (
            patch.object(project_tests, "execute", return_value=(0, "  2 passing")),
            patch.object(app, "test") as builtin,
        ):
            session.command("/test")
        builtin.assert_not_called()
        self.assertIn("approved command", self.yes.call_args.args[0])
        entry = session.history[-1]
        self.assertTrue(entry["test_result"])
        self.assertIn("approved command", entry["content"])
        self.assertEqual(project_tests.approved(session.store)["tests"], 2)

    def test_honest_verdicts(self):
        session = self.approve()
        plan = project_tests.current(session, session.files)

        def verdict(code, text, files=None):
            number = project_tests.count(plan.kind, text)
            row = project_tests.approved(session.store)
            return project_tests.judge(
                session, files or session.files, row, "test_commands", code, number
            )

        self.assertEqual(verdict(1, "  9 passing")[0], False)
        self.assertEqual(verdict(0, "  0 passing")[0], False)
        passed, reason = verdict(0, "all good")
        self.assertTrue(passed)
        self.assertIn("number of tests unknown", reason)
        self.assertTrue(verdict(0, "  3 passing")[0])
        proposal = {**session.files, "fees.js": "changed"}
        passed, reason = verdict(0, "  1 passing", proposal)
        self.assertFalse(passed)
        self.assertIn("gave 3", reason)
        self.assertTrue(verdict(0, "  3 passing", proposal)[0])
        proposal["fees.test.js"] = "// fewer tests on purpose"
        self.assertTrue(verdict(0, "  1 passing", proposal)[0])

    def test_test_configuration_belongs_to_the_authorization(self):
        session = self.approve()
        before = project_tests.scripts(session, session.files)
        after = {**session.files, "jest.config.js": "module.exports = {}"}
        self.assertNotEqual(before, project_tests.scripts(session, after))
        session.command("/test forget")
        self.assertNotIn("jest.config.js", project_tests.scripts(session, after))

    def test_model_measurements_keep_the_built_in_runner(self):
        self.approve()
        task = evaluation.TASKS[0]
        edit = {"file": "extra_note.py", "before": "", "after": "NOTE = 1\n"}
        reply = {"edits": [edit]}
        with (
            patch("continuum_code.models.providers.propose", return_value=reply),
            patch(
                "continuum_code.execution.runner.test", return_value=(True, "")
            ) as builtin,
            patch.object(project_tests, "execute") as execute,
        ):
            self.assertEqual(evaluation.solve(None, task, 3), ["pass", 1])
        builtin.assert_called_once()
        execute.assert_not_called()


class Results(unittest.TestCase):
    def test_counts(self):
        cases = (
            ("node", "Tests:       1 failed, 3 passed, 4 total", 3),
            ("node", "Tests:       2 failed, 2 total", 0),
            ("node", "      Tests  2 passed (2)", 2),
            ("node", " 12 passing (3ms)\n 1 pending", 12),
            ("node", "# tests 4\n# pass 4\n# fail 0", 4),
            ("node", "ℹ pass 5\nℹ fail 0", 5),
            ("node", "done", None),
            ("python", "===== 2 failed, 3 passed, 1 skipped in 0.12s =====", 3),
            ("python", "4 passed in 0.01s", 4),
            ("python", "==== 1 skipped in 0.01s ====", 0),
            ("python", "==== no tests ran in 0.01s ====", 0),
            ("python", "Ran 5 tests in 0.001s\n\nOK (skipped=2)", 3),
            (
                "python",
                "Ran 6 tests in 0.1s\n\nFAILED (failures=2, errors=1, expected failures=1)",
                3,
            ),
            (
                "cargo",
                "test result: ok. 2 passed; 0 failed\ntest result: ok. 1 passed;",
                3,
            ),
            ("cargo", "Finished", None),
        )
        for kind, text, expected in cases:
            with self.subTest(text):
                self.assertEqual(project_tests.count(kind, text), expected)


if __name__ == "__main__":
    unittest.main()
