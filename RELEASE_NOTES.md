# PatchDawn 12.5.1 for macOS and Linux

## Results you can trust

This release brings together 12.5.0, which was not published on its own, and its fixes for Python 3.12 and Intel programs on a Mac.

- **See what really happened.** After each request PatchDawn says what is on disk. If the AI says that it made, changed, tested or restored something and it did not, PatchDawn tells you. `/proof` keeps a receipt of what changed, what was tested, what you allowed and what is left to check.
- **Go back in time.** `/timeline` shows how your files were at each moment. `/restore` returns everything, one file or some parts. A return is all or nothing, and it asks before replacing what you changed yourself. “Undo that” and `/redo` work without the AI.
- **In Spanish.** Menus, messages, errors and saved reasons speak Spanish. Choose it with `/language`. Technical names and the instructions for the model stay in English.
- **Safer programs and files.** PatchDawn stops a program only with proof that the run started it. A file that you save while PatchDawn changes it is kept.
- **Choose a model with facts.** `/router auto` uses what each model really did on your computer and says why.

## Before you upgrade

If you share jobs between computers, their old permissions expire once. Type `/fleet allow` to see them all and renew them with one answer. A computer registered with plain `http://` on your network no longer receives jobs, because they send your files unencrypted. Use its HTTPS address or [an SSH tunnel](https://github.com/Perrodevs/patchdawn/blob/v12.5.1/docs/linux-node.md). Your chats, settings and saved computers stay.

## What you need

**Required.** macOS or Linux, Python 3.12–3.15, and [LM Studio](https://lmstudio.ai/) or [Ollama](https://ollama.com/) with a chat model downloaded. Windows is not supported.

**Optional.** Git, Node.js, Go, Rust, Chrome with Playwright, Apple's container tool, `poppler-utils` on Linux, a SearXNG server, or keys for Brave and Reddit. Each one is only for the feature that uses it. See [what each feature needs](https://perrodevs.github.io/patchdawn/#/en/start/needs).

## Install or upgrade

Back up your projects and session data, then close other PatchDawn sessions. On macOS, if the installed app offers this update, press **Y** to accept or **Enter** to defer. For a manual install on either platform, download `PatchDawn-12.5.1-macOS.zip` and `SHA256SUMS.txt` from this release into one folder. Both platforms use the same ZIP. Run these commands from that folder.

~~~sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-12.5.1-macOS.zip &&
cd PatchDawn-12.5.1 &&
python3 -I install.py &&
python3 -I install.py --check
~~~

On Linux, use `sha256sum -c SHA256SUMS.txt` if `shasum` is unavailable. Open a new terminal and run `patchdawn --version`. Expect `PatchDawn 12.5.1`. If necessary, run `export PATH="$HOME/.local/bin:$PATH"` first.

Run `patchdawn` to start. Press **C** and **Enter** to chat without a project. Use `/setup` to connect a model. To return to a previous installation when one was saved, close PatchDawn and run `patchdawn rollback` in Terminal. Version 12.4.0 opens the same chats, documents, cards and research. See [upgrade and rollback](https://github.com/Perrodevs/patchdawn/blob/v12.5.1/UPGRADING.md).

## What still needs testing

- PatchDawn can prove that a file changed or that a test ran. It cannot prove that a change is what you wanted.
- Checked means that sources agree, not that a statement is proven. Small models can misread a quote. Read the [method](https://github.com/Perrodevs/patchdawn/blob/v12.5.1/EVALUATION.md).
- This release was tested on Python 3.12, 3.13, 3.14 and 3.15 on a Mac with Apple silicon, and with an Intel Python 3.13 through Rosetta. A real Intel Mac is pending.
- Linux was tested on Debian 13 and Alpine in ARM virtual machines, with real MCP servers in isolation. Physical machines and x86-64 are pending.
- Ollama was tested with one small model, SmolLM2 135M. It connected and answered. It is too small to write code reliably.
- MCP remains experimental. ACP still needs a real editor test.
- Fleet tests used several servers on one Mac. Separate computers and an overnight `/away` run remain untested.
- Testing with first-time users and a complete VoiceOver workflow is still pending.
- The download has no publisher signature. SHA-256 checks file integrity. An independent security review is still pending. Read the [security boundaries](https://github.com/Perrodevs/patchdawn/blob/v12.5.1/SECURITY.md) before connecting tools.
