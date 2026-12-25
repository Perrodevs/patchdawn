"""Local-only profile. Never inherit a developer's credentials, proxy or project."""

import json
import sys
from pathlib import Path

MODEL = "qwen/qwen3.5-9b"
WINDOW = 8192
ENDPOINT = "http://127.0.0.1:1234"
OC = Path.home() / ".opencode/bin/opencode"
SEATBELT = "/usr/bin/sandbox-exec"


def environment(folder):
    home = folder / "home"
    home.mkdir(mode=0o700, exist_ok=True)
    return dict(
        HOME=str(home),
        TMPDIR=str(home),
        CONTINUUM_HOME=str(home / "pd"),
        PATH="/usr/bin:/bin",
        NO_COLOR="1",
        LANG="en_US.UTF-8",
        NO_PROXY="*",
        **{
            f"XDG_{key}_HOME": str(home / key.lower())
            for key in ("CACHE", "STATE", "CONFIG", "DATA")
        },
    )


def confined(folder, online=True):
    """OpenCode may only launch itself, with access to this synthetic home/project."""
    if sys.platform != "darwin" or not OC.is_file():
        raise RuntimeError("Requires the audited macOS OpenCode executable")
    profile = f"""(version 1)
(deny default)
(allow process-exec (literal {json.dumps(str(OC.resolve()))}))
(allow sysctl-read mach-lookup process-info-pidinfo file-map-executable)
(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/System") (subpath "/usr/lib")
 (subpath "/usr/share") (subpath "/usr/bin") (subpath "/bin") (subpath "/dev/fd")
 (literal "/dev/zero") (literal "/dev/random") (literal "/dev/urandom")
 (subpath "/private/var/db/timezone") (subpath "/private/var/db/dyld")
 (subpath "/private/var/run/dyld") (subpath "/Library/Apple") (subpath "/private/etc/ssl")
 (literal "/private/etc/hosts") (literal "/private/etc/localtime")
 (literal {json.dumps(str(OC.resolve()))}))
(allow file-write* (subpath "/dev/fd") (literal "/dev/stdout") (literal "/dev/stderr"))
(allow file-read* file-write* (subpath {json.dumps(str(folder.resolve()))}) (literal "/dev/null"))
"""
    if online:
        profile += '(allow network-outbound (remote ip "localhost:1234"))'
    return [SEATBELT, "-p", profile, str(OC)]


def opencode_env(folder, deny=False):
    config = {
        "enabled_providers": ["local"],
        "share": "disabled",
        "autoupdate": False,
        "provider": {
            "local": {
                "name": "LM Studio",
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": ENDPOINT + "/v1"},
                "models": {
                    MODEL: {"name": MODEL, "limit": {"context": WINDOW, "output": 2048}}
                },
            }
        },
        "model": "local/" + MODEL,
        "permission": {
            "*": "deny",
            "read": "allow",
            "list": "allow",
            "glob": "allow",
            "grep": "allow",
            "edit": "deny" if deny else "allow",
        },
    }
    return dict(
        environment(folder),
        OPENCODE_CONFIG_CONTENT=json.dumps(config),
        OPENCODE_DISABLE_AUTOUPDATE="1",
        OPENCODE_DISABLE_MODELS_FETCH="1",
        OPENCODE_DISABLE_DEFAULT_PLUGINS="1",
        OPENCODE_DISABLE_PROJECT_CONFIG="1",
        OPENCODE_DISABLE_AUTO_INSTALL="1",
    )
