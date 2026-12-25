"""Verify pinned GitHub downloads and offer interactive macOS upgrades."""

import fcntl
import hashlib
import http.client
import io
import json
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from continuum_code.core import previous
from continuum_code.security import network
from continuum_code.terminal.language import t
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace import native_index

REPO = "Perrodevs/patchdawn"
REPO_ID = 1509380759
API = f"https://api.github.com/repos/{REPO}"
LIMIT = 16 * 1024 * 1024
TAG = r"(?:0|[1-9][0-9]{0,5})"
SEMVER = re.compile(rf"{TAG}\.{TAG}\.{TAG}")


@dataclass(frozen=True)
class Release:
    version: str
    digest: str
    size: int

    @property
    def filename(self):
        return f"PatchDawn-{self.version}-macOS.zip"

    @property
    def url(self):
        return f"https://github.com/{REPO}/releases/download/v{self.version}/{self.filename}"


def _get(url, maximum, timeout, *, asset=False):
    """No proxy, credential lookup, cookies or redirects outside the release CDN."""
    deadline = time.monotonic() + timeout
    for hop in range(2):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in (
            ("release-assets.githubusercontent.com", "objects.githubusercontent.com")
            if hop
            else ("api.github.com", "github.com")
        ):
            raise ValueError("Untrusted download destination.")
        if network.active():
            raise network.OfflineError(network.OFF)
        conn = http.client.HTTPSConnection(parts.netloc, timeout=timeout)
        try:
            route = parts.path + ("?" + parts.query if parts.query else "")
            conn.request("GET", route, headers={"User-Agent": "PatchDawn-Updater"})
            with conn.getresponse() as reply:
                if asset and not hop and reply.status in (301, 302, 303, 307, 308):
                    url = reply.getheader("Location", "")
                    continue
                if reply.status != 200 or (reply.length or 0) > maximum:
                    raise ValueError("Release unavailable.")
                expected = reply.length
                data = bytearray()
                while len(data) <= maximum:
                    if network.active() or time.monotonic() > deadline:
                        raise TimeoutError
                    chunk = reply.read1(min(65536, maximum + 1 - len(data)))
                    if not chunk:
                        if expected is not None and len(data) != expected:
                            raise ValueError("Incomplete download.")
                        return bytes(data)
                    data.extend(chunk)
                raise ValueError("Oversized download.")
        finally:
            conn.close()
    raise ValueError("Unexpected redirect.")


def _latest():
    doc = json.loads(_get(API + "/releases/latest", 512_000, 2))
    return _release(doc)


def _release(doc, *, pinned=None):
    """An update must advance the version. A bootstrap must match it exactly."""
    tag = doc["tag_name"]
    if doc["draft"] is not False or doc["prerelease"] is not False:
        return None
    if not tag.startswith("v") or not SEMVER.fullmatch(tag[1:]):
        return None
    version = tag[1:]
    if pinned is not None:
        if pinned != version:
            return None
    elif tuple(map(int, version.split("."))) <= tuple(map(int, VERSION.split("."))):
        return None
    name = f"PatchDawn-{version}-macOS.zip"
    matches = [entry for entry in doc["assets"] if entry["name"] == name]
    if len(matches) != 1:
        return None
    item = matches[0]
    digest, size = item["digest"], item["size"]
    if (
        item["state"] != "uploaded"
        or not re.fullmatch("sha256:[a-f0-9]{64}", digest)
        or type(size) is not int
        or not 0 < size <= LIMIT
    ):
        return None
    release = Release(version, digest[7:], size)
    return release if item["browser_download_url"] == release.url else None


def _probe(seconds=2.0):
    # DNS can outlive socket timeouts. The worker cannot prompt, write or install.
    result = []

    def check():
        with suppress(
            OSError,
            http.client.HTTPException,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
        ):
            result.append(_latest())

    worker = threading.Thread(target=check, daemon=True)
    worker.start()
    worker.join(seconds)
    return result[0] if result else None


def _unpack(blob, release, folder):
    if len(blob) != release.size or hashlib.sha256(blob).hexdigest() != release.digest:
        raise ValueError("Release digest mismatch.")
    prefix = f"PatchDawn-{release.version}/"
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        files = archive.infolist()
        if len(files) > 1024 or sum(e.file_size for e in files) > 64 * 1024 * 1024:
            raise ValueError("Invalid archive size.")
        seen = set()
        for entry in files:
            name = entry.filename.removeprefix(prefix)
            if (
                not entry.filename.startswith(prefix)
                or entry.orig_filename != entry.filename
                or name.casefold() in seen
                or not stat.S_ISREG(entry.external_attr >> 16)
                or any(p in ("", ".", "..") for p in name.split("/"))
                or "\\" in name
            ):
                raise ValueError("Invalid release path.")
            seen.add(name.casefold())
            if name not in (
                "install.py",
                "continuum.py",
                "native/rust/native_index.rs",
            ) and not (name.startswith("continuum_code/") and name.endswith(".py")):
                continue
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(archive.read(entry))


def _repository():
    repo = json.loads(_get(API, 128_000, 5))
    if repo["id"] != REPO_ID or repo["full_name"] != REPO:
        raise ValueError("Unexpected repository.")


def download_version(version, folder):
    """Bootstrap only. Require the exact stable release and both checksum sources."""
    if not SEMVER.fullmatch(version):
        raise ValueError("Invalid release number.")
    _repository()
    doc = json.loads(_get(f"{API}/releases/tags/v{version}", 512_000, 10))
    release = _release(doc, pinned=version)
    if not release:
        raise ValueError("No matching stable release.")
    url = release.url.rsplit("/", 1)[0] + "/SHA256SUMS.txt"
    checksum = _get(url, 8192, 10, asset=True)
    expected = f"{release.digest}  {release.filename}".encode("ascii")
    if checksum.splitlines() != [expected]:
        raise ValueError("The release checksums disagree.")
    _unpack(_get(release.url, release.size, 30, asset=True), release, folder)
    version_line = f'VERSION = "{version}"'
    metadata = folder / "continuum_code/terminal/terminal_ui.py"
    if (
        not (folder / "install.py").is_file()
        or version_line not in metadata.read_text(encoding="utf-8").splitlines()
    ):
        raise ValueError("Release contents do not match the requested version.")


def _compiler_dir():
    # Never look for executables in the open project or its PATH.
    arch = {"arm64": "aarch64", "x86_64": "x86_64"}.get(platform.machine())
    stable = Path.home() / f".rustup/toolchains/stable-{arch}-apple-darwin/bin"
    for directory in (stable, Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
        rust = directory / "rustc"
        if rust.is_file() and os.access(rust, os.X_OK):
            return rust.resolve(strict=True).parent
    raise ValueError("Missing Rust compiler.")


def _stage(folder, release, native):
    """Use the usual installer, but give it an empty home on the target volume."""
    source = folder / "source"
    source.mkdir()
    _repository()
    _unpack(_get(release.url, release.size, 30, asset=True), release, source)
    home = folder / "home"
    home.mkdir()
    paths = ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    if native:
        paths.append(str(_compiler_dir()))
    env = {"HOME": str(home), "PATH": os.pathsep.join(paths), "LANG": "en_US.UTF-8"}

    def checked(*args):
        return subprocess.run(
            [sys.executable, "-I", "-B", *args],
            cwd=source,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=100,
            check=True,
        ).stdout

    checked("install.py", *(["--native"] if native else []))
    checked("install.py", "--check")
    binary = home / ".local/bin/patchdawn"
    _identity(binary)
    # Exercise the real shell launcher and snapshot in a disposable account.
    smoke = subprocess.run(
        [str(binary)],
        cwd=home,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=15,
        check=False,
    )
    if smoke.returncode != 2 or b"Interactive only" not in smoke.stderr:
        raise ValueError("Launcher failed its startup check.")
    probe = checked(
        "-c",
        "import sys; sys.path.insert(0,sys.argv[1]); "
        "from continuum_code.core.app import main; "
        "from continuum_code.terminal.terminal_ui import VERSION; "
        "from continuum_code.workspace.native_index import NATIVE_SHA256; "
        "print(VERSION, NATIVE_SHA256)",
        str(binary),
    )
    parts = probe.decode("ascii").split()
    if len(parts) != (2 if native else 1) or parts[0] != release.version:
        raise ValueError("Wrong release or missing native index.")
    digest = parts[1] if native else ""
    if native and not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid native index.")
    return binary, digest


def _identity(path):
    info = path.lstat()
    parent = path.parent.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or not stat.S_ISDIR(parent.st_mode)
        or info.st_nlink != 1
        or not os.access(path, os.X_OK)
        or info.st_uid != os.getuid()
        or parent.st_uid != os.getuid()
        or (info.st_mode | parent.st_mode) & 0o022
    ):
        raise ValueError("Unsafe launcher.")
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def _install(target, identity, release):
    old = native_index.NATIVE_SHA256
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        binary, digest = _stage(Path(tmp), release, bool(old))
        fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        created = None
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if _identity(target) != identity or network.active():
                raise ValueError("Installation changed or offline.")
            if digest:
                lib = target.with_name(f"continuum-index-{digest}.dylib")
                if not os.path.lexists(lib):
                    staged = binary.with_name(lib.name)
                    os.link(staged, lib)
                    created = staged.stat()
                    staged.unlink()
                if native_index._verified_bytes(lib, digest) is None:
                    raise ValueError("Unsafe native index.")
            previous.keep(target, binary)
            os.replace(binary, target)
        except BaseException:
            if created and binary.exists() and os.path.samestat(lib.lstat(), created):
                lib.unlink()
            raise
        finally:
            os.close(fd)
        if old and old != digest:
            unused = target.with_name(f"continuum-index-{old}.dylib")
            with suppress(OSError):
                if (
                    not previous.used(target, unused)
                    and native_index._verified_bytes(unused, old) is not None
                ):
                    unused.unlink()


def startup(target, snapshot, confirm):
    """Return true only when the caller should relaunch the updated command."""
    if (
        sys.platform != "darwin"
        or len(sys.argv) != 1
        or not sys.stdin.isatty()
        or not sys.stdout.isatty()
        or os.environ.get("PATCHDAWN_NO_UPDATE")
        or network.active()
        or target != Path.home().resolve() / ".local/bin/patchdawn"
    ):
        return False
    network.guard()
    try:
        identity = _identity(target)
        if target.read_bytes() != snapshot.read_bytes():
            return False
        release = _probe()
        if not release or network.active():
            return False
        print(
            t(
                "PatchDawn {version} → {version2} · GitHub · {repo}",
                version=VERSION,
                version2=release.version,
                repo=REPO,
            )
        )
        if not confirm(t("Download, verify and replace PatchDawn now?")):
            return False
        if network.active():
            return False
        print(t("Updating PatchDawn…"), flush=True)
        _install(target, identity, release)
    except KeyboardInterrupt:
        print(t("Update cancelled."))
        return False
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
        http.client.HTTPException,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
    ):
        print(t("Update unavailable or verification failed. Continuing this session."))
        return False
    print(
        t("Updated to PatchDawn {version}. Restarting…", version=release.version),
        flush=True,
    )
    return True
