import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.execution import compiled_tests as compiled


class TestAdapters(unittest.TestCase):
    def test_discovery_and_missing_tools(self):
        with (
            patch.object(compiled, "executable", return_value=None),
            patch.object(compiled.subprocess, "Popen") as popen,
        ):
            self.assertFalse(
                compiled.run({"main.rs": "#[test] fn demo(){}"}, "rust")[0]
            )
            self.assertFalse(compiled.run({"x_test.go": "package demo"}, "go")[0])
            popen.assert_not_called()

    def test_runtime_permissions(self):
        root = Path("/tmp/test")
        profile = compiled._profile(root, root / "bin")
        self.assertNotIn("file-write", profile)
        self.assertNotIn("network", profile)
        self.assertNotIn("process-fork", profile)
        self.assertIn("deny default", profile)

    def test_group_go(self):
        files = {
            "demo/ok_test.go": "package demo",
            "demo/null_test.go": "package demo",
            "ok_test.go": "package main",
        }
        jobs = list(
            compiled._commands("go", files, Path("/a"), Path("/b"), "/go/bin/go")
        )
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0][2]["GOPROXY"], "off")
        self.assertEqual(jobs[0][2]["GOTOOLCHAIN"], "local")

    @unittest.skipUnless(
        compiled.executable("rust") and (compiled.CLT / "usr/bin/clang").is_file(),
        "rustc or Command Line Tools unavailable",
    )
    def test_rust(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "outside"
            code = """#[test]
fn isolated() {
    assert!(std::fs::write("OUTSIDE",b"bad").is_err());
    assert!(std::net::TcpListener::bind("127.0.0.1:0").is_err());
}""".replace("OUTSIDE", str(target))
            ok, log = compiled.run({"example.rs": code}, "rust")
            self.assertFalse(target.exists())
            self.assertTrue(ok, log)
            self.assertFalse(
                compiled.run(
                    {"example.rs": "#[test] fn fails() {assert!(false);}"}, "rust"
                )[0]
            )

    @unittest.skipUnless(compiled.executable("go"), "Go unavailable")
    def test_go(self):
        ok, log = compiled.run(
            {
                "example_test.go": 'package example\nimport "testing"\nfunc TestAnswer(t *testing.T){ if 1+1!=2 {t.Fail()} }'
            },
            "go",
        )
        self.assertTrue(ok, log)
