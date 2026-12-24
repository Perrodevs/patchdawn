"""Research shows what leaves, keeps sources apart and admits what is missing."""

import io
import ipaddress
import json
import os
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from continuum_code.core import app, profiles
from continuum_code.knowledge import answers, research, web
from continuum_code.models.providers import Model


class Research(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.note = base / "puente.txt"
        self.note.write_text("El puente se terminó en 1890 según el archivo local.")
        self.s = app.Session(None, profile=profiles.Profile("Companion", "Companion"))
        self.s.model = Model("LM Studio", "m")
        self.addCleanup(self.s.store.db.close)
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.enterContext(
            patch(
                "continuum_code.memory.context_window.loaded_limit",
                return_value=(8192, True),
            )
        )
        self.enterContext(patch.object(answers, "ask", side_effect=self.reply))
        self.enterContext(patch.object(research, "ask", side_effect=self.reply))
        self.fetched = []
        self.fetch = self.enterContext(
            patch.object(web, "fetch", side_effect=self.serve)
        )
        self.pairs = [("1", "2", "Dan años distintos.")]
        self.sent = []

    def reply(self, model, messages, **options):
        text = messages[-1]["content"]
        self.sent.append(text)
        keys = options["shape"]["properties"]
        if "parts" in keys:
            return {
                "parts": [
                    {
                        "question": "¿Cuándo se terminó el puente?",
                        "search": "puente historia 1890",
                    },
                    {"question": "¿Quién pagó la obra?", "search": "puente dinero"},
                ]
            }
        if "pairs" in keys:
            names = ("first", "second", "why")
            return {"pairs": [dict(zip(names, p, strict=True)) for p in self.pairs]}
        if "english" in keys:
            return {"spanish": [], "english": []}
        claims = []
        if "Cuándo" in text.rpartition("Question ·")[2]:
            for year in ("1890", "1902"):
                for number in "123":
                    if f"[{number}]" in text and f"terminó en {year}" in text:
                        claims.append(
                            {
                                "source": number,
                                "quote": f"se terminó en {year}",
                                "text": f"Se terminó en {year}.",
                            }
                        )
                        break
        return {"claims": claims, "missing": ""}

    def serve(self, url):
        self.fetched.append(url)
        query = parse_qs(urlsplit(url).query)
        if "gsrsearch" in query:
            pages = [
                {
                    "pageid": 7,
                    "index": 1,
                    "title": "Puente",
                    "fullurl": "https://es.wikipedia.org/wiki/Puente",
                }
            ]
            return "application/json", json.dumps({"query": {"pages": pages}})
        text = "El puente es de hierro.\n== Historia ==\nEl puente se terminó en 1902 con retraso."
        return "application/json", json.dumps({"query": {"pages": [{"extract": text}]}})

    def run_line(self, line):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def test_disagreement_gaps_and_references(self):
        self.run_line(f"/library add {self.note}")
        text = self.run_line("/research ¿Cuándo y cómo se hizo el puente?")
        self.assertIn("es.wikipedia.org · puente historia\n", text)
        self.assertEqual(text.count("Se terminó en 1890."), 1)
        self.assertIn("Se terminó en 1890. [1]", text)
        self.assertIn("Se terminó en 1902. [2]", text)
        self.assertIn("Sources disagree\n  · Dan años distintos.", text)
        self.assertIn("No evidence · ¿Quién pagó la obra?", text)
        self.assertIn("[1] puente · your library", text)
        self.assertIn("https://es.wikipedia.org/wiki/Puente · read 20", text)
        self.assertIn("Historia · “se terminó en 1902”", text)
        self.assertEqual(
            {urlsplit(u).hostname for u in self.fetched}, {"es.wikipedia.org"}
        )
        self.assertNotIn("1890", " ".join(self.fetched))
        self.assertIn("disagree", self.run_line("/research open 1"))
        self.assertIn("1 ·", self.run_line("/research"))
        self.run_line("/research remove 1")
        with self.assertRaises(ValueError):
            self.s.command("/research open 1")

    def test_without_a_yes_or_offline_nothing_is_sent(self):
        self.run_line(f"/library add {self.note}")
        self.yes.return_value = False
        text = self.run_line("/research ¿Cuándo se terminó el puente?")
        self.assertIn("Only one source supports this", text)
        self.assertEqual(self.fetched, [])
        self.yes.return_value = True
        with patch.object(research.network, "active", return_value=True):
            text = self.run_line("/research ¿Cuándo se terminó el puente?")
        self.assertIn("Offline mode is on", text)
        self.assertEqual(self.fetched, [])

    def test_nothing_to_read_is_said(self):
        self.yes.return_value = False
        with self.assertRaisesRegex(ValueError, "nothing to read"):
            self.s.command("/research ¿Cuándo se terminó el puente?")
        self.yes.return_value = True
        self.fetch.side_effect = web.WebError("es.wikipedia.org did not answer.")
        text = self.run_line("/research ¿Cuándo se terminó el puente?")
        self.assertIn("Nothing saved", text)
        self.assertIn("Not read · es.wikipedia.org did not answer.", text)

    def test_invented_contradictions_inside_one_source_are_ignored(self):
        self.run_line(f"/library add {self.note}")
        self.pairs = [
            ("1", "1", "Igual."),
            ("2", "1", "Años."),
            ("1", "2", "Otra vez."),
        ]
        text = self.run_line("/research ¿Cuándo se terminó el puente?")
        self.assertIn("Años.", text)
        self.assertNotIn("Igual.", text)
        self.assertNotIn("Otra vez.", text)

    def test_unsafe_addresses_stop_before_anything(self):
        for url in (
            "http://example.com/a",
            "https://user:pw@example.com/",
            "https://example.com:8443/",
        ):
            with self.assertRaises(ValueError, msg=url):
                self.s.command(f"/research puente {url}")
        self.assertEqual(self.sent, [])
        with self.assertRaisesRegex(ValueError, "what you want to know"):
            self.s.command("/research https://example.com/a")


class Web(unittest.TestCase):
    def test_private_addresses_are_never_dialed(self):
        for address in (
            "127.0.0.1",
            "10.0.0.8",
            "192.168.1.1",
            "169.254.169.254",
            "::1",
            "fe80::1",
            "fd00::1",
            "::ffff:10.0.0.1",
            "0.0.0.0",
            "100.64.0.1",
        ):
            family = socket.AF_INET6 if ":" in address else socket.AF_INET
            good = (socket.AF_INET, 1, 6, "", ("93.184.216.34", 443))
            with (
                patch.object(
                    socket,
                    "getaddrinfo",
                    return_value=[good, (family, 1, 6, "", (address, 443))],
                ),
                patch.object(socket, "socket", side_effect=AssertionError(address)),
                self.assertRaisesRegex(web.WebError, "private"),
            ):
                web.fetch("https://example.com/")
        self.assertTrue(ipaddress.ip_address("93.184.216.34").is_global)

    def serve(self, *replies):
        """Run fetch against scripted replies, without any connection."""
        made = []

        def connection(host, timeout):
            status, headers, body = replies[len(made)]
            conn, reply = MagicMock(), MagicMock()
            reply.status = status
            reply.getheader.side_effect = lambda name, default="": headers.get(
                name, default
            )
            reply.headers.get_content_type.return_value = headers.get(
                "type", "text/html"
            )
            reply.headers.get_content_charset.return_value = None
            reply.read1.side_effect = [body, b""]
            conn.getresponse.return_value = reply
            made.append((host, conn))
            return conn

        self.enterContext(patch.object(web, "_connect"))
        self.enterContext(
            patch.object(web.http.client, "HTTPSConnection", side_effect=connection)
        )
        return made

    def test_redirects_stay_on_the_site(self):
        made = self.serve(
            (301, {"Location": "https://www.example.com/b"}, b""),
            (302, {"Location": "https://other.example/c"}, b""),
        )
        with self.assertRaisesRegex(web.WebError, "did not approve"):
            web.fetch("https://example.com/a")
        self.assertEqual([host for host, _ in made], ["example.com", "www.example.com"])
        headers = made[0][1].request.call_args.kwargs["headers"]
        self.assertEqual(set(headers), {"User-Agent", "Accept"})

    def test_pages_are_text_within_a_limit(self):
        self.serve(
            (200, {}, b"<title>A &amp; B</title><body><p>Hola</p></body>"),
            (200, {"type": "application/zip"}, b"PK"),
            (200, {}, b"x" * (web.LIMIT + 1)),
        )
        title, sections = web.page("https://example.com/")
        self.assertEqual(title, "A & B")
        self.assertIn("Hola", str(sections))
        with self.assertRaisesRegex(web.WebError, "not a page"):
            web.page("https://example.com/")
        with self.assertRaisesRegex(web.WebError, "too large"):
            web.page("https://example.com/")


if __name__ == "__main__":
    unittest.main()
