<p align="center"><img src="docs/assets/patchdawn-cover.png" width="1500" alt="PatchDawn. Local AI in your terminal. Ask for a change, you decide. A black hole drawn with characters fills the background."></p>

**10.0.0 · macOS and Linux · Python 3.12–3.15 · no packages to install · [MIT](LICENSE)**

PatchDawn is a terminal assistant for conversation and code. It works with a model that runs on your own computer through LM Studio or Ollama. You describe a change, read the exact lines it proposes, test them in a copy and choose whether they reach your files.

## One change, start to finish

This is real output from the [practice project](examples/store), shortened. A total should multiply and it adds.

```text
› Fix total in store.py. It must multiply price by quantity and keep the checks for negative numbers.
  Local read · store.py, test_store.py
  ◇ Querying qwen/qwen3.5-9b …
  Proposal · store.py · /diff

› /diff
-    return price + quantity
+    return price * quantity
  Not tested yet · /test runs this exact proposal

› /test
  Ran 3 tests in 0.000s
  ✓ Tests passed

› /apply
Apply to original? [y/N] y
  ✓ Applied store.py
```

Changed your mind? `/undo store.py` puts the line back. Weeks later, `/why store.py` shows what you asked, which model wrote it and whether it was tested.

## Quick start

1. Download the ZIP and `SHA256SUMS.txt` from [Releases](https://github.com/Perrodevs/patchdawn/releases) and keep them together. In that folder, check the download.

   ```sh
   shasum -a 256 -c SHA256SUMS.txt
   ```

2. Extract the ZIP, open its folder in Terminal and install.

   ```sh
   python3 -I install.py
   ```

   If it says that `~/.local/bin` is not in your PATH, add it once.

   ```sh
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
   source ~/.zshrc
   ```

3. Load a chat model in [LM Studio](https://lmstudio.ai) and start its local server, or use [Ollama](https://ollama.com). Then open PatchDawn.

   ```sh
   pd
   ```

4. Press **C** to chat without a project. Run `/setup` to choose the model, then ask something.

On Linux the steps are the same. Read the [platform notes](docs/reference.md#linux) first. Upgrading? See [backup and rollback](UPGRADING.md). Checking web pages with `/web` is optional and needs [Chrome and Playwright](docs/reference.md#optional-browser-verification).

## Learn it from zero

The repository includes an interactive guide in English and Spanish. It works offline, sends nothing and needs no server.

```sh
open docs/index.html
```

- **Academy.** 18 short missions in a simulated terminal, from “what is a terminal” to plans, custom profiles and partial changes.
- **Command explorer.** All 84 commands with syntax, real output and common errors. Search by intent, such as “recover a conversation”.
- **Troubleshooting.** Paste the message you see and get the way out.
- **Studio.** Preview the worlds, design the banner, build a profile and check which models fit your memory.

## What do you want to do?

| Goal | Type |
|---|---|
| Find an old chat by a word you wrote | `/chats volcano` |
| Ask how a project works, without edits | `/plan`, then your question |
| Keep only part of a proposed change | `/pick` |
| Go back to before a request | `/rewind` |
| Get guidance and write the code yourself | `/hints on` |
| Split a large job into tested steps | `/goal new Add discounts` |
| Save a decision for future chats | `/memory remember currency = cents` |
| Refuse every outside connection | `/offline on` |
| Change the background | `/theme` |

Type `/` for the menu, `/help` for first steps or `/help all` for everything.

## You stay in control

- **Your files wait for you.** In Isolated mode every change is a proposal until you confirm `/apply`.
- **Tests run in a restricted copy.** They have no network and cannot write to your project.
- **The verdict belongs to the exact change.** Edit or drop a part and PatchDawn asks you to test again. It also marks new lines that no test ran.
- **Writes can be undone.** `/undo` stops if you edited the file afterwards, so it never overwrites your work.
- **It stays local by default.** No account, telemetry or PatchDawn servers. External providers need a key, your choice and a confirmation. At startup it asks GitHub for a newer release. `/offline on` or `PATCHDAWN_NO_UPDATE=1` turns that off.

Read [Security](SECURITY.md) for the boundaries and [what has not been verified](#where-it-stands).

## Honest numbers

Local models make mistakes. PatchDawn checks each edit against your file, sends clear errors back to the model and stops after your attempt limit. On 24 December 2026, 30 coding tasks ran three times per model on one Mac.

| Model | Solved |
|---|---:|
| qwen/qwen3.5-9b | 83 of 90 |
| qwen2.5-coder-7b-instruct | 76 of 90 |

One task failed every time with both. [Evaluation](EVALUATION.md) lists each task, the method and the failures. Measure your own model with `/eval`.

## Make it yours

<p align="center"><img src="docs/assets/worlds.png" width="1500" alt="Six animated backgrounds drawn with characters. Winter Wonderland, Neon City, Saturn, Japanese Garden, TON 618 and Pillars of Creation."></p>

Choose from 21 animated worlds, all drawn with characters by the program. Change the banner, colors and motion in `/settings`. There is a light interface, a color-safe palette, plain text for screen readers and Vim keys.

AI Profiles set how it talks and what it can reach. **Companion** only chats and cannot open files. **Developer** focuses on code. **Balanced** does both. Create your own with `/profile new`.

## Documentation

| Read | For |
|---|---|
| [Interactive guide](docs/index.html) | Learning, in your browser |
| [Reference](docs/reference.md) | Every feature in detail |
| [Security](SECURITY.md) and [internal audit](docs/security-review.md) | Boundaries, permissions and data |
| [Upgrading](UPGRADING.md) | Updates, rollback and older versions |
| [Compatibility](docs/compatibility.md) | What stays stable in series 10 |
| [Workspaces](docs/workspaces.md) | Several projects at once |
| [Nodes](docs/nodes.md), [Linux nodes](docs/linux-node.md) and [fleets](docs/fleet.md) | Models on other computers |
| [Architecture](docs/architecture.md) | How the code is organized |
| [Changelog](CHANGELOG.md) and [roadmap](ROADMAP.md) | What changed and what is next |

## Where it stands

The latest release is [10.0.0](https://github.com/Perrodevs/patchdawn/releases/tag/v10.0.0), described here. While the repository is private, sign in with an authorized account to download it and update with `install.py`. The startup check cannot see private releases.

Windows is not supported. Still unverified: an outside security review, `patchdawn acp` inside a real editor, a full unattended night with `/away`, `/fleet share` across separate computers and Linux on x86-64. Releases carry a checksum but no publisher signature.

PatchDawn was called Continuum Code. Its data stays in `~/.local/share/continuum-code` and the old command keeps working after an upgrade.

## Contributing

Run the full local check before proposing a change.

```sh
python3 -B verify.py
```

[Contributing](CONTRIBUTING.md) explains the setup and conventions.
