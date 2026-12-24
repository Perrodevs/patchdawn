# PatchDawn 10.1.0 for macOS and Linux

## Find a chat without remembering its name

Remember asking about Saturn? Type `/help find a chat about Saturn` or `/help buscar chat de Saturno`. In the full-screen menu, select the suggestion with the arrow keys. Press **Enter** once to fill in `/chats Saturn` or `/chats Saturno`. Review the words, then press **Enter** again to search.

- **Ask for an action in English or Spanish.** Try `/help change the background` or `/help cambiar el fondo`. PatchDawn suggests up to three commands, each with a description and an example. It works offline without calling a model. In line mode, type the suggested command yourself.
- **See where you’re searching.** `/chats` shows the active profile and, when applicable, the project. A search checks titles and your own messages. If nothing matches, clear the search or choose another profile to try the same words there. Each profile keeps its own conversations.
- **Keep track of unnamed chats.** After reopening one, use `/rename Saturn notes` to give it a title. Search now skips messages it can rule out early, preserving matches and their order.

## Install or upgrade

Back up your projects and session data, then close other PatchDawn sessions. On macOS, if the installed app offers this update, press **Y** to accept or **Enter** to defer. For a manual install on either platform, download `PatchDawn-10.1.0-macOS.zip` and `SHA256SUMS.txt` from this release into one folder. Both platforms use the same ZIP. With Python 3.12–3.15, run these commands from that folder.

~~~sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-10.1.0-macOS.zip &&
cd PatchDawn-10.1.0 &&
python3 -I install.py &&
python3 -I install.py --check
~~~

On Linux, use `sha256sum -c SHA256SUMS.txt` if `shasum` is unavailable. Open a new terminal and run `patchdawn --version`. Expect `PatchDawn 10.1.0`. If necessary, run `export PATH="$HOME/.local/bin:$PATH"` first.

Run `patchdawn` to start. Press **C** and **Enter** to chat without a project. Use `/setup` to connect a model. To return to a previous installation when one was saved, close PatchDawn and run `patchdawn rollback` in Terminal. See [upgrade and rollback](https://github.com/Perrodevs/patchdawn/blob/v10.1.0/UPGRADING.md) before returning to an older series.

## What still needs testing

- Phrase matching uses local rules. Unusual wording can miss the intended command. Try fewer words or `/help all`. Testing with first-time users and a complete VoiceOver workflow is still pending.
- Earlier Linux checks covered Debian 13 and Alpine 3.25 in ARM virtual machines. This release still needs Linux validation, including physical machines and x86-64.
- ACP still needs a real editor test. MCP remains experimental. Compatibility with third-party servers is unconfirmed.
- Fleet tests used multiple servers on one Mac. Separate computers and an overnight `/away` run remain untested.
- The download has no publisher signature. SHA-256 checks file integrity. An independent security review is still pending. Read the [security boundaries](https://github.com/Perrodevs/patchdawn/blob/v10.1.0/SECURITY.md) before connecting tools.
