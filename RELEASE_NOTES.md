# PatchDawn 6.5.1 for macOS

## Find your way around

Open `pd`, press **C** and Enter to chat, or open a project. Run `/help` for a short introduction. To see all the commands for your profile, use `/help all`.

- **Find an old conversation.** Open `/chats` and type a few words you wrote. Accents are optional. Use the arrows and Enter to open it, Ctrl+U to clear the filter or Esc to go back. Each profile and project keeps separate chats.
- **Know where you are.** The footer shows the saved chat number and its title or a hint to use `/rename`. Type `/rename` and enter a name. Leave it blank to cancel.
- **Read messages.** Try `/history 1` or type `/history search` and answer the prompt. In a new chat, `/history` shows recent chats or how to get started.
- **Discover commands.** Type `/` to browse or try a keyword like `/tema` or `/modelo`. Enter fills a suggestion before running it. Review it and press Enter again. Exact names such as `/skill` and `/plugin` now select the correct command.
- **Explore offline.** Try `/help chats`, `/help theme` or `/help model`. These guides work without a model.

## Install or upgrade

This update keeps the existing data format. See [upgrade and rollback instructions](UPGRADING.md) and [earlier changes](CHANGELOG.md).

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 through 3.15.

~~~sh
python3 -I install.py
python3 -I install.py --check
export PATH="$HOME/.local/bin:$PATH"
patchdawn
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
