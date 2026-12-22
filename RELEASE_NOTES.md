# Continuum Code 2.2.2 for macOS

## Singularity Update

Open a project and choose Isolated to see TON 618. The display uses live terminal characters and the active model. Use /settings or Ctrl+G to change appearance and performance. Try /theme Original for the infinity logo or /ambient off to hide the scene. /effects off keeps status text while turning off reactive lighting. /settings Advanced provides private import, export and reset. Existing access checks still apply.

The terminal reserves a compact activity area when space permits. Replies arrive as complete structured results. The renderer pauses while writing replies. For a still scene set CONTINUUM_REDUCE_MOTION=1. For plain text set NO_COLOR=1. The macOS package requires Python 3.12 or newer.

## Project memory from 2.2.1

Ordinary local chats now recall relevant decisions from earlier conversations in the same project. Use /memory project to inspect sources and /memory remember database = SQLite to save a choice directly. Short English and Spanish declarations are also recognized. When related choices disagree, use /memory conflicts and /memory resolve ID to select one. Continue a paused task with the command shown in the terminal.

Use /memory forget ID to remove one indexed value. Use /memory off to suspend indexing and recall. Re-enabling with /memory on includes chats written while paused. These controls preserve original conversations and their summaries. Matching is rule-based and can miss or misclassify statements. No automatic project lookup is sent to external providers. Model replies can repeat earlier choices.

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
