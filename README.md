<p align="center">
  <img src="docs/assets/patchdawn-cover.png" width="1500" alt="PatchDawn — Local AI in your terminal. Ask for a change. You decide. An ASCII black hole glows beside the prompt.">
</p>

<p align="center">
  <strong><a href="https://github.com/Perrodevs/patchdawn/releases/tag/v12.5.1">Download 12.5.1</a></strong>　·　
  <a href="https://perrodevs.github.io/patchdawn/#/en/terminal">Try the simulator</a>　·　
  <a href="https://perrodevs.github.io/patchdawn/#/en">English guide</a>　·　
  <a href="https://perrodevs.github.io/patchdawn/#/es" lang="es">Guía en español</a>
</p>

**PatchDawn** lets you chat, study and write code with a model running on your computer. Start a conversation without opening a folder, or bring a project and test a proposed change in a copy before editing the original.

**New to Terminal?** Try the [first of 18 guided missions](https://perrodevs.github.io/patchdawn/#/en/academy/open). The simulator uses sample replies and leaves your files alone.

**Offline guide.** [Download the project ZIP](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip), extract it and open **docs → index.html** in a browser. You can also read the quick start on GitHub in [English](https://github.com/Perrodevs/patchdawn/blob/main/docs/guide.md) or [Spanish](https://github.com/Perrodevs/patchdawn/blob/main/docs/guia.md).

## Start a conversation

### What you need

You need **macOS or [Linux](docs/reference.md#linux)** and two things. Windows is not supported.

| Required | Why |
| --- | --- |
| [**Python 3.12–3.15**](https://www.python.org/downloads/) | It runs PatchDawn. There are no Python packages to install. |
| [**LM Studio**](https://lmstudio.ai/) with its local server on, or [**Ollama**](https://ollama.com/) | It runs the chat model you download, usually several GB. PatchDawn does not include one. See [which model fits](https://perrodevs.github.io/patchdawn/#/en/models/choose). |

<details>
<summary><strong>Optional programs, only for some features</strong></summary>

| If you want to | You need |
| --- | --- |
| Use `/git`, `/commit` and `/branch` | Git |
| Test JavaScript or TypeScript | Node.js |
| Test Go | Go |
| Test Rust | Rust and, on a Mac, Apple’s Command Line Tools |
| Use pytest, Jest or another test runner | That program, installed in your project |
| Check pages with `/web` | A Mac with Google Chrome and [Playwright](docs/reference.md#optional-browser-verification) |
| Test in a small Linux machine with `/container` | A Mac with Apple’s [container](https://github.com/apple/container) tool and an image |
| Read PDF files with `/library` on Linux | The `poppler-utils` package. A Mac needs nothing |
| Search memories by meaning with `/memory semantic` | The `text-embedding-nomic-embed-text-v1.5` model in LM Studio |
| Search the whole web with `/research` | Your own [SearXNG](https://docs.searxng.org/) server or a Brave Search key |
| Read Reddit with `/research` | An app approved by Reddit |
| Use the native token counter | Rust, and `--native` when you install |

Without these, `/research` still reads Wikipedia, documentation, papers, Stack Overflow, GitHub and forums. See [how to set up its sources](docs/reference.md#research).

</details>

### Install

Close PatchDawn first. Paste this line to install or replace the app with **12.5.1** using curl. It checks the official ZIP before opening it. Keep a backup and avoid downgrading.

Cierra PatchDawn y guarda una copia de seguridad. Esta línea instala o reemplaza la aplicación con **12.5.1** usando curl. Comprueba el ZIP oficial antes de abrirlo. Evita volver a una versión anterior.

```sh
( set -e; p=; for i in python3.15 python3.14 python3.13 python3.12 python3; do if "$i" -I -B -c 'import sys;sys.exit(not (3,12)<=sys.version_info<(3,16))' 2>/dev/null; then p=$(command -v "$i"); break; fi; done; case "$p" in /*) ;; *) echo "Install Python 3.12–3.15 first / Instala primero Python 3.12–3.15 (python.org). Nothing installed / Nada instalado."; exit 1;; esac; d=$(mktemp -d /tmp/patchdawn.XXXXXXXX); trap 'rm -rf "$d"' EXIT; cd "$d"; curl -q -fsSL --proto '=https' --max-time 120 --max-filesize 33554432 -o pd.zip https://github.com/Perrodevs/patchdawn/releases/download/v12.5.1/PatchDawn-12.5.1-macOS.zip || { echo "Download failed / Comprueba tu conexión"; exit 1; }; "$p" -I -B -c 'import hashlib,sys;sys.exit(0 if hashlib.sha256(open("pd.zip","rb").read()).hexdigest()=="0605b4ecc44777e81fb861c507e8624b88b22b571d72f465ee0d789d52cf6248" else "SHA-256 mismatch / Descarga dañada")'; "$p" -I -B -m zipfile -e pd.zip .; cd PatchDawn-12.5.1; "$p" -I -B install.py; "$p" -I -B install.py --check )
```

#### Manual installation

Download the [ZIP](https://github.com/Perrodevs/patchdawn/releases/download/v12.5.1/PatchDawn-12.5.1-macOS.zip) and [SHA256SUMS.txt](https://github.com/Perrodevs/patchdawn/releases/download/v12.5.1/SHA256SUMS.txt) into the same folder. Both platforms use the same archive. Run these commands in that folder to verify the download and install PatchDawn.

```sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-12.5.1-macOS.zip &&
cd PatchDawn-12.5.1 &&
python3 -I install.py &&
python3 -I install.py --check
```

Run `patchdawn` (or `pd`), press **C** and **Enter**, then type `/setup` to choose your model. Here’s a first question to try.

> Quiz me on the rings of Saturn. Ask one question at a time and give me a hint if I get stuck.

**You do not need the commands.** Write “change the theme” or “I want to study my notes” and PatchDawn offers to open it. It always asks first.

**Changed your mind?** Type `/timeline` to see your files at each moment and `/restore` to go back. `/proof` shows what changed and what was tested. Write `/language` to use PatchDawn in Spanish.

**Something fails?** Open `/settings` and choose **Doctor mode**. It checks everything and tells you what to do.

**Forgot a command?** Type `/help find a chat about Saturn`. In the full-screen menu, press **Enter** to fill in `/chats Saturn` and **Enter** again to search. This works offline in English and Spanish, even if you never named the chat.

Check the profile and project above the results. If the search comes up empty, clear the filter or choose another profile to try the same words there. Use `/history` to read the chat you open.

Keep a chat at hand with `/favorite`, hide one without deleting it with `/archive`, or try another idea in a copy with `/fork`.

<details>
<summary>Command not found, upgrading or using Linux?</summary>

If your shell cannot find PatchDawn, run `export PATH="$HOME/.local/bin:$PATH"` and try again. Add that line once to your shell profile to keep it. On Linux, you can replace `shasum -a 256` with `sha256sum`.

See [troubleshooting](https://perrodevs.github.io/patchdawn/#/en/start/install) and [backup and rollback](UPGRADING.md).

</details>

## Catch a bug before it reaches your files

The [practice store](examples/store) adds the price and quantity. Three items at 10 each come to **13** instead of **30**. Open that folder in **Isolated** mode and ask PatchDawn to fix the total while keeping the negative price and quantity checks. Type `/diff` to see the proposal.

```diff
-    return price + quantity
+    return price * quantity
```

Run **`/test`** to check all three tests in a temporary copy. Ask **`/explain`** about the change, then use **`/apply`** and confirm if you want to keep it. Later, **`/why store.py`** shows the request, model and test history behind the edit.

| What you want to do | Try this |
| --- | --- |
| Write the fix yourself with a little help | `/hints on` |
| Keep just part of a proposal | `/pick` |
| Undo the last change to a file | `/undo store.py` |
| Create a tutor with its own instructions | `/profile new` |
| Ask your own documents, with quotes | `/library add` |
| Make study cards and exams | `/study new` |
| Research and compare sources | `/research deep Is coffee healthy?` |
| Find a command while you work | Type `/` or [browse the command reference](https://perrodevs.github.io/patchdawn/#/en/commands) |

[Development guide · Guía de desarrollo](docs/reference.md#named-agents-routines-and-skills--agentes-rutinas-y-habilidades) · Agents, skills, routines and local tours / Agentes, habilidades, rutinas y recorridos locales.

## Pick a world

[![Six ASCII worlds — Winter Wonderland, Neon City, Saturn, Japanese Garden, TON 618 and Pillars of Creation](docs/assets/worlds.png)](https://perrodevs.github.io/patchdawn/#/en/customize/worlds)

Try `/theme Saturn` or browse 33 backgrounds with `/theme`. Set a background for a single folder with `/theme project Sakura`. In `/settings Appearance`, set World rotation, Weather or a custom RGB color with Color strength. Low power disables scene changes and caps playback at six frames per second.

### Horizons branch preview

- The experimental desktop client supports English and Spanish. Launch `python3 continuum.py --desktop /path/to/project` with Python 3.12+ and Tk installed. Choose Ollama or LM Studio, refresh the local model list and review **Changes** before confirming **Apply**. Use the terminal for test execution and agent teams.
- After a long chat, try `/memory recover Galatea` to preview matches in omitted requests. Keep a critical requirement visible with `/memory pin 7`, where 7 is its history number. [How recovery works](docs/reference.md#chat-recovery).
- Use `python3 -I install.py --native` with Rust for faster particles, lighting and geometry in the twelve new worlds. The standard Python installation remains supported. Terminals that report focus changes pause the background when you switch away.

<details>
<summary><strong>What stays on my computer?</strong></summary>

Local chat needs no PatchDawn account. Chats and settings live in `~/.local/share/continuum-code`, named after the original project. Choose **Companion** for conversation without file access. External model providers require explicit setup and approval.

On macOS the app checks GitHub for updates at startup. Run `PATCHDAWN_NO_UPDATE=1 patchdawn` to skip the check or use `/offline on` to keep offline mode on. Read the [security boundaries](SECURITY.md) and [internal review](docs/security-review.md) before granting access to a project.

</details>

<details>
<summary><strong>How often do local models get it right?</strong></summary>

On one Mac, across 30 coding tasks repeated three times, Qwen3.5 9B solved 83 of 90 attempts and Qwen2.5 Coder 7B solved 76. Both missed one task on every attempt. Read the [method and failures](EVALUATION.md), or run `/eval` with your model.

[Release notes](https://github.com/Perrodevs/patchdawn/releases/tag/v12.5.1) cover platform limits, unsigned downloads and features still awaiting real-world testing.

</details>

[Reference](docs/reference.md) · [Workspaces](docs/workspaces.md) · [Nodes](docs/nodes.md) · [Fleets](docs/fleet.md) · [Architecture](docs/architecture.md) · [Compatibility](docs/compatibility.md)

[Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
