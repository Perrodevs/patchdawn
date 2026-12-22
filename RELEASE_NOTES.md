# Continuum Code 2.1.0 for macOS

Type /tasks to find interrupted work in this project. Use /continue with a task number to resume from a saved checkpoint. While a working prompt shows task controls, type /pause or /cancel and press Enter. Use /rollback to inspect a task’s active writes before reversing them. Saved chat sessions are still available through /chats.

Recovery starts with a local model and isolated or read-only permissions. An unfinished model call may need to run again. Check the diff and test status after any interruption. Rollback checks each file and can stop on conflicts. The new task list covers work saved by this version.

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 or later.

~~~sh
python3 -I install.py
export PATH="$HOME/.local/bin:$PATH"
continuum
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
