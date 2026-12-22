# Continuum Code 2.2.0 for macOS

Use /memory to inspect summary sources and /memory omitted to see missing or partial entries. Search with /memory search followed by a phrase. Open an original with /history 7 and keep a request in chat with /memory pin 7. Use /memory pins to review saved priorities and /memory unpin 7 to remove one.

Use /compact undo to expand one summary without dropping later messages. An oversized conversation may need a fresh summary on the next request. Previous summaries have no source map. Pinned requests stay with their chat and never grant permissions. Independent agent calls use separate inputs.

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 or later.

~~~sh
python3 -I install.py
export PATH="$HOME/.local/bin:$PATH"
continuum
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
