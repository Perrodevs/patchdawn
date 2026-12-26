"""Build a deterministic, explicitly allowlisted source installer for macOS."""

import hashlib
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from continuum_code.terminal.terminal_ui import VERSION
from install import MODULES, RUST_SOURCE, SOURCE

NAME = f"PatchDawn-{VERSION}"
CONTENTS = (
    *(f"{item}.py" for item in MODULES),
    "install.py",
    RUST_SOURCE,
    "docs/index.html",
    "docs/site/content/advanced.js",
    "docs/site/content/asks.js",
    "docs/site/content/commands.js",
    "docs/site/content/fix.js",
    "docs/site/content/goals.js",
    "docs/site/content/missions.js",
    "docs/site/content/models.js",
    "docs/site/content/recordings.js",
    "docs/site/content/security.js",
    "docs/site/content/start.js",
    "docs/site/content/versions.js",
    "docs/site/css/base.css",
    "docs/site/css/pages.css",
    "docs/site/css/shell.css",
    "docs/site/fonts/OFL-AlbertSans.txt",
    "docs/site/fonts/OFL-JetBrainsMono.txt",
    "docs/site/fonts/albertsans.woff",
    "docs/site/fonts/jetbrainsmono.woff",
    "docs/site/fonts/patchdawn-blocks.ttf",
    "docs/site/js/academy.js",
    "docs/site/js/app.js",
    "docs/site/js/boot.js",
    "docs/site/js/cosmos.js",
    "docs/site/js/markup.js",
    "docs/site/js/pages.js",
    "docs/site/js/search.js",
    "docs/site/js/studio.js",
    "docs/site/js/terminal.js",
    "docs/site/worlds/alien-planet.js",
    "docs/site/worlds/ancient-ruins.js",
    "docs/site/worlds/binary-black-hole.js",
    "docs/site/worlds/cyberpunk-tokyo.js",
    "docs/site/worlds/eclipse.js",
    "docs/site/worlds/quantum-core.js",
    "docs/site/worlds/sakura.js",
    "docs/site/worlds/solar-storm.js",
    "docs/site/worlds/space-station.js",
    "docs/site/worlds/supernova.js",
    "docs/site/worlds/volcano.js",
    "docs/site/worlds/wormhole.js",
    "docs/site/worlds/aurora.js",
    "docs/site/worlds/code-rain.js",
    "docs/site/worlds/deep-ocean.js",
    "docs/site/worlds/firefly-forest.js",
    "docs/site/worlds/floating-islands.js",
    "docs/site/worlds/galaxy-collision.js",
    "docs/site/worlds/incursion.js",
    "docs/site/worlds/japanese-garden.js",
    "docs/site/worlds/living-network.js",
    "docs/site/worlds/milky-way.js",
    "docs/site/worlds/neon-city.js",
    "docs/site/worlds/night-train.js",
    "docs/site/worlds/pillars-of-creation.js",
    "docs/site/worlds/pixel-aquarium.js",
    "docs/site/worlds/pulsar.js",
    "docs/site/worlds/retro-sunset.js",
    "docs/site/worlds/saturn.js",
    "docs/site/worlds/ton-618.js",
    "docs/site/worlds/winter-wonderland.js",
    "docs/site/worlds/wr124-stellar-genesis.js",
    "docs/assets/patchdawn-cover.png",
    "docs/assets/patchdawn.svg",
    "docs/assets/worlds.png",
    "docs/reference.md",
    "docs/architecture.md",
    "docs/workspaces.md",
    "docs/nodes.md",
    "docs/fleet.md",
    "docs/node-agent.md",
    "docs/linux-node.md",
    "docs/compatibility.md",
    "docs/security-review.md",
    "README.md",
    "ROADMAP.md",
    "UPGRADING.md",
    "EVALUATION.md",
    "SINGULARITY.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "RELEASE_NOTES.md",
    "examples/plugins/notes.json",
    "examples/store/AGENTS.md",
    "examples/store/store.py",
    "examples/store/test_store.py",
)


def package(dest):
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / (NAME + "-macOS.zip")
    checksum = dest / "SHA256SUMS.txt"
    if path.is_symlink() or checksum.is_symlink():
        raise ValueError("Unsafe package destination.")
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        staged = Path(temp) / path.name
        _archive(staged)
        digest = hashlib.sha256(staged.read_bytes()).hexdigest()
        staged_sum = staged.with_name(checksum.name)
        staged_sum.write_text(f"{digest}  {path.name}\n")
        os.replace(staged, path)
        os.replace(staged_sum, checksum)
    return path


def _archive(path):
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(CONTENTS):
            source = SOURCE / name
            if source.is_symlink() or source.resolve() != source:
                raise ValueError("Package cannot contain links.")
            info = zipfile.ZipInfo(f"{NAME}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(
                info,
                source.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )


if __name__ == "__main__":
    print(package(SOURCE / "dist"))
