# PatchDawn 8.0.0 for macOS

## Review and save only what you want

- **Choose parts of a change.** `/pick` lets you keep, reject or comment on each part. Test the selection again before applying it. `/diff` shows which new Python lines no test reached.
- **Commit with permission.** `/commit` proposes files and a message, and you confirm. `/branch` creates branches or a separate working folder. Nothing is pushed or deleted.
- **Bring your skills.** `/skills` finds skills in the open `SKILL.md` format. You review each one before its first use and after any change. Their scripts never run without asking.
- **Make it comfortable.** `/settings Accessibility` has light colors, color-safe statuses, screen reader text, Vim keys and macOS alerts.
- **Use a container if you want one.** With Apple's `container` tool installed, `/container use IMAGE` runs tests in a small Linux machine without a network.

## Not yet confirmed

The container option was checked with Apple's `container` 1.8.0 and a Python image on one Apple silicon Mac. Node images and other versions were not tried. Screen reader text was checked in a terminal, but nobody has completed a full change with VoiceOver yet.

## Install or upgrade

Your chats and settings stay in place. If you change an Accessibility option, version 6.5.1 and earlier cannot read that settings file. See [upgrade and rollback instructions](UPGRADING.md) and [earlier changes](CHANGELOG.md).

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 through 3.15.

~~~sh
python3 -I install.py
python3 -I install.py --check
export PATH="$HOME/.local/bin:$PATH"
patchdawn
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
