# Continuum Code 2.0.1 for macOS

The terminal interface, installer, command help, permissions and default model instructions are now in English. The CONTINUUM banner is back. A dotted lavender infinity turns once when the chat opens and clears when you start typing. Set CONTINUUM_REDUCE_MOTION=1 to keep it still.

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 or later.

~~~sh
python3 -I install.py
export PATH="$HOME/.local/bin:$PATH"
continuum
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
