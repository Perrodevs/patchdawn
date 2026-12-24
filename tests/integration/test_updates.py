"""Exercise the release path without making any external connections."""

import hashlib
import io
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import install
import package_macos
from continuum_code.core import updates

REAL_GET = updates._get


def metadata(release):
    return {
        "tag_name": "v" + release.version,
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": release.filename,
                "size": release.size,
                "digest": "sha256:" + release.digest,
                "state": "uploaded",
                "browser_download_url": release.url,
            }
        ],
    }


def release_for(blob, version=package_macos.VERSION):
    return updates.Release(version, hashlib.sha256(blob).hexdigest(), len(blob))


@unittest.skipUnless(sys.platform == "darwin", "The updater is for macOS")
class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            cls.blob = package_macos.package(Path(directory)).read_bytes()

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / ".local/bin/patchdawn"
        self.target.parent.mkdir(parents=True)
        self.snapshot = self.home / "snapshot"
        for path in [self.target, self.snapshot]:
            path.write_bytes(b"old")
            path.chmod(0o755)
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.home),
                CONTINUUM_HOME=str(self.home / "data"),
                CONTINUUM_OFFLINE="",
                PATCHDAWN_NO_UPDATE="",
            )
        )
        self.enterContext(patch.object(sys, "argv", ["pd"]))
        for stream in (sys.stdin, sys.stdout):
            self.enterContext(patch.object(stream, "isatty", return_value=True))
        self.enterContext(patch.object(updates.network, "guard"))
        self.enterContext(patch.object(updates, "VERSION", "1.0.0"))
        self.release = release_for(self.blob)
        self.reply = {
            updates.API + "/releases/latest": json.dumps(
                metadata(self.release)
            ).encode(),
            updates.API: json.dumps(
                {"id": updates.REPO_ID, "full_name": updates.REPO}
            ).encode(),
            self.release.url: self.blob,
        }
        self.get = self.enterContext(
            patch.object(
                updates, "_get", side_effect=lambda url, *a, **k: self.reply[url]
            )
        )
        self.confirm = Mock(return_value=True)

    def run_update(self):
        return updates.startup(self.target, self.snapshot, self.confirm)

    def test_stable_numeric_newer_only(self):
        endpoint = updates.API + "/releases/latest"
        with patch.object(updates, "VERSION", "6.9.0"):
            for version in ["6.9.0", "6.8.9", "6.10.0", "6.10.0-beta", "6.10.0/../bad"]:
                self.reply[endpoint] = json.dumps(
                    metadata(release_for(b"zip", version))
                )
                self.assertEqual(bool(updates._latest()), version == "6.10.0")
        doc = metadata(self.release)
        for bad in [
            {"draft": True},
            {"prerelease": True},
            {"assets": doc["assets"] * 2},
        ]:
            self.reply[endpoint] = json.dumps(doc | bad)
            self.assertIsNone(updates._latest())
        for bad in [
            {"size": updates.LIMIT + 1},
            {"digest": "sha256:bad"},
            {"browser_download_url": "https://example.org/archive"},
        ]:
            self.reply[endpoint] = json.dumps(
                doc | {"assets": [doc["assets"][0] | bad]}
            )
            self.assertIsNone(updates._latest())

    def test_skip_offline_optout_noninteractive_and_stale_session(self):
        for key in ("CONTINUUM_OFFLINE", "PATCHDAWN_NO_UPDATE"):
            with patch.dict(os.environ, {key: "1"}):
                self.assertFalse(self.run_update())
        with patch.object(sys.stdin, "isatty", return_value=False):
            self.assertFalse(self.run_update())
        self.snapshot.write_bytes(b"older")
        self.assertFalse(self.run_update())
        self.get.assert_not_called()
        self.confirm.assert_not_called()

    def test_unavailable_and_timeout_continue(self):
        for failure in [TimeoutError(), ValueError("404")]:
            self.get.side_effect = failure
            self.assertFalse(self.run_update())
        done = threading.Event()
        self.get.side_effect = lambda *args: done.wait(2)
        try:
            self.assertIsNone(updates._probe(0.01))
        finally:
            done.set()
        self.confirm.assert_not_called()

    def test_decline_does_not_download(self):
        self.confirm.return_value = False
        self.assertFalse(self.run_update())
        self.confirm.assert_called_once()
        self.assertEqual(self.get.call_count, 1)
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_failed_download_and_wrong_repo_do_not_replace(self):
        for blob in [b"", self.blob[:-1] + bytes([self.blob[-1] ^ 1])]:
            self.reply[self.release.url] = blob
            self.assertFalse(self.run_update())
        self.reply[updates.API] = b'{"id":0}'
        self.get.reset_mock()
        self.assertFalse(self.run_update())
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(self.target.read_bytes(), b"old")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_no_unsafe_archive_paths(self):
        for name, mode in [
            ("../escape", stat.S_IFREG),
            ("install.py", stat.S_IFLNK),
            ("/absolute", stat.S_IFREG),
        ]:
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as z:
                entry = zipfile.ZipInfo(package_macos.NAME + "/" + name)
                entry.external_attr = (mode | 0o644) << 16
                z.writestr(entry, b"bad")
            blob = stream.getvalue()
            with self.assertRaises(ValueError):
                updates._unpack(blob, release_for(blob), self.home)

    def test_changed_target_and_rename_error(self):
        candidate = self.home / "new"
        candidate.write_bytes(b"new")
        with patch.object(updates, "_stage", return_value=(candidate, "")):
            with patch.object(os, "replace", side_effect=PermissionError):
                self.assertFalse(self.run_update())
                self.assertEqual(self.target.read_bytes(), b"old")
            self.confirm.side_effect = lambda _: self.target.write_bytes(
                b"other install"
            )
            self.assertFalse(self.run_update())
            self.assertEqual(self.target.read_bytes(), b"other install")

    def test_real_build_preserves_shortcuts_and_data(self):
        data = self.home / "data"
        data.mkdir(mode=0o700)
        marker = data / "conversations"
        marker.write_bytes(b"private")
        for name in ("pd", "continuum"):
            self.target.with_name(name).symlink_to("./patchdawn")
        self.assertTrue(self.run_update())
        install.check(self.target)
        for name in ("pd", "continuum"):
            self.assertTrue(self.target.with_name(name).samefile(self.target))
        self.assertEqual(marker.read_bytes(), b"private")

    def test_reject_untrusted_redirect_and_oversize(self):
        with (
            patch.object(updates, "_get", REAL_GET),
            patch.object(updates.http.client, "HTTPSConnection") as connect,
        ):
            response = (
                connect.return_value.getresponse.return_value.__enter__.return_value
            )
            response.status = 302
            response.getheader.return_value = "https://github.com.example.org/file"
            with self.assertRaises(ValueError):
                updates._get(self.release.url, 10, 2, asset=True)
            connect.assert_called_once()
            response.status = 200
            response.length = None
            response.read1.return_value = b"x" * 11
            with self.assertRaises(ValueError):
                updates._get(self.release.url, 10, 2, asset=True)

    def test_failed_build_keeps_launcher(self):
        with patch.object(updates.subprocess, "run", side_effect=OSError):
            self.assertFalse(self.run_update())
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_native_update(self):
        from continuum_code.execution.compiled_tests import executable

        compiler = executable("rust")
        if not compiler:
            self.skipTest("Rust unavailable")
        old = hashlib.sha256(b"previous helper").hexdigest()
        library = install.library(self.target, old)
        library.write_bytes(b"previous helper")
        with (
            patch.object(updates.native_index, "NATIVE_SHA256", old),
            patch.object(updates, "_compiler_dir", return_value=Path(compiler).parent),
        ):
            self.assertTrue(self.run_update())
        install.check(self.target)
        self.assertTrue(install._native(self.target))
        self.assertFalse(library.exists())
