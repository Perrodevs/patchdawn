# PatchDawn 10.2.0 for macOS and Linux

## Keep the chats you need and prove your fixes

- **Keep a chat at hand.** `/favorite` marks the open chat and `/archive` hides it without deleting it. Repeat either command to undo. Inside `/chats`, use **Ctrl+F** and **Ctrl+A**, and press **Tab** to move between lists. Pending changes always appear in their own list.
- **Try another idea in a copy.** `/fork` copies the conversation and continues there. `/fork 4` keeps messages 1 to 4 and the reply that follows. The original chat and your project files stay the same.
- **Find a chat by date, model or project.** Press **Ctrl+T** or **Ctrl+L** inside `/chats`, or type `/sessions week`, `/sessions model qwen` or `/sessions projects`. The model is saved with new messages from this version on, so older chats do not have it.
- **See whether a test demonstrates the fix.** With your permission, `/test` runs the original and the proposal in separate restricted copies and names a test that failed before and passed after. It works with Python `unittest` only. If the tests already passed, it says so.
- **Follow each retry.** `/eval show` tells a wrong result from an edit that could not be applied.

## Install or upgrade

Back up your projects and session data, then close other PatchDawn sessions. On macOS, if the installed app offers this update, press **Y** to accept or **Enter** to defer. For a manual install on either platform, download `PatchDawn-10.2.0-macOS.zip` and `SHA256SUMS.txt` from this release into one folder. Both platforms use the same ZIP. With Python 3.12–3.15, run these commands from that folder.

~~~sh
shasum -a 256 -c SHA256SUMS.txt &&
unzip PatchDawn-10.2.0-macOS.zip &&
cd PatchDawn-10.2.0 &&
python3 -I install.py &&
python3 -I install.py --check
~~~

On Linux, use `sha256sum -c SHA256SUMS.txt` if `shasum` is unavailable. Open a new terminal and run `patchdawn --version`. Expect `PatchDawn 10.2.0`. If necessary, run `export PATH="$HOME/.local/bin:$PATH"` first.

Run `patchdawn` to start. Press **C** and **Enter** to chat without a project. Use `/setup` to connect a model. To return to a previous installation when one was saved, close PatchDawn and run `patchdawn rollback` in Terminal. See [upgrade and rollback](https://github.com/Perrodevs/patchdawn/blob/v10.2.0/UPGRADING.md) before returning to an older series. Version 10.1.0 opens the same chats but ignores favorites and shows archived chats in the list.

## What still needs testing

- The before and after comparison covers only the tests that ran. A flaky test, or project code that alters its own test output, can mislead it.
- Local models get new retry guidance. In one small comparison a 9B model went from 2 to 3 solved tasks of 6 and a 7B model stayed at 0. This does not show a general improvement. Read the [method](https://github.com/Perrodevs/patchdawn/blob/v10.2.0/EVALUATION.md).
- Testing with first-time users and a complete VoiceOver workflow is still pending. This release was tested on Python 3.14 and 3.15, not on 3.12 or 3.13.
- Earlier Linux checks covered Debian 13 and Alpine 3.25 in ARM virtual machines. This release still needs Linux validation, including physical machines and x86-64.
- ACP still needs a real editor test. MCP remains experimental. Compatibility with third-party servers is unconfirmed.
- Fleet tests used multiple servers on one Mac. Separate computers and an overnight `/away` run remain untested.
- The download has no publisher signature. SHA-256 checks file integrity. An independent security review is still pending. Read the [security boundaries](https://github.com/Perrodevs/patchdawn/blob/v10.2.0/SECURITY.md) before connecting tools.
