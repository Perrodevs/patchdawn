# Upgrading PatchDawn

## Decision history from 3.15.0

Retired and superseded values live in separate local tables. Existing chat JSON and current decision IDs stay intact. Older versions can read current choices but lack history management. Keep memory off until returning to the new version if you want to skip statements made while paused. Re-enabling it in an older version can index those statements. If an older client forgets a choice and creates another under the same topic before upgrade, an earlier trail may remain. Inspect `/memory history` after switching versions. Confirmation order for previously unindexed chats follows scan order.

## Compatibility

The target is an interactive macOS terminal with Python 3.12–3.15. The local checks use Apple Silicon. They cover a fresh home, a disposable workspace, a real PTY and the bundled MCP demo. They do not establish compatibility with a second Mac, Intel, Windows, Linux, every terminal emulator or third-party MCP servers. Chrome and Playwright are optional. See README.md for setup, reduced motion and plain input.

## Switching from Continuum Code

A clean install creates `~/.local/bin/patchdawn` and adds `pd` as a shortcut if the destination is free and no executable named `pd` is on the installer’s PATH. On the first upgrade from a recognized Continuum Code zipapp, the installer creates that command and replaces the old launcher with a relative link to it. An unrelated program named `continuum` is left alone. To keep the optional Rust index, use `python3 -I install.py --native`. Run `python3 -I install.py --check` to verify the new command.

No database move is needed. Keep `~/.local/share/continuum-code`, `CONTINUUM_HOME`, the other `CONTINUUM_*` variables and your project exclusions in place. Both `.continuumignore` and `.agentignore` still work. The source package stays `continuum_code` for import compatibility.

To revert to a pre-rename build, close all sessions and run the PatchDawn installer with `--remove` before reinstalling the previous package. This removes the installer shortcuts along with the launcher. Review the database downgrade instructions below before starting older versions.

## Before updating

Close all open PatchDawn sessions. Keep an independent copy of your project, previous executable and private data directory. The default directory is `~/.local/share/continuum-code`. If you use `CONTINUUM_HOME`, keep that setting consistent. The directory must be private to its owner. Allow space for a database copy. Run `python3 -I install.py` from the extracted, verified package. Installing replaces the launcher and leaves session storage alone.

Run `python3 -I install.py --check` with the same package and interpreter to compare the installed launcher byte for byte without executing it. A different interpreter path or compression runtime can produce different bytes. Reinstall after moving Python. The installer validates each module before replacing a known launcher. A failed build keeps the previous launcher in place. To remove only the command run `python3 -I install.py --remove`. To revert the program, reinstall your verified previous package.

## Updates with open terminals

Before the first upgrade to a launcher with session snapshots, close all older PatchDawn sessions. The new installer refuses to replace or remove a legacy launcher when the selected data directory has a busy schema lock. It cannot see clients using other data directories or screens that have not opened the store yet.

Each new session runs from a private temporary copy of the installed program and its verified optional Rust helper. Replacing the launcher changes the next launch. Running sessions keep their own code until exit. This does not isolate the shared database. Close all clients for schema changes or downgrades. Normal shutdown removes the temporary copy. From 3.13.4 snapshots live in `~/Library/Application Support/Continuum Code/Runtime` with private permissions. Closing a terminal releases its snapshot. After a forced kill, the next launch reclaims abandoned copies while respecting live session locks. Older builds may leave a private `continuum-run-*` folder in /tmp.

When reverting to 3.13.2 with Rust, its installer may leave the newer digest-named helper beside the command. It is not loaded by the older build.

## Changes since 3.0

Versions 3.1 through 3.6 keep SQLite schema 3. Settings with a saved worker policy use format 4. Earlier clients preserve unknown versions but cannot apply those preferences. Keep your earlier settings backup if you plan to downgrade. Restoring a launcher or settings file does not revert any project edits.

## Platform checks

Before distribution repeat the clean install, startup, upgrade, denied operation, interruption, recovery and uninstall tests on an independent Mac. A temporary home on one Mac only tests account isolation. Record the model, OS, Python and terminal versions and any missing tools.

Linux needs a supported replacement for the macOS sandbox, Finder and hardware diagnostics. Windows also needs alternatives to POSIX terminals, process signaling, advisory locks and descriptor-relative file operations. Both ports require their own packaging and isolation tests. Neither platform has a supported installer.

## On first use

Opening a project uses the shared session database. The first transition from schema 1 or 2 takes a consistent backup in the same private directory under `sessions-v1-*.sqlite3` or `sessions-v2-*.sqlite3`. The migration checks database integrity, creates and verifies a private SQLite snapshot, then updates the schema in one write transaction. The session that performed the upgrade shows the backup name in `/status`. Backups contain private history in clear text. They stay local until you remove them.

The upgrade preserves chat numbers, revisions, original messages, decisions, task records and undo data. Schema 1 first gains the revision and changes fields used in 2.x. Schema 3 adds indexes for token totals, chat changes and task state. It does not rewrite chat JSON. A new empty store needs no backup. Failure rolls back the schema transaction. Preserve the data directory and check free space, ownership and other running instances before retrying. Never replace the live database with an older snapshot while a session is open.

## Switch back to 2.2.3

1. Close all clients, including older ones. From the 3.6.0 package run `python3 -I session_schema.py` in an interactive terminal. The corresponding path in the 3.13.3 package is `python3 -I continuum_code/memory/session_schema.py`. Verify the private directory it shows.
2. Enter `DOWNGRADE` to proceed. Any other response cancels. The tool requires exclusive access relative to 3.x clients, saves a fresh schema 3 snapshot and removes the three new indexes. It keeps messages written after the upgrade.
3. After the tool confirms schema 2, reinstall your trusted 2.2.3 executable. Use `/chats` in the original project. Opening that store in 3.6.0 again repeats the backed-up upgrade.

The tool targets schema 2. Going all the way back to a schema 1 client requires the independent pre-upgrade copy and does not include subsequent work. Settings remain separate from SQLite. Files with budget options but without the worker policy use settings format 3. Version 2.2.3 preserves those files but cannot apply them. Files without the new options still use format 2. Neither operation restores project files. Use `/backups`, `/undo` or `/rollback` for project changes.

## Distributed Intelligence

The 3.7–3.12 series adds separate tables to schema 3 as features are used. Preserve the complete private data folder and the previous launcher before upgrading. Older clients ignore these tables. Finish or cancel running work before switching versions. Uninstalling the launcher does not remove job history or revoke endpoint credentials.

The optional native install also places a digest-named library beside the launcher. Keep the matching pair when backing up. Reinstalling the Python-only package removes the managed active library. A missing or untrusted helper falls back to Python. Use `python3 -I install.py --check` and then `/doctor` to check the selected installation.
