import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.execution import web_check as web

PLAN = "index.html | fill name Ada | click save | expect result Guardado"
FILES = {"index.html": '<script src="main.js"></script>', "main.js": "let count=0",
         "other.html": "not shared", "extra.js": "not shared"}


class LocalTour(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        self.run_browser = self.enterContext(patch.object(web, "browser_run"))

    def test_allowlist(self):
        files, page, actions = web.tour_plan(FILES, PLAN)
        self.assertEqual(set(files), {"index.html", "main.js"})
        self.assertEqual(page, "index.html")
        self.assertEqual(len(actions), 3)

    def test_invalid(self):
        for spec in ("https://example.invalid/", "../index.html", "unknown.html",
                     "index.html | fill name Ada", "index.html | click body *",
                     "index.html" + " | click save" * 10 + " | expect result Saved",
                     "index.html | expect #id Saved"):
            with self.assertRaises(ValueError):
                web.tour(FILES, spec, lambda q: True)
        self.run_browser.assert_not_called()

    def test_offline_and_refusal(self):
        web.tour(FILES, PLAN, lambda q: False)
        with patch.object(web.network, "active", return_value=True), self.assertRaises(ValueError):
            web.tour(FILES, PLAN, lambda q: True)
        self.run_browser.assert_not_called()

    def test_missing_asset(self):
        with self.assertRaises(ValueError):
            web.tour_plan({"index.html": FILES["index.html"]}, PLAN)
