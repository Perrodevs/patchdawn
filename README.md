<p align="center">
  <img src="docs/assets/patchdawn-cover.png" width="1500" alt="PatchDawn — Local AI in your terminal. Ask for a change. You decide. An ASCII black hole glows beside the prompt.">
</p>

<p align="center">
  <strong><a href="https://github.com/Perrodevs/patchdawn/releases/tag/v10.0.0">Download 10.0.0</a></strong>　·　
  <a href="https://github.com/Perrodevs/patchdawn/blob/main/docs/guide.md#simulator">Offline simulator</a>　·　
  <a href="https://github.com/Perrodevs/patchdawn/blob/main/docs/guide.md">English guide</a>　·　
  <a href="https://github.com/Perrodevs/patchdawn/blob/main/docs/guia.md" lang="es">Guía en español</a>
</p>

**PatchDawn** lets you chat, study and write code with a model running on your computer. Start a conversation without opening a folder, or bring a project and test a proposed change in a copy before editing the original.

**New to Terminal?** Try the [first of 18 guided missions](https://github.com/Perrodevs/patchdawn/blob/main/docs/guide.md#try-the-first-mission). The simulator uses sample replies and leaves your files alone. [Download the project ZIP](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip), extract it and open **docs → index.html** in a browser. The 10.0.0 installer does not include the guide.

## Start a conversation

You need **macOS or [Linux](docs/reference.md#linux)**, **Python 3.12–3.15** and a chat model. Load one in [LM Studio](https://lmstudio.ai/) and start its local server, or use [Ollama](https://ollama.com/).

Download the [ZIP](https://github.com/Perrodevs/patchdawn/releases/download/v10.0.0/PatchDawn-10.0.0-macOS.zip) and [SHA256SUMS.txt](https://github.com/Perrodevs/patchdawn/releases/download/v10.0.0/SHA256SUMS.txt) into the same folder. Both platforms use the same archive. Run these commands in that folder to verify the download and install PatchDawn.

```sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-10.0.0-macOS.zip &&
cd PatchDawn-10.0.0 &&
python3 -I install.py &&
python3 -I install.py --check
```

Run `patchdawn` (or `pd`), press **C** and **Enter**, then type `/setup` to choose your model. Here’s a first question to try.

> Quiz me on the rings of Saturn. Ask one question at a time and give me a hint if I get stuck.

Next time, type **`/chats Saturn`** to find that conversation even if you never named it. Use the same profile and folder. `/history` shows messages in the current chat.

<details>
<summary>Command not found, upgrading or using Linux?</summary>

If your shell cannot find PatchDawn, run `export PATH="$HOME/.local/bin:$PATH"` and try again. Add that line once to your shell profile to keep it. On Linux, you can replace `shasum -a 256` with `sha256sum`.

See [troubleshooting](docs/reference.md#troubleshooting-and-maintenance) and [backup and rollback](UPGRADING.md). While the repository is private, sign in to GitHub to download updates manually.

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
| Find a command while you work | Type `/` or [browse the command reference](docs/reference.md#command-guide) |

## Pick a world

[![Six ASCII worlds — Winter Wonderland, Neon City, Saturn, Japanese Garden, TON 618 and Pillars of Creation](docs/assets/worlds.png)](docs/reference.md#personalize-the-terminal)

Try `/theme Saturn`, browse 21 worlds with `/theme`, or use `/settings` to pause motion, switch palettes or choose plain text.

<details>
<summary><strong>What stays on my computer?</strong></summary>

Local chat needs no PatchDawn account. Chats and settings live in `~/.local/share/continuum-code`, named after the original project. Choose **Companion** for conversation without file access. External model providers require explicit setup and approval.

On macOS the app checks GitHub for updates at startup. Run `PATCHDAWN_NO_UPDATE=1 patchdawn` to skip the check or use `/offline on` to keep offline mode on. Read the [security boundaries](SECURITY.md) and [internal review](docs/security-review.md) before granting access to a project.

</details>

<details>
<summary><strong>How often do local models get it right?</strong></summary>

On one Mac, across 30 coding tasks repeated three times, Qwen3.5 9B solved 83 of 90 attempts and Qwen2.5 Coder 7B solved 76. Both missed one task on every attempt. Read the [method and failures](EVALUATION.md), or run `/eval` with your model.

[Release notes](https://github.com/Perrodevs/patchdawn/releases/tag/v10.0.0) cover platform limits, unsigned downloads and features still awaiting real-world testing.

</details>

[Reference](docs/reference.md) · [Workspaces](docs/workspaces.md) · [Nodes](docs/nodes.md) · [Fleets](docs/fleet.md) · [Architecture](docs/architecture.md) · [Compatibility](docs/compatibility.md)

[Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
