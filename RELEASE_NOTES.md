# PatchDawn 6.5.0 for macOS

## What is new

- Chat without opening a project with C, or choose Balanced, Developer, Companion and custom profiles with P or `/profile`. Each profile has separate chats, optional model selection and a preference you explicitly save.
- Preview and adjust the wordmark with `/settings Banner`. Project and mode menus redraw during window changes.
- Use Ctrl+J, @file mentions, `/btw` and `/copy`. Check model destinations with `/privacy` and compare evaluation scores by task category.
- Local models recover from cut replies, failed edits and repeated mistakes instead of ending the task.
- Measure how consistent a model is with `/eval run --repeat 3`.

- On launch, accept a stable GitHub update with Y or press Enter to keep your current installation. Version 6.4.0 is the first one that can update itself. Earlier versions need one manual install.

- Choose 16 new worlds with `/theme`, from two colliding Earths to a pixel aquarium.

- Keep animated backgrounds responsive through palette changes, tool runs and approvals in large terminals.

- Choose a chat approval mode with `/permissions`. Review any additional repair paths before they enter the proposal.

- Use `/check setup` to review and approve installed diagnostics, then inspect findings with `/check`.
- Use `/offline on` to restrict model requests to local endpoints. Check the current process with `/doctor`.
- Run `/test setup` again for projects that use `node_modules/.tmp`.

- Preview a saved turn with `/rewind`, choose chat, files or both and reverse the last rewind with `/rewind undo`. Original chats and project decisions remain available.

- Open PatchDawn with `pd` when the shortcut is available, or use `patchdawn`.
- Reuse plans with `/goal template` and adjust a draft with `/goal edit ID`.
- Run the remaining steps in memory with `/goal auto ID MINUTES`, then review one combined diff.
- Recover a plan with `/goal retry ID STEP` or a higher `/goal budget ID CALLS`.
- Save a private review file with `/export goal ID` or `/export diff`.
- Find a model for this Mac with `/fit` and compare local models with `/eval run`.
- Get more edits right with small local models. Clear slips are repaired and the rest are explained to the model.
- Write rules per folder in `AGENTS.md` and review them with `/rules`.
- Run your project's own tests with its installed packages through `/test setup`, offline and in a copy.
- Read offline guides with `/help topics`.

An independent Mac, a physical Linux node, PS4 Slim, connections between machines and third-party MCP servers remain unverified.

Use `/workspace check ID` to inspect project permissions, dependencies, test results and recovery progress. Use `/workspace apply-verified ID` after reviewing the diff to require passing checks on each proposed snapshot. Approvals are per folder. Existing plans without dependency snapshots need to be recreated for this command. The ordinary apply flow is still available. Independent project tests cannot establish compatibility across projects.

Since 3.13.3, installed sessions also survive temporary directory cleanup. Use `/goal draft` with a local model and `/goal next ID` for one approved step at a time. Review `/memory history` before resolving changes to project decisions. See [upgrade notes](UPGRADING.md) before reverting to an older client.

The 3.13.3 development build groups the runtime in `continuum_code/`, keeps the offline installer and moves tests and benchmarks out of the application directory. The command, data location, theme identifiers and settings format are unchanged. Run developer checks from the repository root using the updated module paths in CONTRIBUTING.md.

## Project memory

Try /memory recall, /memory aliases and /memory semantic. The optional embedding preview runs only with approval. Automatic decisions and conflicts use complete topic matches. Existing chat entries stay unchanged.

## Distributed Intelligence since 3.6.0

- Connect projects in /workspace, with separate access, sharing and rollback. Optional Rust tokenization speeds up cold indexing for eligible files.
- Use /nodes and /router for explicitly selected inference servers and project routing policies. A Linux setup guide is included in docs/linux-node.md.
- Assign bounded, file-scoped roles with /fleet and review staged edits before applying them.
- Inspect measured latency and throughput in /monitor and /benchmark. The hardware protocol is optional.
- Keep backups before upgrading. The Linux console target and an independent Mac still require validation.


## Changes since 3.0.0

- Explore the current project and staged edits with /index, /refs and /deps. Python uses syntax analysis. JavaScript, TypeScript, Go and Rust use approximate matches.
- Check /languages before /test. The new adapters cover native TypeScript in Node, standalone Rust files and offline Go packages. They never install toolchains or dependencies.
- Check plugin API and permissions with /plugin check. Inspect negotiated MCP versions with /mcp list. Only supported read-only tools with validated arguments and explicit approval can run.
- New conversation records retain less source and diagnostic text. Sensitive content filters remain best effort. Prior chats, project decisions and exact rollback data are preserved.
- Inspect local CPU, RAM, request latency and system GPU readings with /resources. Choose Auto or Single under Agent concurrency in /settings Agent. Single processes the two isolated assignments in sequence.
- Rebuild and verify the launcher using python3 -I install.py --check. Keep a backup and use the same Python interpreter. An independent Mac validation is still pending.

The TON 618 design and interactive terminal input are unchanged.

## Coordination and recovery

Review [the upgrade guide](UPGRADING.md) first. Opening an existing store creates a private database backup before migration. The offline downgrade utility keeps newer conversations when switching back to 2.2.3.

- Stage two edits in distinct temporary folders with /parallel. Preview their integration and authorize it explicitly.
- Choose local role models with /route and set inference budgets in /settings Agent. /resources reports the last window and CLI memory.
- Check role progress and approvals with /activity. /status lists available recovery actions.
- See EVALUATION.md for live local results, deterministic controls and the limits of the comparison.

## Persistent Universe and terminal isolation

Choose a project and a mode before entering the animated sky. On the first message, TON 618 moves into the conversation at 70% scale and the 30% intensity preset. The editor, code, review text and approval prompts take priority. The disk glows gold during inference and can show blue jets during a tool call.

Use Page Up, Page Down, Ctrl+Home, Ctrl+End or a supported wheel to review the current viewport. Use /history for saved entries. The previous shell screen returns on exit. Terminal preferences can still affect wheel handling, retained output and window margins.

Open /settings Appearance to adjust the sky and transition. Focus Mode gives chat the full text area. Low power caps the scene at six updates per second. Set CONTINUUM_REDUCE_MOTION=1 for still art or CONTINUUM_SIMPLE=1 for line input. Use /theme Original for the infinity logo. Providers continue to return structured replies. This update preserves existing chat data, provider choices and permission checks.

## Project memory from 2.2.1

Ordinary local chats now recall relevant decisions from earlier conversations in the same project. Use /memory project to inspect sources and /memory remember database = SQLite to save a choice directly. Short English and Spanish declarations are also recognized. When related choices disagree, use /memory conflicts and /memory resolve ID to select one. Continue a paused task with the command shown in the terminal.

Use /memory forget ID to remove one indexed value. Use /memory off to suspend indexing and recall. Re-enabling with /memory on includes chats written while paused. These controls preserve original conversations and their summaries. Matching is rule-based and can miss or misclassify statements. No automatic project lookup is sent to external providers. Model replies can repeat earlier choices.

Use /memory to inspect summary sources and /memory omitted to see missing or partial entries. Search with /memory search followed by a phrase. Open an original with /history 7 and keep a request in chat with /memory pin 7. Use /memory pins to review saved priorities and /memory unpin 7 to remove one.

Use /compact undo to expand one summary without dropping later messages. An oversized conversation may need a fresh summary on the next request. Previous summaries have no source map. Pinned requests stay with their chat and never grant permissions. Independent agent calls use separate inputs.

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 through 3.15.

~~~sh
python3 -I install.py
python3 -I install.py --check
export PATH="$HOME/.local/bin:$PATH"
patchdawn
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
