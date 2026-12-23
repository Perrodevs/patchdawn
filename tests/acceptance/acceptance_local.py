"""Local-only acceptance settings for disposable installations."""

import json
import os
from pathlib import Path

from continuum_code.models.providers import DEFAULT as QWEN
from continuum_code.models.providers import usable_model

OLLAMA = os.environ.get("CONTINUUM_TEST_OLLAMA")
DEFAULT = OLLAMA or QWEN
PROVIDER = "Ollama" if OLLAMA else "LM Studio"


def configure(env):
    if not usable_model(DEFAULT):
        raise ValueError("This check requires a local model.")
    state = Path(env["CONTINUUM_HOME"])
    state.mkdir(mode=0o700, exist_ok=True)
    if OLLAMA:
        (state / "model.json").write_text(
            json.dumps({"provider": PROVIDER, "name": DEFAULT})
        )
    print("Local test ·", PROVIDER, DEFAULT, flush=True)


def choose_edit_mode(child):
    """Use only with disposable projects, after matching the workspace prompt."""
    if os.environ.get("CONTINUUM_TEST_DIRECT") == "1":
        child.sendline("2")
        child.expect_exact("Allow direct file edits")
        child.expect_exact("[y/N] ")
        child.sendline("y")
    else:
        child.sendline("1")
