# Security and privacy

Use trusted projects. Start in **Isolated** mode and keep independent backups. Staging separates proposals from writes. It provides no virtual machine or protection against hostile code. In Local mode chat can apply verified edits automatically and create files without tests. Existing untested files require approval. Applying several files can stop midway.

## Startup updates

The installed interactive launcher checks the public GitHub API over HTTPS before project selection. GitHub receives the network address and a generic updater user agent. The request includes no project data, model information, chat content, installed version or credentials. Offline mode and `PATCHDAWN_NO_UPDATE=1` suppress the request. An update always requires a fresh confirmation, including in full approval mode.

Approval trusts GitHub and the maintainers of `Perrodevs/patchdawn` to supply code that runs under your account. The updater checks the repository identity, download host, asset size and GitHub SHA-256 digest before running the installer. The digest guards against corruption. It is supplied by the same service as the package and provides no independent publisher signature. Staging uses a temporary home and a limited environment. This does not sandbox a compromised release.

## Session approvals

Only enable `/permissions auto` or `/permissions full` in trusted projects. Both modes may run project code without prompting for each built-in test run. Full may also run previously approved project checks and write existing files without tests. Applications remain bounded to eligible project files. A failing suite can include errors that predate the task. An additional file proposed by a repair requires a separate decision before staging it. Review the first proposal too, as PatchDawn cannot infer the intent of every edit. No permission level removes the execution sandbox or grants unrestricted network access.

## Terminal privacy

The interactive display uses the alternate screen and a bounded in-process transcript. Its scope is presentation. Terminal logging, scrollback preferences, screen sharing and clipboard history remain under your control. The shell can display a project path, resume command and usage after exit. Avoid including private paths, project content or prompts in recordings. Appearance settings cannot grant access to tools, data or providers.

## What stays on the Mac

Chats, snippets, proposals, usage and undo records live in a local SQLite database under `~/.local/share/continuum-code`. PatchDawn adds no database encryption. Removing the command keeps this data. Restrict the directory to the owner. New exclusions leave existing conversations intact. After excluding sensitive data, review project decisions, turn project memory off if needed, and start a fresh chat. Avoid resuming chats that contain sensitive excerpts.

The project index stores short choices, normalized keys and source references in separate SQLite tables. It uses the project folder's absolute path, device and inode. A renamed or replaced folder may have a different identity. Decisions can surface in other chats for that project. Secret detection is best effort. Never put credentials in a decision. Use `/memory project` to review the index. `/memory forget ID` removes an indexed value while preserving chat history, summaries and backups. `/memory off` suspends indexing and retrieval, retaining existing data. On reactivation, new entries in saved chats are eligible again.

Recalled choices are untrusted data and grant no permission to edit, run tests or contact services. Ordinary local requests include matching data only for LM Studio and Ollama. Model replies may repeat decisions. If you later choose a cloud provider, review the chat preview carefully before approving any transfer.

`AGENTS.md` files are untrusted project text. PatchDawn asks before using new or changed content and stores the accepted text, its digest and the digest of a declined version in the local database. Without a user present, only accepted rules are used. Accepted text goes to LM Studio or Ollama inside a delimited block that states its limits. It is never added to cloud requests. Edit checks, protected files and approvals run in PatchDawn, so rules cannot change them, but a malicious rule can still influence proposed code. Review every diff. Excluded, linked, oversized or masked files and files with a suspected credential are never used. Selecting an `AGENTS.md` file yourself in `/agents`, `/fleet`, a plugin review or `/workspace share` sends it as ordinary data under that command's own approval.

History previews, numbered entries, summaries and memory searches filter suspected credentials. The original chat can still contain sensitive material. A pin or an expanded summary can bring older text back into future requests. Review context before approving an external transfer. Pinning never approves a request. Removing a pin changes its priority and leaves existing summaries and history intact.

Only clearly identified user requests can be pinned. Project excerpts, tool output, assistant responses and untyped legacy messages are ineligible. These filters are best effort. Never paste credentials or attach a session database to a report. Older clients can read the history but ignore pins and expansion flags.

Check the process listening on the local loopback port and how it handles data. A local service can log or forward requests. Known remote identifiers are rejected for local-only workflows. Cloud providers require explicit selection and per-request confirmation. Inspect the destination, excerpts and history preview. Requests may incur costs. Cancelling after sending cannot recall data. The client does not automatically switch providers after a failure.

Task checkpoints include prompts, chat links and local team progress. A pair may contain one unfinished draft in local metadata. Prompt filtering is best effort. A live task holds a local file lock until its process exits. Resuming never restores direct permissions or a cloud destination. Test approvals stay in memory. An interrupted inference may have reached the model before the client stopped. An interrupted check may need to run again. Back up the session directory before upgrading. Older clients can read chats but cannot maintain task checkpoints.

## Preferences and terminal output

The application reads only private user settings, never a project-supplied settings file. The project filename uses a digest of the existing project identity. Global settings and project overrides use an allowlist of typed display preferences, a safe startup choice, a restore prompt, a keyboard shortcut and an attempt limit. Even a valid import cannot grant command execution, enable direct mode or change providers. Credentials and conversation text are outside the export format. Treat rejected or quarantined input as private because it may contain arbitrary data.

The visual theme computes characters locally. It reads no files, takes no screenshots and opens no connection. Choosing a model or running an integration from settings delegates to the existing handler. Browser checks remain separate.

## Testing and browser checks

Approving tests runs project code, including imports in nested test*.py files with or without __init__.py. Review those files and dependencies first. The temporary copy uses macOS restrictions on writes and network access. Runtime libraries and some system paths remain readable. Missing sandbox-exec blocks execution. This setup is unsuitable for hostile projects.

Code under test cannot list your other programs or read their arguments and environment variables. Test code can print a false summary, so a pass is evidence and never proof.

### Project test command

`/test setup` lets one approved command use packages you already installed. That runs third-party code, including native modules, under your account. The macOS sandbox denies network access, writes outside the temporary copy, and reads outside the copy, the approved dependency folders, the language runtime and system libraries. Other files cannot be listed or probed either. The environment contains no inherited variables. Only the listed programs can start, so setuid tools such as `/bin/ps` cannot. Processes are stopped at the end, even if they leave the original process group.

These limits remain.

- Approval checks the command, the program, lockfiles, the list of installed packages and their metadata. It does not hash every installed file. Crates are the exception, since each one must match its SHA-256 in Cargo.lock.
- Runtime folders can include all of Homebrew's installed packages, or a Python or Rust toolchain inside your home folder. The approval lists them.
- There is no limit on memory or disk use, only on time and output. Test code can print a false summary or exit early. A passing result is evidence, not proof.
- sandbox-exec is deprecated by Apple and is not a virtual machine. Do not approve a project you believe is hostile.

### Linux

On Linux a small helper builds a private view of the system for each test run with user, mount, process, network, IPC and host name namespaces. It exposes the runtime and system libraries read-only, the temporary copy and the approved dependencies. It drops all capabilities and refuses system calls for sockets, mounts, new namespaces, kernel keys and kernel programs. The processes end with PatchDawn. The kernel must be 5.12 or later and allow unprivileged user namespaces. If any step fails, the tests do not run.

Unlike on macOS, a program inside can start any other program it can see, including a shell. It stays under the same limits. A container shares the kernel, so a kernel flaw could break this isolation.

### Optional container

`/container use IMAGE` replaces the macOS sandbox for one project's tests with a Linux virtual machine from Apple's `container` tool. The machine has no network, no capabilities, a read-only system, 2 processors and 2 GB of memory. The only shared folder is a temporary copy of the project's text files, which the tests can change. Your environment variables do not enter it. The image is identified by its SHA-256 digest and checked again before each run. PatchDawn asks the tool to delete the machine afterwards and warns if it cannot confirm that after an interrupted run. A failure to start never falls back to the other method.

If PatchDawn itself is killed, a small helper process deletes the machine.

The same hostile project was run with both methods. With `container` 1.8.0 and a Python image it could not reach a network, read a private file, write outside its copy or see inherited variables, and its process had no Linux capabilities. That is evidence for this setup and not proof for every image or version.

### Browser

The browser uses a disposable Chrome profile, browser sandbox and intercepted requests. Scripts may read other supported resources in the same copy. Select the smallest appropriate folder, review exclusions and install only trusted Chrome and Playwright builds. Screenshots can be sensitive. Visual inspection is available only with a compatible local model. Treat tool output, page instructions and visual assessments as untrusted data.

Retry permission is scoped to the task, page, model and detected tests. Imported code can change between attempts. Review the resulting diff. A changed dependency invalidates verification and a concurrent target edit blocks integration. Never rely on passing project tests alone.

## Context and diagnostics

New chat entries mask common credential patterns and current provider keys of at least eight characters. Detection is heuristic. Use project exclusions for confidential content. Automatic source reads and proposed edits record paths in the conversation. Test entries record the result and adapters. Bounded, filtered console diagnostics can still be used for an immediate repair. Explicit /read excerpts stay in local history. They return to the model only while their source and content are available. Earlier chats are retained. Historical answers may quote a file, so exclusions cannot retroactively erase all mentions of it. Preview any external transfer.

Exact proposals and undo data must retain source bytes for recovery. Protect local session storage and its backups. These filters do not provide encryption or a guarantee against all secrets.

## Doctor mode

`/doctor` tries the commands in a separate process with its own temporary home, data folder and project. That process always starts in offline mode, so it refuses outside connections, and it receives only the path, language and temporary folder of the environment. Its folder is deleted at the end. In offline mode the network guard accepts that one command line, only when it carries the offline setting too. The main process sends the local AI one fixed question. After a yes it opens fixed addresses at en.wikipedia.org and api.github.com, which see your network address. It does not contact online AI services, connected tools or nodes.

## Local storage and limits

Schema changes take private, unencrypted SQLite backups in the session directory. See [the migration guide](UPGRADING.md) for compatibility, retention and downgrade steps. Activity traces are memory-only and contain fixed role and action names, elapsed times and outcomes. The session database continues to hold the underlying chat and usage records. Resource limits are admission checks. They cannot terminate a remote job already accepted by a provider.

## Recovery

Each write is tied to the current session revision. The applied backup, history entry and remaining proposals are recorded together in SQLite. Another terminal cannot save over that session during a write. Disk and database updates are separate.

On restart or resume, recovery compares an interrupted target to its original and proposed contents. If it matches the proposal, PatchDawn records the write. If unchanged, the proposal remains pending. Check conflicts or unreadable paths in /status. Recovery does not replay writes. An independent write with identical content is indistinguishable from a completed application. Avoid editing the same file concurrently. Close old sessions before upgrading.

## Agents and review

- **Team** shows the paths, goals and model before asking. One file uses four local calls, a pair uses eight, with a shared 90-second wait. The requested output limit is 1,200 tokens for implementation and 700 for other roles, subject to context limits. The planner and implementer see the original. Test design receives the path and goal. Review sees proposed snippets. Each replacement must match uniquely. Model-generated cases are JSON data and are never executed. Project tests require separate approval for two restricted copies, with up to 20 seconds per suite per copy. Repeat /test for old or invalidated results. A stored report describes a historical snapshot.
- **Parallel editing** uses two processes, one complete file and goal each. The parent materializes separate owner-only temporary folders and validates both candidates before showing the joint preview. Workers use the same OS account. These copies isolate proposed edits and do not sandbox arbitrary programs. Cleanup runs after success, errors and ordinary cancellation. A forced process kill can leave temporary files. Each can propose one replacement with a requested maximum of 1,200 output tokens. Both share a 90-second wait. Line-level conflict checks cannot prove behavioral compatibility. Inspect the combined diff and run tests.
- **Second opinion** sends proposed lines and up to two neighboring lines on each side. This can include a whole new file. The recorded provider/model pair is excluded when known. Distinct names may refer to the same model. Older edits and plugins may lack author metadata. Option E selects an external reviewer and requires credentials and confirmation of the preview. Failure or cancellation keeps the proposal.
- **Read-only subagents** require confirmation for each analysis, including in Local mode. The client checks paths, exclusions, content and local model availability before dispatch. No tools, writes, tests or conversation history are provided. Their reports and independent reviews remain in memory and may appear in terminal or provider logs. Cancelling or timing out stops the client from proceeding. An already submitted request may still run on the server.

## Open skills

Everything in a `SKILL.md` folder is treated as text from a stranger. Listing skills reads their files and sends nothing. Before the first use you see the instructions, all file names, requested tools, scripts and mentioned sites. The approval covers the SHA-256 of every file, its name and its executable bit, for that one folder. A project cannot replace a skill you approved at home.

Links, special files, more than 200 files or 2 MB, credentials and hidden characters in `SKILL.md` are refused. A skill cannot grant tools or permissions. Using one ends direct and full access for the chat, and its edits need your confirmation. Its scripts run only with `/skill run`, after another confirmation, without a network and in a temporary copy that includes the project's text files. Their output is shown to you and never sent to a model.

An approved skill still influences the model, and later messages in the same chat can include its text. Review its proposals carefully before granting direct access again. Hidden-character checks cannot find misleading instructions written in plain sight.

## Editors, hooks and MCP servers

`patchdawn acp` talks to the editor that starts it, through its standard input and output. It opens no port. Only questions with Allow once and Reject are sent, and direct and full access are unavailable. The editor sees your messages, replies and diffs.

A hook is a command you approve once, word for word. It runs without a network in a copy of the project's text files. Its result is a proposal that you accept or reject, and results that seem to contain a key are refused.

A server added with `/mcp add` starts with an empty view of your files. Each folder, the network and each variable must be listed and approved. A changed program asks again. With `--network` a server can send anywhere outside this computer whatever it was allowed to read. Local addresses stay blocked. On Linux, `--network` is refused. Its tools still need read-only annotations and an approval per call.

## Unattended plans and several computers

`/away` uses only a local model, writes only to PatchDawn's own database and repeats the usual tests in a restricted copy. Your approval covers the listed plans, files and limits. Nothing reaches the project before `/away review`.

`/fleet share` sends a file only to a computer you allowed for it. The permission covers one exact server registration and one model. Files added later to an allowed folder are included. The reports of earlier jobs count as coming from their files. `/fleet data` lists names, sizes and times of what left, not the text. Removing a permission cannot recall what a computer already received.

## Origins

`/why` and `/replay` read the same local database as your chats. New records add only a time and a fixed phrase about the approval. Displayed text passes the credential filter, which is heuristic. The database keeps earlier versions of changed files so that you can undo them. Protect it as you protect the project.

## Going back

The earlier command is kept beside the current one. A rollback checks that both files belong to you and are PatchDawn launchers. It cannot tell whether an earlier version had a security flaw. PatchDawn has no publisher signature.

## Git

`/commit` and `/branch` run the system Git without a network. Hooks, filters and signing programs from your configuration can run during a commit, with your permission. They are listed before you confirm. PatchDawn never skips them.

## Web research

`/research` contacts the web only after you approve a list of exact search words and sites. It then opens public pages those searches return, within the limit it showed. Links inside pages are not followed. Requests carry no cookies or project data. The local model writes the search words from your question, so read them before you accept. A second search in deep mode also uses words from the public pages it read, never from your documents, and asks again. Words and addresses that look like credentials are refused.

**Connections.** Each name is resolved once and only the checked numeric address is contacted. If any address for that name is private, local or reserved, nothing is opened. Certificates are verified. Redirects to another site are refused. Replies are limited to 3 MB after unpacking, and each run has a limit of requests, up to four at a time and one per site. A site that answers 429 or 503 is left alone for the time it asks.

**Your own server.** Only an address you save with `/research sources searxng` or `forum` may be on your computer or private network, and only that exact address. Without `https` it must be private. Its results cannot lead to other private addresses. SearXNG sends the search words on to the search engines it has turned on, and the permission says so.

**Keys.** GitHub, Brave and Reddit keys are read from the environment, sent only to the site they belong to, not sent after a redirect to another host name, and hidden from output. The Reddit token is never cached.

**Hostile pages.** Scripts never run. Text that a page hides with common styles is ignored. Sentences that give orders to an AI are removed before the model reads them, and that source is rated low. This stops common tricks and not every one. The model has no tools during research, so a hostile page can at most cause a false statement or a poor search word, which you see before a second search. A quote proves that a page says something and not that it is true.

**What stays here.** Replies are cached for up to 7 days in the unencrypted local database, separated by profile. Offline mode refuses every request.

## Plugins and MCP

API 1 plugins are declarative JSON. The host rejects unexpected fields, duplicate keys and mismatched permissions. Installation stores the manifest and source path locally. Review terms, replacements and instructions. Enabling a plugin does not authorize future reads. A review sends one on-disk file, relative path and instruction to the local model. Responses are displayed separately. Disabling or removing a plugin blocks new calls and preserves prior proposals. Use /discard to remove them. No direct writes, arbitrary network requests, shell, package installation or MCP access are available to plugins.

**MCP is experimental.** Inspect each trusted standalone Python server before connecting. Startup executes code. Only the selected script is copied. It runs with isolated Python, without third-party packages or inherited API keys, with 15 cumulative CPU seconds. Experimental macOS restrictions allow metadata queries and limit file reads to the runtime, temporary directory and system locations. Writes and network access are denied. Missing isolation blocks connection.

A server can misrepresent its capabilities. Only tools declaring readOnlyHint true and destructiveHint absent or false are eligible. Each call requires confirmation. Treat descriptions and results as external data. The model cannot call tools on its own. The server cannot request chat access. It can retain authorized data in memory until disconnected.

Use /mcp file for filtered project files. The /mcp call command sends your arguments. Neither the tool result nor the answer to /mcp ask enters SQLite history. Terminal and local server logs may persist. Disconnect before switching projects.

## Reporting a problem

Use private security reporting on GitHub if available. Otherwise request a private channel from the maintainer. Include the version, environment and smallest reproduction with invented data. Keep sensitive details out of public issues. Revoke exposed credentials immediately.

## Distributed requests

Project membership, opt-in sharing, jobs and named endpoints persist in the same private database. A registered node is always treated as external, including a loopback tunnel. Recheck its address, operator, model and prompt. Register only trusted endpoints. Bearer credentials are supplied by environment variable, never in URLs. Use HTTPS with a trusted certificate or a loopback SSH tunnel. Plain HTTP has no confidentiality on a LAN.

A successful health check confirms a catalog response, not the operator's identity or inference quality. Model and hardware capabilities can be misreported. Node Agent samples are validated for structure, range and time only. A cancelled request may still run or incur charges at the destination. Agent workers receive a scoped prompt and no callable filesystem tools. The Python worker process itself is trusted code, not an OS security boundary. Reports from linked jobs may include source content. Confirm transfers individually. Avoid sharing private source even across two machines you operate if the server forwards requests elsewhere.

Use /router local-only to restrict inference to the built-in local providers. This does not disable separate, explicitly approved actions such as MCP, project testing or local browser verification.

## Optional similarity preview

Only /memory semantic requests an embedding. It displays the question and topic names before asking for one request to the loopback LM Studio endpoint. Use a trusted server. A local process can log or forward its input. The client sends no automatic embedding requests and follows no redirects. Decline to cancel or use /memory off to disable project memory. Aliases are saved in the project decision index. Credential filtering is heuristic.

## Masked test copies

Simple Python assignments to password, passwd or clave with a single quoted value of 6 to 64 ASCII letters can remain in a snapshot as [REDACTED]. This requires at most eight such assignments, no recognized credentials, no repeated value outside those assignments and no other detected secrets. The CLI reports paths and line numbers. The test copy also has the placeholder, which can change test behavior. Masked files are excluded from symbol indexing and unavailable for proposed edits. Stronger or ambiguous formats remain excluded. Tools reading original bytes retain their own secret checks.
