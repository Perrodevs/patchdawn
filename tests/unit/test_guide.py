"""The offline guide must match the program it teaches."""

import json
import re
import unittest
from pathlib import Path

import package_macos
from continuum_code.core import profiles
from continuum_code.core.app import COMMANDS
from continuum_code.terminal import banner
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.worlds.gallery import catalog

ROOT = Path(__file__).parents[2]
DOCS = ROOT / "docs"
SITE = DOCS / "site"


def read(name):
    return (SITE / name).read_text(encoding="utf-8")


class GuideTests(unittest.TestCase):
    def test_every_command_is_documented_with_its_reach(self):
        text = read("content/commands.js")
        names = re.findall(r'^  add\("\w+", "\w+", "([\w-]+)"', text, re.MULTILINE)
        self.assertEqual(sorted("/" + n for n in names), sorted(COMMANDS))
        entries = re.split(r'^  add\("\w+", "\w+", ', text, flags=re.MULTILINE)[1:]
        chat = {
            "/" + re.match(r'"([\w-]+)"', entry).group(1)
            for entry in entries
            if re.search(r"\bchat: 1\b", entry)
        }
        self.assertEqual(chat, set(profiles.CHAT_COMMANDS) & set(COMMANDS))
        # The guide describes the published version, which main may be ahead of.
        shown = re.search(r'PD\.current = "(\d+\.\d+\.\d+)"', text)[1]
        self.assertLessEqual(
            [int(n) for n in shown.split(".")], [int(n) for n in VERSION.split(".")]
        )

    def test_every_file_is_packaged_and_nothing_is_loaded_from_outside(self):
        page = (DOCS / "index.html").read_text(encoding="utf-8")
        used = re.findall(r'(?:src|href)="(site/[^"#]+)"', page)
        self.assertGreater(len(used), 15)
        files = {
            p.relative_to(ROOT).as_posix()
            for p in SITE.rglob("*")
            if p.is_file() and not p.name.startswith(".")
        }
        self.assertLessEqual({"docs/" + name for name in used}, files)
        self.assertLessEqual(files, set(package_macos.CONTENTS))
        self.assertIn("docs/index.html", package_macos.CONTENTS)
        self.assertNotRegex(page, r'(?:src|href)="(?:https?:)?//')
        # Safari refuses these on pages opened from a folder.
        self.assertNotRegex(page, r'crossorigin|type="module"')
        for path in SITE.rglob("*.css"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"url\([\"']?http")
        for path in (SITE / "js").glob("*.js"):
            self.assertNotRegex(
                path.read_text(encoding="utf-8"),
                r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\s*\(",
            )

    def test_internal_links_reach_a_lesson(self):
        lessons, links = {"commands", "terminal", "progress"}, set()
        for path in [*(SITE / "content").glob("*.js"), SITE / "js/studio.js"]:
            text = path.read_text(encoding="utf-8")
            for area, name in re.findall(r'\bA\("([\w-]+)", "([\w-]+)"', text):
                lessons |= {area, f"{area}/{name}"}
            if path.name in ("fix.js", "missions.js"):
                area = "fix" if path.name == "fix.js" else "academy"
                pattern = r'^  fix\("([\w-]+)"' if area == "fix" else r'\{ id: "(\w+)"'
                found = re.findall(pattern, text, re.MULTILINE)
                self.assertGreater(len(found), 9)
                lessons |= {area, *(f"{area}/{name}" for name in found)}
            links |= set(re.findall(r"\]\(([a-z][\w-]*/[\w-]+)", text))
        lessons |= {"commands/" + name.lstrip("/") for name in COMMANDS}
        self.assertGreater(len(links), 10)
        self.assertEqual({x for x in links if x not in lessons}, set())

    def test_banner_and_worlds_match_the_program(self):
        data = json.loads(
            re.search(r"var BANNER = (\{.*?\});\n", read("js/studio.js"))[1]
        )
        self.assertEqual(data["large"], list(banner.LOGO))
        self.assertEqual(data["small"], list(banner.SMALL_LOGO))
        self.assertEqual(data["glyphs"], json.loads(json.dumps(banner.GLYPHS)))
        self.assertEqual(data["palettes"], json.loads(json.dumps(banner.PALETTES)))
        shown = re.findall(
            r'^    \["([^"]+)", "([\w-]+)", \[', read("js/studio.js"), re.MULTILINE
        )
        self.assertEqual(len(shown), 20)
        for _, slug in shown:
            self.assertIn(f'PD.worldFrames["{slug}"]', read(f"worlds/{slug}.js"))
        # Horizons is terminal-only until its previews are published. Keep
        # checking every other gallery world against the released guide.
        published = set(catalog.WORLDS) - catalog.HORIZONS.keys()
        self.assertLessEqual(published, {name for name, _ in shown})

    def test_recordings_do_not_carry_private_paths(self):
        for path in SITE.rglob("*.js"):
            text = path.read_text(encoding="utf-8")
            found = re.findall(r"/Users/(?!you\b)\w+|/private/tmp|scratchpad", text)
            self.assertEqual(found, [], path.name)


if __name__ == "__main__":
    unittest.main()
