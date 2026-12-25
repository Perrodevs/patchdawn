"""Run a local HTTP server in memory and substitute every installer subprocess."""

import hashlib
import http.client
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import updates
from tools.bootstrap import bootstrap

VERSION = bootstrap.VERSION


def fixture(version=VERSION, extra=()):
    data = io.BytesIO()
    entries = [
        ("install.py", b"raise AssertionError('never execute this fixture')"),
        ("continuum_code/terminal/terminal_ui.py", f'VERSION = "{version}"'),
        ("docs/index.html", b"unused"),
        *extra,
    ]
    with zipfile.ZipFile(data, "w") as archive:
        for path, content in entries:
            entry = zipfile.ZipInfo(f"PatchDawn-{VERSION}/{path}")
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    return data.getvalue()


class Server(http.server.BaseHTTPRequestHandler):
    """Serve real HTTP request and response bytes without binding a port."""

    def setup(self):
        self.rfile = io.BytesIO(self.request.data)
        self.wfile = self.request.reply

    def finish(self):
        self.request.response = self.wfile.getvalue()
        super().finish()

    def log_message(self, *args):
        pass

    def do_GET(self):
        url = "https://" + self.headers["Host"] + self.path
        self.server.requests.append(url)
        body = self.server.routes[url]
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:-3] if self.server.cut == url else body)


class MemorySocket:
    def __init__(self, server):
        self.data = bytearray()
        self.reply = io.BytesIO()
        self.server = server

    def sendall(self, data):
        self.data.extend(data)

    def makefile(self, mode):
        Server(self, ("127.0.0.1", 0), self.server)
        return io.BytesIO(self.response)

    def close(self):
        pass


class Download(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.home),
                CONTINUUM_HOME=str(self.home / "data"),
                CONTINUUM_OFFLINE="",
                FAKE_TOKEN="never forwarded",
            )
        )
        self.enterContext(patch.object(tempfile, "tempdir", str(self.home)))
        self.enterContext(patch.object(updates.network, "guard"))
        self.target = self.home / ".local/bin/patchdawn"
        self.run_process = self.enterContext(patch.object(subprocess, "run"))
        self.run_process.return_value.stdout = f"PatchDawn {VERSION}\n".encode()
        self.cut = None
        self.requests = []
        self.routes = {
            updates.API: json.dumps(
                {"id": updates.REPO_ID, "full_name": updates.REPO}
            ).encode()
        }
        self.tag = f"{updates.API}/releases/tags/v{VERSION}"
        self.archive(fixture())

        def connection(host, **kwargs):
            conn = http.client.HTTPConnection(host, **kwargs)
            conn.sock = MemorySocket(self)
            return conn

        self.enterContext(
            patch.object(http.client, "HTTPSConnection", side_effect=connection)
        )

    def archive(self, blob):
        release = updates.Release(VERSION, hashlib.sha256(blob).hexdigest(), len(blob))
        self.url = release.url
        self.sums = release.url.rsplit("/", 1)[0] + "/SHA256SUMS.txt"
        self.routes[self.tag] = json.dumps(
            {
                "tag_name": f"v{VERSION}",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": release.filename,
                        "browser_download_url": release.url,
                        "size": release.size,
                        "digest": f"sha256:{release.digest}",
                        "state": "uploaded",
                    }
                ],
            }
        ).encode()
        self.routes[self.sums] = f"{release.digest}  {release.filename}\n".encode()
        self.routes[self.url] = blob

    def untouched(self):
        self.run_process.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_clean_install_contract_and_version_probe(self):
        def observe(args, *, cwd, env, **kw):
            self.assertTrue((cwd / "install.py").is_file())
            self.assertFalse((cwd / "docs").exists())
            self.assertTrue(kw["check"])
            self.assertEqual(kw["stdin"], subprocess.DEVNULL)
            self.assertNotIn("FAKE_TOKEN", env)
            self.assertEqual(env["PATCHDAWN_NO_UPDATE"], "1")
            return self.run_process.return_value

        self.run_process.side_effect = observe
        bootstrap.bootstrap()
        self.assertEqual(self.requests, [updates.API, self.tag, self.sums, self.url])
        prefix = [sys.executable, "-I", "-B", "install.py"]
        self.assertEqual(
            [call.args[0] for call in self.run_process.call_args_list],
            [prefix, [*prefix, "--check"], [str(self.target), "--version"]],
        )
        self.assertEqual(list(self.home.iterdir()), [self.home / ".local"])
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_local_release_round_trip_without_running_the_installer(self):
        from install import MODULES, RUST_SOURCE, SOURCE
        from package_macos import package

        with tempfile.TemporaryDirectory() as tmp:
            release = package(Path(tmp))
            self.archive(release.read_bytes())
            self.routes[self.sums] = release.with_name("SHA256SUMS.txt").read_bytes()

        expected = {"install.py", RUST_SOURCE, *(f"{k}.py" for k in MODULES)}

        def check(args, *, cwd, **kw):
            paths = {
                p.relative_to(cwd).as_posix() for p in cwd.rglob("*") if p.is_file()
            }
            self.assertEqual(paths, expected)
            for name in expected:
                self.assertEqual(
                    (cwd / name).read_bytes(), (SOURCE / name).read_bytes()
                )
            return self.run_process.return_value

        self.run_process.side_effect = check
        bootstrap.bootstrap()
        self.assertEqual(self.requests, [updates.API, self.tag, self.sums, self.url])
        self.assertEqual(self.run_process.call_count, 3)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.run_process.call_args.kwargs["cwd"].exists())

    def test_bad_checksum_or_archive_never_opens_zip(self):
        for path in [self.sums, self.url]:
            with self.subTest(path=path), patch.object(zipfile, "ZipFile") as opened:
                original = self.routes[path]
                self.routes[path] = bytes([original[0] ^ 1]) + original[1:]
                with self.assertRaisesRegex(
                    ValueError, "checksums disagree|digest mismatch"
                ):
                    bootstrap.bootstrap()
                self.routes[path] = original
                opened.assert_not_called()
                self.untouched()

    def test_cut_transfer_never_reaches_zip(self):
        for url in (self.url, self.sums):
            self.cut = url
            with (
                self.subTest(path=self.cut),
                patch.object(zipfile, "ZipFile") as opened,
            ):
                with self.assertRaisesRegex(ValueError, "Incomplete"):
                    bootstrap.bootstrap()
                opened.assert_not_called()
                self.untouched()

    def test_ambiguous_checksum(self):
        self.routes[self.sums] *= 2
        with self.assertRaisesRegex(ValueError, "checksums disagree"):
            bootstrap.bootstrap()
        self.untouched()
        self.assertNotIn(self.url, self.requests)

    def test_mismatched_tag(self):
        metadata = json.loads(self.routes[self.tag])
        self.routes[self.tag] = json.dumps(metadata | {"tag_name": "v0.0.1"}).encode()
        with self.assertRaisesRegex(ValueError, "matching stable release"):
            bootstrap.bootstrap()
        self.untouched()

    def test_mismatched_version_inside_archive(self):
        self.archive(fixture("0.0.1"))
        with self.assertRaisesRegex(ValueError, "contents"):
            bootstrap.bootstrap()
        self.untouched()

    def test_no_case_collision_or_traversal(self):
        for path in ("INSTALL.PY", "../escape.py", "continuum_code/../../escape.py"):
            self.archive(fixture(extra=[(path, b"bad")]))
            with self.assertRaisesRegex(ValueError, "release path"):
                bootstrap.bootstrap()
            self.untouched()

    def test_disk_refuses_write(self):
        with (
            patch.object(os, "access", return_value=False),
            self.assertRaises(PermissionError),
        ):
            bootstrap.bootstrap()
        self.untouched()

    def test_existing_folder_kept_on_failure(self):
        parent = self.home / ".local"
        parent.mkdir(mode=0o755)
        self.run_process.side_effect = subprocess.CalledProcessError(1, "install.py")
        with self.assertRaises(subprocess.CalledProcessError):
            bootstrap.bootstrap()
        self.assertEqual(self.run_process.call_count, 1)
        self.assertEqual(list(parent.iterdir()), [])

    def test_unexpected_version_never_reports_success(self):
        self.run_process.return_value.stdout = b"PatchDawn 0.0.1"
        with (
            patch.object(sys, "argv", ["bootstrap.py"]),
            patch("builtins.input", return_value="yes"),
            patch.object(bootstrap.onboarding, "offer_setup") as offer,
            self.assertRaisesRegex(SystemExit, "different version"),
        ):
            bootstrap.main()
        offer.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_decline_before_download(self):
        with patch.object(sys, "argv", ["bootstrap.py"]):
            for answer in ("", "no", EOFError, KeyboardInterrupt):
                with (
                    patch("builtins.input", side_effect=[answer]),
                    self.assertRaisesRegex(SystemExit, "cancelled"),
                ):
                    bootstrap.main()
        self.assertEqual(self.requests, [])
        self.untouched()

    def test_offline_never_connects(self):
        with (
            patch.dict(os.environ, CONTINUUM_OFFLINE="1"),
            self.assertRaises(updates.network.OfflineError),
        ):
            bootstrap.bootstrap()
        self.assertEqual(self.requests, [])
        self.untouched()
