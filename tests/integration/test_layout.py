"""Check the product boundary from outside the developer checkout."""

import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import install


class Layout(unittest.TestCase):
    def test_runtime_manifest(self):
        files = {
            p.relative_to(install.SOURCE).with_suffix("").as_posix()
            for p in (install.SOURCE / "continuum_code").rglob("*.py")
        }
        self.assertCountEqual(install.MODULES, [*files, "continuum"])

    def test_source_entry_points_are_interactive_only(self):
        for args in (["continuum.py"], ["-m", "continuum_code"]):
            with self.subTest(args=args):
                proc = subprocess.run(
                    [sys.executable, "-B", *args],
                    input=b"",
                    capture_output=True,
                    cwd=install.SOURCE,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn(b"Interactive only", proc.stderr)
                self.assertEqual(proc.stdout, b"")

    def test_zip_imports_without_checkout(self):
        code = """
import importlib, sys, zipfile
binary = sys.argv[1]
sys.path.insert(0, binary)
with zipfile.ZipFile(binary) as archive:
    for filename in archive.namelist():
        if filename == "__main__.py":
            continue
        name = filename[:-3].removesuffix("/__init__").replace("/", ".")
        module = importlib.import_module(name)
        assert module.__file__.startswith(binary + "/"), name
    from continuum_code.integrations.mcp.mcp_client import demo_source
    assert demo_source() == archive.read("continuum_code/integrations/mcp/mcp_demo.py")
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp).resolve() / "continuum"
            install.build(binary)
            subprocess.run(
                [sys.executable, "-I", "-c", code, str(binary)],
                cwd=tmp,
                check=True,
                timeout=15,
            )

    def test_legacy_native_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "continuum"
            digest = "a" * 64
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("native_index.py", f'NATIVE_SHA256 = "{digest}"\n')
            self.assertEqual(install._native(path), digest)
