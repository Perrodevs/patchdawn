# PatchDawn 12.1.1 for macOS and Linux

## Ask your documents, study and research with sources

This release brings together the work from 10.3 to 12.1.1.

- **Research with many sources.** `/research quick` or `deep` looks in documentation, papers, code, forums, Wikipedia and your library. `/research verify` checks a statement. What independent sources agree on is kept apart from single sources, opinions, hypotheses and disagreements. You approve the exact words and sites before every search.
- **Study your own documents.** `/study` makes cards and exams with real quotes and brings each card back when it is time. `/study research 1` makes cards from what a research could support.
- **Ask your files.** `/library` reads PDF, Word, slides, Markdown, text, saved web pages and transcripts on your computer. Statements without a real quote are left out.
- **Choose a model with data.** `/tune` shows measured speed and quality on your computer. `/eval case add` turns a proven fix into your own test.
- **See what the model reads.** `/remember` keeps a fact only when you type it, `/context` shows each part of the next message and `/map` draws the project.

## What you need

**Required.** macOS or Linux, Python 3.12–3.15, and [LM Studio](https://lmstudio.ai/) or [Ollama](https://ollama.com/) with a chat model downloaded. Windows is not supported.

**Optional.** Git, Node.js, Go, Rust, Chrome with Playwright, Apple's container tool, `poppler-utils` on Linux, a SearXNG server, or keys for Brave and Reddit. Each one is only for the feature that uses it. See [what each feature needs](https://perrodevs.github.io/patchdawn/#/en/start/needs).

## Install or upgrade

Back up your projects and session data, then close other PatchDawn sessions. On macOS, if the installed app offers this update, press **Y** to accept or **Enter** to defer. For a manual install on either platform, download `PatchDawn-12.1.1-macOS.zip` and `SHA256SUMS.txt` from this release into one folder. Both platforms use the same ZIP. Run these commands from that folder.

~~~sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-12.1.1-macOS.zip &&
cd PatchDawn-12.1.1 &&
python3 -I install.py &&
python3 -I install.py --check
~~~

On Linux, use `sha256sum -c SHA256SUMS.txt` if `shasum` is unavailable. Open a new terminal and run `patchdawn --version`. Expect `PatchDawn 12.1.1`. If necessary, run `export PATH="$HOME/.local/bin:$PATH"` first.

Run `patchdawn` to start. Press **C** and **Enter** to chat without a project. Use `/setup` to connect a model. To return to a previous installation when one was saved, close PatchDawn and run `patchdawn rollback` in Terminal. Version 10.2.0 opens the same chats and ignores the new documents, cards and research. See [upgrade and rollback](https://github.com/Perrodevs/patchdawn/blob/v12.1.1/UPGRADING.md).

## What still needs testing

- Checked means that sources agree, not that a statement is proven. Small models can misread a quote. In 29 short comparisons a 9B model was right in 23 and 25 over two runs, and a 7B model in 20. Read the [method](https://github.com/Perrodevs/patchdawn/blob/v12.1.1/EVALUATION.md).
- Without SearXNG or a Brave key there is little general web search. The free Marginalia service timed out in almost every trial. Brave and Reddit were tested only with invented replies. Papers are read as abstracts.
- Testing with first-time users and a complete VoiceOver workflow is still pending. This release was tested on Python 3.14 and 3.15, not on 3.12 or 3.13.
- Earlier Linux checks covered Debian 13 and Alpine 3.25 in ARM virtual machines. This release still needs Linux validation, including physical machines and x86-64.
- ACP still needs a real editor test. MCP remains experimental and its tests were not repeated for this release.
- Fleet tests used multiple servers on one Mac. Separate computers and an overnight `/away` run remain untested.
- The download has no publisher signature. SHA-256 checks file integrity. An independent security review is still pending. Read the [security boundaries](https://github.com/Perrodevs/patchdawn/blob/v12.1.1/SECURITY.md) before connecting tools.
