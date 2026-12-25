# PatchDawn 12.4.0 for macOS and Linux

## Doctor mode and plain words

This release brings together the work from 12.2 to 12.4.

- **Doctor mode.** Open `/settings` and choose **Doctor mode**, or type `/doctor`. It checks the program, your chats, your AI and the connections, and tries the commands in a separate offline copy with invented data. Nothing of yours changes. If something fails, it says what to do. `/doctor auto on` makes a short check each time you open PatchDawn.
- **Say what you want.** Write “change the theme” or “quiero estudiar mis apuntes”. PatchDawn offers the function and asks before opening it. A no sends your message to the AI.
- **Commands ask.** A command without its word asks for it, and lists end with numbered next steps. The start menu says what each choice is for.
- **Fewer technical terms.** Settings, command descriptions and `/status` use everyday words. `/doctor details` keeps the technical report.
- **Easier research.** `/research` answers basic questions, with the answer first and a short note on how far to trust it.

## What you need

**Required.** macOS or Linux, Python 3.12–3.15, and [LM Studio](https://lmstudio.ai/) or [Ollama](https://ollama.com/) with a chat model downloaded. Windows is not supported.

**Optional.** Git, Node.js, Go, Rust, Chrome with Playwright, Apple's container tool, `poppler-utils` on Linux, a SearXNG server, or keys for Brave and Reddit. Each one is only for the feature that uses it. See [what each feature needs](https://perrodevs.github.io/patchdawn/#/en/start/needs).

## Install or upgrade

Back up your projects and session data, then close other PatchDawn sessions. On macOS, if the installed app offers this update, press **Y** to accept or **Enter** to defer. For a manual install on either platform, download `PatchDawn-12.4.0-macOS.zip` and `SHA256SUMS.txt` from this release into one folder. Both platforms use the same ZIP. Run these commands from that folder.

~~~sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-12.4.0-macOS.zip &&
cd PatchDawn-12.4.0 &&
python3 -I install.py &&
python3 -I install.py --check
~~~

On Linux, use `sha256sum -c SHA256SUMS.txt` if `shasum` is unavailable. Open a new terminal and run `patchdawn --version`. Expect `PatchDawn 12.4.0`. If necessary, run `export PATH="$HOME/.local/bin:$PATH"` first.

Run `patchdawn` to start. Press **C** and **Enter** to chat without a project. Use `/setup` to connect a model. To return to a previous installation when one was saved, close PatchDawn and run `patchdawn rollback` in Terminal. Version 12.1.1 opens the same chats, documents, cards and research. See [upgrade and rollback](https://github.com/Perrodevs/patchdawn/blob/v12.4.0/UPGRADING.md).

## What still needs testing

- Doctor mode tells you that its checks passed. It does not measure how good the answers of your AI are, and some commands are only opened during the trial. Connected tools, other computers and online AI services are listed and not contacted.
- Plain requests were measured with one local model, Qwen3.5 9B. In a project 102 of 120 reached the right function, and 3 of 229 ordinary messages got an unneeded question. Most of those phrases were also used to adjust it. With an online AI only very clear phrases are recognized.
- Checked means that sources agree, not that a statement is proven. Small models can misread a quote. In 29 short comparisons a 9B model was right in 23 and 25 over two runs, and a 7B model in 20. Read the [method](https://github.com/Perrodevs/patchdawn/blob/v12.4.0/EVALUATION.md).
- Without SearXNG or a Brave key there is little general web search. The free Marginalia service timed out in almost every trial. Brave and Reddit were tested only with invented replies. Papers are read as abstracts.
- Testing with first-time users and a complete VoiceOver workflow is still pending. This release was tested on Python 3.14 and 3.15, not on 3.12 or 3.13.
- Earlier Linux checks covered Debian 13 and Alpine 3.25 in ARM virtual machines. This release still needs Linux validation, including physical machines and x86-64.
- ACP still needs a real editor test. MCP remains experimental and its tests were not repeated for this release.
- Fleet tests used multiple servers on one Mac. Separate computers and an overnight `/away` run remain untested.
- The download has no publisher signature. SHA-256 checks file integrity. An independent security review is still pending. Read the [security boundaries](https://github.com/Perrodevs/patchdawn/blob/v12.4.0/SECURITY.md) before connecting tools.
