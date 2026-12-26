"""Check the optional Rust lexer against the original source token stream."""

import random
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import install
from continuum_code.execution import compiled_tests
from continuum_code.workspace import native_index, source_symbols


class IndexBackend(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.binary = self.folder / "continuum"
        self.binary.touch()
        self.enterContext(
            patch.object(
                native_index, "__loader__", SimpleNamespace(archive=str(self.binary))
            )
        )
        native_index.backend.cache_clear()
        self.addCleanup(native_index.backend.cache_clear)

    def test_invalid_or_missing_binary_uses_python(self):
        digest = sha256(b"actual").hexdigest()
        path = install.library(self.binary, digest)
        with (
            patch.object(native_index, "NATIVE_SHA256", digest),
            patch("ctypes.CDLL") as load,
        ):
            for state in ("missing", "wrong bytes", "symlink", "writable"):
                path.unlink(missing_ok=True)
                if state == "wrong bytes":
                    path.write_bytes(b"modified")
                if state == "symlink":
                    other = self.folder / "untrusted"
                    other.write_bytes(b"actual")
                    path.symlink_to(other)
                if state == "writable":
                    path.write_bytes(b"actual")
                    path.chmod(0o666)
                native_index.backend.cache_clear()
                self.assertIsNone(native_index.backend(), state)
                self.assertIn(
                    ("definition", "run", 1),
                    source_symbols.extract("file.js", "function run() {}\n" * 20),
                )
            load.assert_not_called()

    def test_bypass_without_loading(self):
        with patch.object(native_index, "backend") as load:
            for text in ("tiny", "é" * 512, "x" * 100_001):
                self.assertIsNone(native_index.tokens(text, "web"))
            load.assert_not_called()

    @unittest.skipUnless(compiled_tests.executable("rust"), "Rust compiler unavailable")
    def test_compiled_lexer_parity(self):
        lib, digest = install.compile_index(
            self.binary, compiled_tests.executable("rust")
        )
        lib.rename(install.library(self.binary, digest))
        self.enterContext(patch.object(native_index, "NATIVE_SHA256", digest))
        self.assertIsNotNone(native_index.backend())
        from continuum_code.worlds.engine.singularity import DEFAULTS, Engine

        for theme in ("Sakura", "Space Station", "Eclipse"):

            def frame(theme=theme):
                engine = Engine(
                    DEFAULTS
                    | {
                        "theme": theme,
                        "color": "truecolor",
                        "scene_time": "night",
                        "color_mix": 24,
                    }
                )
                engine.draw(1, 1, 68, 22, now=engine.react.last + 0.125)
                return engine.front

            with patch.dict("os.environ", TERM="xterm", NO_COLOR=""):
                with patch.object(
                    native_index, "pack_cells", wraps=native_index.pack_cells
                ) as pack:
                    actual = frame()
                    self.assertTrue(pack.called)
                with patch.object(native_index, "backend", return_value=None):
                    self.assertEqual(actual, frame(), theme)
        rng = random.Random(370)
        for lang in ("web", "go", "rs"):
            fragments = [
                "import",
                '"./module"',
                "/* x\ny */",
                "::",
                ":=",
                "_",
                "A",
                "113",
                ".",
                "$free",
                "(",
                ")",
                "\x1f",
                "\n",
                "/*/* */ */" if lang == "rs" else "/* text */",
                "// hello\n",
                '"' + "a" * 270 + '"',
                chr(96) + "a\nb" + chr(96),
                '"a\\"b"',
                "\x00",
                "\v",
            ]
            for _ in range(40):
                value = " ".join(rng.choices(fragments, k=180))
                self.assertEqual(
                    native_index.tokens(value, lang),
                    list(source_symbols._tokens(value, lang)),
                )
            text = "(" * 100_000
            self.assertEqual(len(native_index.tokens(text, lang)), len(text))
        for lang, suffix in (
            ("web", "/regex/"),
            ("rs", "'life"),
            ("rs", 'r##"str"##'),
            ("go", '"unterminated'),
        ):
            self.assertIsNone(native_index.tokens(" " * 256 + suffix, lang))
