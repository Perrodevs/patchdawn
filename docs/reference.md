# Reference

Every feature of PatchDawn in detail. New here? Start with the [README](../README.md) or read the guide in [English](https://github.com/Perrodevs/patchdawn/blob/main/docs/guide.md) or [Spanish](https://github.com/Perrodevs/patchdawn/blob/main/docs/guia.md). To use the simulator, open `docs/index.html` from an extracted copy of the repository.

**12.6.0 · macOS and Linux · Python 3.12–3.15 · [MIT](../LICENSE)**

PatchDawn is a terminal assistant for everyday conversations and coding. Choose a project, describe a change, inspect the proposed diff and run tests in a temporary copy. Start with a local model in LM Studio or Ollama. External providers are optional.

Upgrading an existing installation? Read [backup and rollback](../UPGRADING.md) before opening a project. Version 3 adds reversible session indexes and keeps the Persistent Universe interface.

## Install and start

Run `patchdawn` or use **`pd`** for short. The installer skips the shortcut if the name is taken. If you have a shell alias or function named `pd`, use `patchdawn`.

Each launch shows a short letter with [release highlights](../CHANGELOG.md) above the project choices. It uses the installed version, works offline and needs no extra keypress. Short windows show a compact summary when space permits.

PatchDawn was previously called Continuum Code. Upgrading a recognized `continuum` installation keeps that command as a shortcut. All names use the same chats, project memories, settings and backups. Keep your existing data directory and `CONTINUUM_*` variables.

Check the SHA-256 digest of the downloaded ZIP against the supplied checksum. Extract the archive, open its folder in Terminal and run the following commands.

~~~sh
python3 --version
python3 -I install.py
export PATH="$HOME/.local/bin:$PATH"
patchdawn
~~~

On startup the installed command checks GitHub for a newer stable release. Press **Y** to download, verify, replace and restart. **Enter** or **N** continues with the current version. Use `PATCHDAWN_NO_UPDATE=1 pd` to skip the check or `/offline on` for persistent offline mode. See [updates and release requirements](../UPGRADING.md#startup-updates).

The installer uses the selected Python interpreter and works offline. To make the command available in future zsh windows, add the export line once to your `~/.zshrc`. If you replace Python or remove its environment, reinstall with the new interpreter.

1. Press **C** and Enter to chat without a project, or **P** to pick an AI profile. Press **F** to choose a project in Finder. **2** opens the current folder when eligible. **Enter** opens your last project or the picker.
2. In a project, press **Enter** for Isolated mode. TON 618 appears after setup. The first message moves the disk to the right and dims it behind the conversation. Select `/theme WR 124` for a star inside a living nebula, `/theme Milky Way` for a drifting star field, `/theme Winter Wonderland` for a snowy valley that follows the time of day, or `/theme Original` for the lavender infinity. Run `/theme` to browse all 33 worlds. Set `CONTINUUM_REDUCE_MOTION=1` for still art, `CONTINUUM_SIMPLE=1` for the line interface or `NO_COLOR=1` for plain text.
3. Start LM Studio at `127.0.0.1:1234` with a JSON-capable chat model such as `qwen/qwen3.5-9b`, or Ollama at `127.0.0.1:11434`. Run `/setup` to remember a local server and model, then check `/status`. `/doctor` checks that everything works. You can explore commands and run the example tests without a model.
4. Type `/` and use the arrows to browse. **Enter** runs your selection from the unfiltered list or an exact command. For partial names, keywords and typos, **Enter** fills in the suggestion first. Review it, add arguments if needed, then press **Enter** to run. **Tab** fills without running, **Esc** closes the menu and **Ctrl+U** clears back to the start. During inference Esc interrupts the request. A draft typed while waiting stays in the composer until you send it.

Use **Page Up / Page Down** or the wheel to review recent output. **Ctrl+Home / Ctrl+End** jump to the oldest visible record or the latest output when the terminal forwards these keys. On Mac keyboards, Fn+Up and Fn+Down may send page keys. Use `/history` to see messages in the open chat. Try `/history 1` for its first message or `/history search pizza` to find a word. The shell returns on exit. Emulator scrollback and outer window padding depend on your terminal.

## Find a command

You do not need to know the commands. Send a message such as “change the theme”, “quiero estudiar mis apuntes” or “undo the last change”. PatchDawn says which function does that and asks before opening it. If you answer no, the message goes to the AI and that function is not offered again until you restart. When it is not sure, it only leaves a line with the command and the message goes on. Your local model makes this decision, which takes a moment and only happens with messages that share words with a function. With an online provider nothing extra is sent, and only very clear phrases are recognized. Scripts never get these questions.

A command without its word asks for it, for example `/btw`, `/read` or `/library ask`. `/study`, `/goal`, `/away`, `/eval`, `/hook` and `/export` end with a few numbered next steps. **Enter** goes back.

Open `/help` for first steps, `/help topics` for offline guides or `/help all` for commands grouped by purpose. Try `/help model` to connect a local model, `/help theme` to change the background or `/help chats` to find an old conversation.

You can also say what you want in English or Spanish. `/help find a chat` and `/help cambiar el fondo` show up to three actions, what each one does and an example. In the full-screen menu, **Enter** fills in the suggestion and a second **Enter** runs it. No model is called. Words you remember go with the suggestion, so `/help buscar chat de pizza` offers `/chats pizza`.

The full-screen menu also recognizes common English and Spanish keywords. For example, `/tema` suggests `/theme`, `/modelo` suggests `/model` and `/nombre` suggests `/rename`. In line mode, use `/help tema` to look up the command. Suggestions stay local and only include commands available in your profile.

## Personalize the terminal

Type `/settings` or press **Ctrl+G** from an empty message box. Use Tab or Shift+Tab to switch pages, the arrow keys to move, and Space or Enter to change a setting. Press `/` to search labels. Esc clears the filter or closes the menu. An asterisk marks changes made during the visit. The settings screen shows a live preview on wide terminals. The plain interface uses numbered choices.

Type `/language`, or open **General → Language**. `/language es`, `/language en` and `/language auto` choose directly. Choose English, Español or Automatic. Automatic checks LC_ALL, LC_MESSAGES and LANG in order, then AppleLanguages on macOS. Unsupported locales use English. The choice lives in a private file named `language` in the data folder. It applies across projects and profiles and never changes messages, model instructions, approvals or settings exports.

En **General → Idioma** puedes elegir español, inglés o el idioma del sistema. Los comandos conservan sus nombres. Responde `s`, `sí`, `y` o `yes` para confirmar una acción. Enter la rechaza.

| Command | Effect |
|---|---|
| `/theme project Sakura` | Store a theme for this project only. |
| `/theme` | Open PATCHDAWN WORLDS with a live preview of 33 worlds. Set one directly with its name or the start of it, such as `/theme Saturn` or `/theme neon`. |
| `/ambient off` | Hide the scene. Use `/ambient on` to restore it. |
| `/effects off` | Disable reactive lighting. Keep the status text and tool indicators. |
| `/profile` | Switch AI Profiles or create your own. Also available as `/settings Profiles`. |
| `/settings Banner` | Preview both PatchDawn banners. Choose Auto, Small, Large or Line, switch lettering, pick a gradient or reverse it. Use **g** for global or project scope. The project picker always uses global settings. Reset banner affects only the current scope. |
| `/settings Appearance` | Tune the sky, disk size, brightness, jets and transitions. Focus Mode hides the scene during chat and gives the text more room. |
| `/settings Performance` | Inspect frame cost, tune the FPS ceiling or enable low power. |
| `/status` | See your project, your AI and the changes that wait for you. |
| `/doctor` | Doctor mode checks the whole program. Also the first row of `/settings`. |

The default chat uses 70% scale and the 30% brightness preset. Turn off **Persistent Singularity** for just the star field and dust. Turn off **Persistent Universe** to remove the entire background in conversations. The preview on the right shows the selected scene when space allows.

Open **Appearance → Milky Way** in `/settings` to preview camera modes, change the dust lanes or choose a repeatable sky. See [Galactic Panorama](../SINGULARITY.md#milky-way--galactic-panorama) for controls, performance and limitations.

Press `g` to switch between global and project preferences. Each change saves immediately. Project values override global values. The initial scope is global until a project has overrides. Direct theme and effect commands use the current scope. Reset in Advanced clears only the selected scope. Export writes the effective preferences to `settings-export.json` in the private PatchDawn directory. Import reads that same file and asks before replacing a scope. Model selection, workspace access and memory commands retain their own confirmation rules.

The [Singularity guide](../SINGULARITY.md) covers the rendering pipeline, controls, terminal capabilities and measurement method.

## Distributed Intelligence

- [Register an inference node](nodes.md), preview model routing and inspect the infrastructure monitor. [Connect a Linux server](linux-node.md) over SSH.
- [Queue scoped roles](fleet.md) on selected models, inspect dependencies and recover interrupted work.

### Connected projects

Keep the original project open and use `/workspace list` to see linked projects. The bare `/workspace` still selects editing permissions. Before applying a plan, use `/workspace check 1` and `/workspace diff 1`. Choose `/workspace apply-verified 1` to require matching test results for every proposed project and confirm each folder. See the [workspace guide](workspaces.md) for the boundaries between projects and how to review or recover a plan.

The default installer only requires Python. Run `python3 -I install.py --native` to build the optional Rust tokenizer from the packaged source using an installed stable rustc. No dependency downloads are required. The launcher pins the helper by its SHA-256. It falls back to Python if the library is unavailable or input needs the full lexer. Check the active implementation with `/doctor`. Both builds use the same terminal and session format.

## Try a first change

Open [examples/store](../examples/store) as the project. It contains an intentional addition bug. In Isolated mode run `/test` and approve the test copy after reviewing its contents. Two of the three tests should fail. Ask the model to fix the total in store.py by multiplying price by quantity while preserving negative input checks. If prompted to apply immediately, decline so you can inspect the proposal.

Use `/diff store.py` to check the change and `/test` to verify all three tests. If the result is correct, use `/apply` and confirm. Use `/undo store.py` to reverse it. Model output varies. You can always decline a prompt with Enter at `[y/N]`.

### Test a project that uses installed packages

The built-in runners need no packages. If your tests do, run `/test setup` once. PatchDawn proposes the test script in package.json, pytest from the project's `.venv` or `cargo test`. You can also type a command, such as `/test setup pytest -q tests`. Review the exact command, program and folders before approving. Afterwards `/test`, repairs, team checks and `/goal auto` use it.

- Install the packages yourself first. PatchDawn never installs anything and skips scripts such as `pretest`.
- Tests run in a temporary copy without a network, including localhost, for up to 10 minutes. `node_modules` and `.venv` are linked read-only. Cargo gets a private copy of the crates in Cargo.lock and compiles again on each run.
- Changing the command, the program, the test script, a lockfile or the installed packages asks for approval again. Use `/test show` to review it and `/test forget` to return to the built-in runners.
- The result needs exit status 0 and at least one passing test. If PatchDawn cannot read the number of tests, it says so and uses only the exit status. A proposal fails if fewer tests pass than before with the same test files.
- The copy contains the files in `/files` plus common test configuration. Suites that need images, snapshots, hidden files, a database or a local server can fail. Yarn Plug'n'Play, linked packages outside the project, packages nested inside workspaces and Git crates without `cargo vendor` are not supported.

Installed packages are code from other people. Read [the limits](../SECURITY.md#project-test-command) before approving.

## Choose how changes reach the project

| Mode | Behavior |
|---|---|
| 1 · Isolated | Stages changes locally for review. Applying requires confirmation. |
| 2 · Local | Requires explicit permission for direct edits in this session. Ordinary chat can apply after authorized checks pass. With no tests it may create new files. Existing file changes without tests require confirmation. |
| 3 · Plan | Allows analysis and discussion without applying edits. Approving tests still runs project code in a copy. |

### Approvals for this chat

Open `/permissions` or Settings → Permissions. Use the arrow keys or Tab, Enter to select and Esc to cancel. The line interface accepts numbers. Check the active mode with `/status`.

| Shortcut | Approval policy |
|---|---|
| `/permissions ask` | Review tests and confirm writes in Isolated mode. |
| `/permissions auto` | Run unchanged built-in tests in a restricted copy. Apply passing proposals and allow new files without tests. Ask for untested edits to existing files, custom tests and diagnostics. |
| `/permissions full` | Also allow untested edits to existing project files and run previously approved project tests and checks in restricted copies. |

Auto and Full require explicit confirmation. A retry that adds files to the proposal shows their diff and requests separate approval even in Full. Declining leaves the original proposal pending. For example, if a cart test fails while adding `hello.py`, you can reject the cart repair and inspect `/diff`. Use `/apply hello.py` only after reviewing the failure.

Full applies only to the current project and chat. Browser checks, protected paths, external transfers, tool approvals, offline mode and failed verification retain their separate controls. Switching workspaces, starting a new chat or resuming one clears the grant. Use `/workspace` for the original Local mode with manual test approval or `/plan` for read-only work.

Use trusted projects and keep an independent backup. Read [Security and privacy](../SECURITY.md) before granting permissions. Team, parallel and plugin proposals stay pending until you approve them.

## Doctor mode

Open `/settings` and choose **Doctor mode**, or type `/doctor`. It checks the program, your chats and settings, your AI with one short question, whether other computers could use your AI, isolated tests and optional programs. It then tries the commands in a separate copy with invented data and an offline connection. Each problem comes with what to do, and some can be fixed by typing their number.

- Your files, chats and settings are not changed. The trial never sees them.
- It asks before it checks the internet. With a yes it opens a fixed page of wikipedia.org and api.github.com. Online AI services, connected tools and other computers are listed and never contacted.
- `/doctor auto on` makes a short check of the program, your data and the AI server each time you open PatchDawn. It sends nothing out. `/doctor auto off` stops it.
- `/doctor details` prints the technical report.
- Some commands are only opened, because what they do needs your AI, a window or a longer job. `/benchmark`, `/finder`, `/project` and `/exit` are not run. A clean result means these checks passed. It does not measure how good the answers of your AI are.

## Diagnostics and local connections

Use `/check setup` to review the available tools and approve them for the current project. PatchDawn uses installed Ruff, TypeScript and Cargo tools on temporary copies. It compares results against the original and annotates new issues in `/diff`. An incomplete check does not count as a pass. Review build scripts and macros before authorizing Cargo.

- `/check` checks the current proposal or project. `/check fix` requests a correction for the first affected file.
- `/check show` displays approvals. `/check forget` withdraws them.
- `/offline on` restricts PatchDawn to the local model endpoints at 127.0.0.1 on ports 1234 and 11434. This preference persists across windows using the same data folder. `/offline` and `/doctor details` show live checks. Restart older versions before relying on the setting.
- `/offline off` requires confirmation. Set `CONTINUUM_OFFLINE=1` to keep the mode on for the process.

This control covers the harness and its supported execution paths. It cannot control what an independent model server does with its own network access. Browser checks, remote nodes and hosted models are unavailable in offline mode.

## Undo, redo and work with files

Type what you want, such as `undo that`, `deshaz eso`, `run the tests` or `borra notas.txt`. When the whole message is one of these requests, PatchDawn does it without a model. Anything longer goes to the AI as before.

- `/undo` reverses everything the last operation wrote, even in several files. Lines you edited by hand stay. If they overlap, nothing is written and PatchDawn says so. `/undo store.py` reverses the last change to one file.
- `/redo` brings back what you just undid. It stops being available after newer work.
- `/run main.py` runs a Python or JavaScript file in a restricted copy without internet, for up to 20 seconds. What the program writes stays in the copy. It cannot answer a program that asks for typed text.
- `/move old.py new.py` moves or renames a file. It never replaces another file, and it names the files that still use the old name. It does not change them.
- `/delete notes.txt` deletes text files that `/undo` can bring back. Tests, folders, files with keys and files PatchDawn cannot read are left for you to delete.

Each one asks first and checks the disk afterwards.

After a request PatchDawn says what is on disk. `written and read back` means the file has the approved content. `checks passed` appears only when your tests ran on exactly those files. `Incomplete` names a file you asked for that is still missing. `Not where you asked` means the file is in another folder. If you asked for work and nothing changed, a line says so whatever the AI answers.

The AI can add a new test file when you ask for tests. It cannot change a test that already exists, or `conftest.py`. When the result includes tests it has just written, PatchDawn says so. Read them before you trust the result.

## Return your files to an earlier moment

PatchDawn keeps the text of each file before and after every change it writes. `/timeline` shows those moments, the newest first. You can also type `historial de cambios` or `show me the file history`.

| Command | What it does |
|---|---|
| `/timeline` | Lists the moments and the points you saved. It also names the files you changed yourself since then |
| `/timeline 3` | Shows what changed at moment 3 |
| `/timeline compare 1 3` | Compares two moments. Without the second one, it compares with your files now. Add a file name to see only that one |
| `/timeline save before the redesign` | Saves a point with every text file PatchDawn can read, also the ones it never wrote |
| `/timeline forget before the redesign` | Removes a point. Your files do not change |
| `/restore 3` | Returns your files to right after moment 3. `/restore 0` is before PatchDawn changed anything |
| `/restore 3 index.html` | Returns one or several files |
| `/restore index.html` | Offers the saved versions of that file. `restaura la página` and `restore the page` do the same |
| `/restore index.html previous` | Returns that file to its newest other version without choosing |
| `/restore 3 index.html parts` | Lets you choose which parts go back |

- It shows the difference and asks before it writes. `/undo` takes the return back and `/redo` repeats it.
- Lines you changed yourself stay when they are in another place. If you changed the same place, or only you changed the file, it asks about that. Say no and the file stays as you have it. Add `exact` to include your changes too. It names the files where that happens before asking.
- A file that only you made is never removed.
- Several files go back together or not at all. If the program closes halfway, the next start puts every file back as it was before the return.
- If you save a file in the very moment that it is changing, your text is kept and the change stops. If two versions meet, one stays next to the file with `.kept` at the end of its name.
- `Restored and checked on disk` appears only after reading each file again and finding the expected text. If some file stayed as it was, it says that not everything went back.
- A message that sounds like going back without saying exactly to what, such as `I liked the old version`, shows the saved version first. Say yes to return, or no and the AI reads your message. If there are several versions or pages, you choose.
- If the AI says it restored a file and wrote something new, PatchDawn offers the saved version before you approve that text.
- If the AI says it restored a file and that text is not equal to any saved version, PatchDawn tells you.

Each project keeps up to 30 points and 50 MB of them, and refuses a new one instead of deleting an old one. Files that may hold keys are left out of points. Protected files, such as existing tests, can be compared and not written. The history covers text and not file permissions. It cannot know the changes that other programs made to files PatchDawn did not write or save in a point.

## Receipts of what was done and checked

Each time PatchDawn writes a file or runs something, it keeps a receipt in this project. The history of changes, the disk, the checks it ran and your answers fill it. What the AI says never does.

| Command | What it does |
|---|---|
| `/proof` | Shows the latest receipt |
| `/proof list` | Lists the latest 20 |
| `/proof 12` | Opens one |
| `/proof check 12` | Compares the receipt with your files now |
| `/proof export 12` | Saves a Markdown copy in the PatchDawn data folder. Add `json` for a structured one |
| `/proof forget 12` | Deletes it. `/proof forget all` deletes those of this project |

A receipt answers three different questions:

1. **Files.** Is each file on disk as it was written? PatchDawn reads it again, and checks the syntax of Python, JSON and TOML.
2. **It runs.** Did tests that already existed pass with these exact files, and did they reach the new lines? If the AI wrote the tests now, or the tests do not show which lines they ran, it says `partly`.
3. **It is what you asked.** Only you can tell. PatchDawn answers it alone when the request has one exact result, such as `/undo` or `/restore`.

The result is `Verified` only when the first two are proved, or when the exact result is on disk. Receipts keep names, dates and a SHA-256 number for each text, never the text of a file. Your request is kept with keys and folders of your computer removed. If something still looks like a key, the receipt is not saved. Each project keeps the newest 300.

Each receipt has a digest and the digest of the one before. This finds changes made by mistake. Someone who can edit your data folder could also rewrite the receipts. To check an exported JSON without PatchDawn, compare `digest` with the SHA-256 of `body` written as JSON with sorted keys, no spaces and UTF-8 text.

If the AI says that it tested, installed, made, changed or deleted something and that did not happen, PatchDawn says so after the request, and the receipt keeps it.

## Rewind a conversation or its files

Run `/rewind` in a saved chat. Each number marks the moment **before** a request.
For example, `/rewind 2 both` previews the chat entries and file changes from
the second request onward. Review the diff and confirm, or press Enter to cancel.

- `/rewind 2 chat` opens a separate chat with just the earlier entries. The original stays in `/chats`. Existing project decisions remain in memory.
- `/rewind 2 files` reverses active, recorded writes from this chat. Unrelated manual lines stay. Ambiguous edits, modified new files and newer overlapping writes block the operation.
- `/rewind 2 both` combines those actions. Finish or cancel pending work first.
- `/rewind undo` returns to the previous state from the resulting chat. Each project keeps one undo point. Use it before sending another turn, changing the original chat or applying further writes.

Earlier chats may lack request times. A fork does not take ownership of earlier
writes. Resume the original to reverse those. The project journal keeps the
last reversible file contents in the same private database as backups.
Reopening the project after a forced exit rolls back an unfinished rewind,
preserving unexpected manual changes for review. It does not undo shell
commands, external effects or edits outside the agent's file journal.

## Command guide

| Task | Commands |
|---|---|
| Setup | `/setup`, `/doctor`, `/provider`, `/model`, `/status` |
| Inspect | `/map [file]`, `/map impact file\|symbol`, `/map routes`, `/map cycles`, `/map browse`, `/index [symbol]`, `/refs name`, `/deps [path]`, `/project`, `/files`, `/git`, `/read path [line]`, `/finder [path]` |
| Files | `/run FILE`, `/move FILE NEW`, `/delete FILE` |
| Permissions | `/workspace`, `/permissions`, `/plan` |
| Diagnostics | `/check`, `/check setup`, `/check show`, `/check fix`, `/check forget`, `/offline [on/off]` |
| Git | `/git`, `/commit [files]`, `/branch`, `/branch new NAME`, `/branch goal ID`, `/branch copy NAME` |
| Optional container | `/container`, `/container use IMAGE [-- COMMAND]`, `/container off` |
| Verify | `/languages`, `/test`, `/test setup [COMMAND]`, `/test show`, `/test forget`, `/web [path.html]`, `/review file \| goal` |
| Review and recover | `/diff [file]`, `/pick [file]`, `/apply [file]`, `/discard [file]`, `/backups`, `/undo [file]`, `/redo`, `/timeline`, `/timeline N`, `/timeline save NAME`, `/timeline forget NAME`, `/timeline compare N [N] [file]`, `/restore N [file]`, `/restore [file]`, `/proof [N]`, `/proof list`, `/proof check [N]`, `/proof export [N] [json]`, `/proof forget N \| all`, `/batch`, `/batch undo`, `/rewind`, `/rewind undo` |
| Project rules | `/rules`, `/rules PATH`, `/rules review` |
| Model choice and measurements | `/tune`, `/tune setup`, `/tune best`, `/tune compare MODEL MODEL`, `/fit [GB]`, `/eval case [add\|run\|show\|forget]`, `/eval run [MODEL] [--repeat N]`, `/eval show [ID]`, `/eval compare ID ID` |
| Review files | `/export goal ID`, `/export diff [file]` |
| Saved plans | `/goal [page]`, `/goal new OBJECTIVE`, `/goal draft OBJECTIVE`, `/goal template`, `/goal edit ID`, `/goal auto ID [MINUTES]`, `/goal retry ID STEP`, `/goal budget ID CALLS`, `/goal next ID`, `/goal verify ID`, `/goal show ID`, `/goal accept ID`, `/goal cancel ID` |
| Tasks | `/tasks [page]`, `/continue [id]`, `/cancel [id]`, `/rollback [id]` |
| Conversations | `/chats [text]`, `/sessions [page]`, `/sessions pending`, `/sessions search text`, `/resume [number or name]`, `/rename [name]`, `/favorite [number]`, `/archive [number]`, `/fork [message]`, `/pause [name]`, `/new` |
| Library | `/library add [file]`, `/library ask question`, `/library search words`, `/library use N N\|all`, `/library open N [place]`, `/library cite [N]`, `/library refresh N`, `/library remove N` |
| Study | `/study`, `/study new [N] [topic]`, `/study research N [cards]`, `/study review [set]`, `/study exam [set]`, `/study cards set`, `/study progress`, `/study drop card`, `/study remove set` |
| Research | `/research [quick\|deep\|verify] [only=NAMES] text`, `/research`, `/research open\|remove N`, `/research sources [on\|off NAME]`, `/research sources searxng\|forum URL`, `/research cache [clear]` |
| About you | `/remember [text]`, `/remember edit N text`, `/remember forget N`, `/remember share\|keep N`, `/remember on\|off` |
| Context | `/context`, `/context show part`, `/context messages`, `/context pin\|unpin N`, `/context exclude\|include N, N-M or file`, `/context summary`, `/compact`, `/compact undo`, `/memory`, `/history [number]`, `/history search text` |
| Infrastructure | `/nodes`, `/router`, `/benchmark`, `/monitor` |
| Diagnostics | `/activity`, `/resources`, `/route [role] [reset]` |
| Origin of each line | `/why FILE`, `/why FILE:LINE`, `/replay [CHAT]` |
| Learn | `/explain [FILE]`, `/explain quiz [FILE]`, `/hints on`, `/hints off` |
| Unattended plans | `/away`, `/away add PLAN`, `/away start [HOURS] [calls=N] [battery=N]`, `/away review`, `/away remove PLAN` |
| Several computers | `/fleet allow FOLDER`, `/fleet allow` to renew expired permissions, `/fleet machines`, `/fleet share`, `/fleet data [MACHINE]`, `/fleet deny MACHINE` |
| Your own commands | `/hook`, `/hook add COMMAND {files}`, `/hook run`, `/hook on N`, `/hook off N`, `/hook remove N` |
| Agents | `/fleet`, `/team`, `/team pair`, `/team last`, `/parallel`, `/agents` |
| Extensions | `/skills`, `/skill NAME [task]`, `/skill show NAME [file]`, `/skill run NAME SCRIPT`, `/plugins`, `/plugin`, `/mcp` |
| Session | `/help`, `/help topics`, `/help all`, `/exit` |

## Resume a conversation

### Find a chat

Type `/chats` to browse saved chats for this profile and project. In Companion, you only need the same profile. Unnamed chats show a preview of your first message. Search by title or a few words you wrote, even if you never named the chat. For example, try `/chats pizza`. The picker shows your profile and, when applicable, the project. Search ignores accents. Type `/rename` and answer the prompt, or use `/rename Pizza ideas` in an open conversation. Press Enter with a blank name to cancel. Use `/status` to check which chat is open. Run `/help chats` for a short walkthrough.

Press Ctrl+U to clear a search, press Tab for pending changes, favorites or archived chats, use arrows or Page Up and Page Down to navigate, then Enter to resume. If nothing matches, choose between clearing the search and opening another profile. Each profile keeps its own chats. Esc keeps the current conversation. In simple mode use `/sessions` and `/resume`. Titles must be unique in the project. Numeric names are reserved for IDs.

Keep a chat at hand with `/favorite` and hide one with `/archive`. Both work on the open chat or on the number you give, and typing them again undoes the change. Inside `/chats`, use Ctrl+F and Ctrl+A on the selected chat. Archiving deletes nothing. The chat leaves the list, the search and `/resume` without a number, but `/resume 3` still opens it. Chats with pending changes always appear in the pending list.

Inside `/chats`, Ctrl+T switches between today, the last 7 days, the last 30 days and any date. Ctrl+L goes through the models you used here. In line mode, use `/sessions today`, `week`, `month`, `favorites`, `archived` or `model NAME`. Chats saved before 10.2.0 have no model name.

`/sessions projects` lists the folders with chats in this profile. It shows names, counts and dates, never messages. Open one with `/project`.

`/fork` continues in a copy of the open chat and leaves the original as it was. `/fork 4` copies messages 1 to 4, plus the reply that follows if message 4 is yours. Find the numbers in `/history`. It copies the conversation, not your files. To return files to an earlier point, use `/rewind`.

### Save a plan for this project

Use `/goal new Raise and report the retry limit`. Enter each step, optional relative file paths and optional step numbers it depends on. Separate multiple entries with commas. For example, enter “Raise the limit” with `conf.py` and no dependencies, then “Show the limit” with `report.py` and dependency `1`. Press Enter at the next empty step to review. A plan takes one to eight steps, up to 500 characters each.

Decline to keep the draft. Use `/goal` to find its ID and `/goal show 1` to read it later. Only one plan can be active per project. Acceptance saves that choice. It grants no permissions. Cancellation keeps the plan in the local session database. For an optional local draft use `/goal draft OBJECTIVE`. That single planning call sends only the objective and instructions. Review the draft, set a limit with `/goal budget 1 6` (1–48 calls, default 12), then use `/goal accept 1`.

Reuse a plan with `/goal template`. Built-in outlines cover implementation, research and verification. The verification outline writes a checklist, since the model never edits test files. `/goal template show implement` previews one and `/goal template use implement Limit the retries` creates a draft. Adjust it with `/goal edit 1`. Save your own with `/goal template save 1 my-flow`. Saved templates work in all your projects, so keep private details out of the step text. File paths are never saved.

Run `/goal next 1` to confirm one ready step. This uses the selected local model in isolated mode. Specify paths to restrict writes. Without paths, the usual project rules apply. Test and apply prompts still require separate approval. Model calls during execution, including retries, count toward the plan limit. Use `/tasks` and `/continue TASK` after an interruption.

To run the remaining steps together, use `/goal auto 1 10` for up to 10 minutes (1–30). Every step needs explicit files and the project needs supported tests. One question covers the listed steps, calls and test runs. The model cannot edit test files, so write the tests that matter before starting. Changes stay in memory. The run stops at any limit, failed check or action outside the plan. You then review one combined diff and apply or discard the verified steps. Discarded calls still count. A test already running can finish after the time limit.

A draft shows conflicts with current project decisions. Acceptance records the relevant decision IDs for each step. Plans never teach memory. If a relevant decision changes, review the stale step, cancel the plan and create a new one. A conflicting step stops before inference. For a verified step, confirm the suggested `/goal link 1 2 3` to associate goal 1, step 2 with decision 3. Each step has one optional link. Undoing that change removes the link. Matching uses explicit statements and topic rules and can miss paraphrases.

Only applied changes with a passing check on matching files can unlock dependent steps. After an unchecked change, try `/goal verify 1` to run available tests with approval. One passing check covers every applied step. After a discarded, cancelled or rolled back step, `/goal retry 1 2` prepares step 2 of goal 1 to run again. If the call limit runs out, `/goal budget 1 20` asks before changing it. `/goal show 1` explains what blocks a plan. If no supported check exists or a step produced no changes, review the result and cancel or replace the plan. Use `/rollback TASK` to undo an applied task. Cancelling a plan leaves existing changes and its history intact. The separate `/plan` command still enables read-only mode.

### Choose a model for your Mac

Run `/fit` to read your chip, memory, GPU cores and free disk, and compare them with a short list of local coding models. It separates models that fit, are tight or are too large. A result from `/eval` on this Mac counts more than any estimate. PatchDawn prints the download command for LM Studio or Ollama and never downloads a model. If the best choice is already installed, it can select it after you confirm. `/fit 16` previews a Mac with 16 GB.

Memory and speed are estimates from published file sizes and memory bandwidth. The list has a review date and does not update itself.

### Measure your local models

### Performance and advice

`/tune` shows each installed model with its speed, its `/eval` result and its memory. Every line starts with where it comes from. **Measured** speed is the median of up to 60 of your own local replies. PatchDawn keeps only times and counts, never text. **Estimate** comes from published sizes and memory bandwidth. **No data** means it will not guess.

`/tune setup` asks what you do most and what matters more. It can measure missing models first, then proposes one and says why. It changes your model only after a yes. For code it orders models by tasks of that kind solved in `/eval`. If you prefer quicker replies, a faster model wins only when it keeps at least 80% of the best result. The 30 tasks are few, so close results are marked as possible chance. There are no conversation tasks, so for talking only speed counts.

`/tune compare A B` puts two models side by side and warns when context, attempts or PatchDawn versions differ.

`/router auto` uses the same results. It stays with the loaded model unless another one did better here by more than chance, and prints the reason under **Why**. It looks at `/eval` tasks like your request and at receipts of this project that ended as verified or failed. A model that was never measured counts as neither good nor bad. In manual mode nothing changes by itself. After a request that fails, PatchDawn may name one installed model that did clearly better, once in each chat.

### Your own cases

After a fix that passes its tests, `/eval case add` turns it into a case. PatchDawn runs the same tests on the old and new files in restricted copies. They must fail before and pass after. It lists the files and asks before saving. New or edited tests stay hidden from the model. A case holds up to 40 files and stays in the local database until `/eval case forget N`. Files that look like they hold a password are refused. Only the built-in test runners are supported, not an approved pytest or npm command. `/eval case run [MODEL]` tries a model on every case of the project. Results stay apart from the 30 fixed tasks.

Use `/eval run` to test the selected local model, or `/eval run MODEL` for another model on the same server. It runs 30 short Python tasks with fictional files and never reads your project or chats. A failed edit or check is retried with the same limit as your chats. Each run has a 20 minute limit and nothing is saved if you stop it or the server fails.

Use `/eval run --repeat 3` or `/eval run MODEL --repeat 3` to measure consistency. Choose 1 to 5 consecutive runs. Confirm the total time budget once. PatchDawn saves the runs together only when all finish. The summary shows each run ID, the score range and which tasks passed only some of the time. Use `/eval show ID` to inspect an individual run. The latest score still comes from the last run.

`/eval` lists the latest result of each model. `/eval show` explains failures and compares the run with the previous one. Local models vary between runs, so PatchDawn warns when a difference can be chance. A high score on these tasks does not promise good results on a large project. `/setup` shows the results next to each model with a memory estimate based on its name.

### Give each folder its own rules

Write conventions in `AGENTS.md` at the project root or in any subfolder. A local request includes the files on the path from the root to each file it is about. When they disagree, the model is told that the closest one wins. PatchDawn shows a new file, or the diff of a changed one, and asks before using it. Declining keeps it out of requests until you accept it with `/rules review`.

`/rules` lists the files, their size, the folder they govern and what they override. `/rules api/orders.py` shows what applies to one file. Rules use at most a quarter of the input space, and a cut is always reported. They are guidance that a model can miss. They never grant permissions or replace your review. Chat, goals and `/workspace` chats use them. The separate roles in `/team`, `/parallel`, `/agents`, `/fleet` and `/review` do not.

### Share a plan or changes for review

Use `/export goal 1` or `/export diff conf.py` to preview a Markdown file and save it in the private PatchDawn data folder. `/export diff` includes every pending change. The file contains only what the preview shows. PatchDawn sends nothing. A conservative filter refuses text that looks like a credential, an excluded file or an absolute path, so some harmless content can be refused too. Read the file before you share it.

### Continue interrupted work

Use `/tasks` to list the most recent 20 tasks in this project. Use `/tasks 2` for the next page. Task IDs and chat IDs are separate. A task can be interrupted before its first chat entry. Open the same project after a restart and use `/continue 4` for task 4. Without an ID, PatchDawn chooses the newest unfinished task.

- During a working prompt that shows task controls, type `/pause` or `/cancel` and press Enter. Esc interrupts the current call. In the simple terminal use Ctrl+C. A paused task can be continued. Cancellation stops further automatic continuation and keeps saved proposals and writes. Use `/discard` to drop proposals.
- Continuation uses the configured local model and Isolated mode. Read-only tasks stay in Plan. An unfinished request can be sent again. Review and approve new test runs. An unchanged verified proposal can proceed to review without another test. Use `/test` or `/web` to retry a failed check.
- A team resumes outstanding roles with renewed authorization and the same local model and project snapshot. A partial pair remains private until both drafts pass validation. Parallel and plugin edits enter the task list once staged. Independent reviews, MCP calls and read-only subagent runs have separate histories and cannot be restarted with this command.
- Use `/rollback 4` to review and confirm reversal of active writes from task 4. Without an ID this selects the newest task with active writes. Later changes can block rollback. Check `/backups` and `/diff` before retrying. Multi-file operations commit one file at a time.

Use `/pause Checkout` between turns to save proposals and open a fresh chat. Return with `/resume Checkout`. PatchDawn restores the local history and pending changes in Isolated mode. Review conflicts in `/status` and inspect `/diff`. If a write was interrupted, recovery compares the old, proposed and current contents before recording its outcome. Check `/batch` for partial writes. Never assume an interrupted operation completed.

Exit with `/exit` or Ctrl+D at an empty prompt. PatchDawn restores the previous terminal screen and shows the project and resume command for a saved session. The token total includes reported input and output. Cached tokens are included in input. Partial or missing usage is labeled. This is separate from the estimated context percentage.

## Project context

Review `/files` before starting. The client selects supported UTF-8 text files up to 100,000 bytes each, 1,500 files and eight million characters per project. Open a subfolder for larger projects. Hidden paths, symlinks, common dependencies and suspected secrets are filtered. Tests and AGENTS.md are protected from edits. A proposal supports up to eight edits.

Place a `.continuumignore` or `.agentignore` file in the project or a subfolder, for example

~~~text
private-data/
*.local.json
reports/**/customers.txt
~~~

Both files use the same syntax and combine with common `.gitignore` patterns. None can re-include what another excludes. Matching is conservative and case-insensitive. Negation does not re-include excluded paths. Changing exclusions leaves past chats intact. If access changes, review `/memory project` and consider `/memory off` before starting a fresh chat.

### Choose what the model reads

In full screen `/context` opens a panel with each part of the next message, from the built-in rules to your chat, and its size. Press Enter to read the exact text, M to choose messages and C to summarize. In `/context messages`, P pins a request and X leaves a message out. Nothing leaves the chat. Leaving out a message covered by a summary opens that summary again, so the next one does not repeat it. `/context exclude FILE` keeps a file out of chat requests in this project. Tests and `/team` still use it. To hide a file from every feature use `.agentignore`.

### Library

`/library add` reads one document you choose: PDF, Word (`.docx`), slides (`.pptx`), Markdown, text, saved web pages, SRT or VTT. The limit is 60 MB and 3 million letters per file. Its text and a word index stay in the local database of that profile. The original is never changed. On macOS the system reads the PDF in a sandbox with no connections, no writing and no other file of yours. On Linux it uses `pdftotext` from poppler-utils in the same kind of isolation. Scanned pages have no text, so they cannot be read.

`/library ask` finds matching passages and asks the local model for short statements, each with an exact quote. PatchDawn checks that the quote is in the passage and that every number is there too. Statements that fail are left out and counted. If none remains, it says that your documents do not answer. A real quote can still be misread, so open it with `/library cite 1`. Sentences that give orders to the AI are removed before the model sees them. This stops common tricks, not every possible one.

`/library use 1 3` limits answers to some documents. `/library refresh N` reads a changed original again. `/library remove N` erases the text and index. Answers already in a chat keep their quotes until you delete that chat.

### Study

`/study new 10` asks the local model for questions about the documents chosen in `/library`. Add a topic to narrow it. A question is kept only when its quote is in the document, most words and every number of its answer are in the same passage, and its four choices are different. The rest are left out and counted. This does not prove that a question is good or that a wrong choice is truly wrong, so read the cards with `/study cards 1` and erase the bad ones with `/study drop N`.

`/study review` shows the cards that are due. Press Enter to see the answer, or type `H` for up to three hints. Then grade yourself. A missed card returns in 10 minutes, and each good answer waits longer, up to a year. `/study exam` takes up to 10 questions with four choices and gives corrections at the end. Both save after each answer, so Esc pauses safely. Missed exam questions go back to review. After the cards exist, none of this needs a model.

`/study progress` counts real reviews and exams. It does not estimate your level. Everything belongs to the current profile. `/study remove N` erases a set with its exams and progress. Removing a document keeps its cards, which still contain quotes from it.

### Research

PatchDawn Research Engine looks in several places, compares what they say and keeps the result in your profile. You can type `/research` and answer the question, write “busca en internet…” or “search the web for…” in a message, or end a message with `/research`. It always asks before it searches. In a project the message has to name the web, because “busca el error” is about your files.

Your local model writes the searches and the statements, and points to the sentence behind each one. The program chooses the places, copies the quotes from the source and decides what may be called checked.

| Mode | What it does | At most |
| --- | --- | --- |
| `/research quick` | One search in up to 4 services. It is also what `/research TEXT` does. | 6 pages, 30 requests |
| `/research deep` | Splits the question in up to 3 parts, uses up to 6 services and offers a second search for facts with a single source. | 16 pages, 70 requests, plus 6 pages in the second search |
| `/research verify` | Looks for support and contradiction of up to 3 statements separated by `;`. | 16 pages, 45 requests |

**Permission.** Each search shows the exact words, sites and limits, and asks. A second search asks again. Pages that a search returns are opened within that limit, and links inside them are never followed. Your documents, chats and facts are not sent. If you answer no, or offline mode is on, only your library is used.

**Places.** The subject decides which ones are used. `/research sources` lists them. Turn one off with `off NAME`, or choose with `only=wikipedia,github`.

| Name | What it reads | Needs |
| --- | --- | --- |
| `docs` | Python, MDN and the Read the Docs pages of a project you name | |
| `stackoverflow`, `github` | Answers, and repositories with their issues | A `CONTINUUM_RESEARCH_GITHUB` token is optional and raises the limit |
| `openalex`, `europepmc`, `arxiv` | Abstracts of papers and preprints, not the full text | |
| `wikipedia` | In your language and in English | |
| `hackernews`, `forums` | Discussions. Discourse forums for Python, Rust, Swift, Docker, Kubernetes and Nix, and any you add with `sources forum URL` | |
| `reddit` | Posts and comments | An approved Reddit app in `CONTINUUM_RESEARCH_REDDIT_ID` and `CONTINUUM_RESEARCH_REDDIT_SECRET`. Reddit refuses programs without one |
| `marginalia` | Free web search with an index of small sites. It is a shared service and is sometimes slow or down | |
| `searxng` | The whole web, through a server you run. It passes your words to the search engines it has turned on, such as DuckDuckGo or Google | `/research sources searxng http://127.0.0.1:8888`, with `json` in `search.formats` of its `settings.yml` |
| `brave` | The whole web | A key in `CONTINUUM_RESEARCH_BRAVE` |

Only one web search is used at a time, in the order SearXNG, Brave, Marginalia. Keys are read from the environment and never saved.

**What you see first.** A few statements, each with its source and a short note such as “confirmed by independent sources” or “only one source”, and the addresses. `/research open N` shows every quote, rating and limit described here. If no statement answers the question, you see the closest sentences of the sources, with nothing written by the model.

**What the full report says.**

- **Checked** needs two or more sources that do not depend on each other, each with its own real quote, and at least one that is not weak. A contradiction needs the same. It means that they agree, not that it is proven.
- **Found in one source**, **Repeated, but only by weak sources** and **Not enough evidence** say what is lacking.
- **Sources disagree** shows both quotes. **It depends** marks a quote that limits the date, version or conditions.
- **Opinions** and **Hypotheses** are kept apart and are never checked. Words such as “may” or “I think” in a quote are enough to move a statement there.

**How a source is rated.** Credibility is high, medium or low and comes from facts: the kind of site, votes, an accepted answer, citations or a retraction. There are no percentages. The reasons, the date and how many search words it covers are shown. Old sources are marked in subjects that change. Pages of one publisher, one author, with copied text, or where one cites the other count as one voice. Hidden relations cannot be seen.

**Limits.** A small model can misread a quote, miss a disagreement or choose poor search words. See the measured cases in [EVALUATION.md](../EVALUATION.md). Pages that need JavaScript or an account cannot be read. Use the sources, not only the summary, for health, legal or money decisions.

Replies are kept for 7 days in the local database so repeated searches send less. `/research cache clear` erases them. Reports stay until `/research remove N`. A report is also part of its chat, so delete the chat too if you want no copy. `/study research N` makes cards only from checked facts, and from single sources that are not weak, which the card says. Statements with a disagreement are never used.

### What it knows about you

`/remember I study at night` saves a fact of up to 300 letters for the current profile. PatchDawn never saves one on its own. If you write “remember that…” in a chat, it only shows the command. `/remember` lists each fact with its date and chat. `/remember share N` lets every profile use it. Only local models receive facts, and `/btw` never does. They take at most a tenth of the context and 600 tokens, newest first. The database is not encrypted, so do not keep secrets there. Text that looks like a password is refused.

### Map of a project

`/map` reads the current files without running them. It links Python, JavaScript, TypeScript, Go, Rust, HTML and CSS files. A link is certain when an import leads to one exact file. The rest say `guess`. `/map impact` keeps files that import the changed one apart from files that only use the same name, and lists the tests that reach it. Dynamic imports, plugins and configuration can hide uses. Routes are recognized by their shape in Flask, FastAPI, Django, Express and Next.js.

The context meter estimates the next request. `/context` shows the current budget, reserve and latest reported input. Use `/compact` to summarize a long chat locally. Automatic compaction also retains original entries. Review the latest summary with `/context summary`, search the originals locally with `/history search text`, or open a specific entry with `/history 7`. Important details may be omitted from summaries.

### Carry decisions across chats in one project

Project memory is on by default for ordinary local chat. Start one conversation with `Use SQLite for the database`. In a new chat in the same folder, ask `Which database should this migration use?`. PatchDawn looks up relevant decisions before calling the model and shows their IDs and sources. For a custom topic, use `Decision: release mascot = Otter` or the local command below.

| Command | What it does |
|---|---|
| `/memory project` | List decisions with IDs and their first recorded chat and entry, or a manual marker. For example, open chat 4 with `/resume 4` and inspect entry 7 with `/history 7`. Append a page number for more. |
| `/memory remember database = SQLite` | Save a short choice directly without calling a model. Use at most 60 characters for the topic and 100 for the value. |
| `/memory recall How do I write a migration?` | Preview local matches, including possible conflicts, before the context limit is applied. |
| `/memory alias 3 = límite de reintentos` | Link a local search phrase to the topic of decision 3. Competing values stay grouped. |
| `/memory aliases` and `/memory unalias límite de reintentos` | Inspect or remove search aliases for this folder. Forgetting the final choice also removes its aliases. |
| `/memory semantic How often should we try again?` | Preview similar topics with local LM Studio after approval. This works independently of automatic recall. |
| `/memory conflicts` | List competing values by topic. Add a page number to continue. |
| `/memory resolve 3` | Keep decision 3 and move competing values to local history. |
| `/memory history` | Review earlier values, their origin and their last confirmation locally. |
| `/memory remember database [tests] = SQLite` | Limit a choice to a named scope in the current project. |
| `/memory retract 3` | Retire a decision while preserving its source in the local history. |
| `/memory forget 3` | Erase the indexed value and its replacement trail. Original chats remain available. |
| `/memory off` and `/memory on` | Pause indexing and recall for this folder or re-enable them. Messages written while paused remain in chat but are skipped by the decision index when re-enabled. |

Value-only matches appear in `/memory recall` and cannot block or enter a task. Disabling memory retains decisions and aliases. Automatic recall requires complete phrases, with limited Spanish and English normalization. A match shows its reason and origin. A single word such as “back” in “back button” cannot trigger the “back end” alias. Aliases affect search only. Keep private information out of decisions, aliases and questions.

For optional similarity search, load `text-embedding-nomic-embed-text-v1.5` in LM Studio on 127.0.0.1:1234. Review the question and up to 24 recent eligible topic names before approving a single request. Values and chat entries stay out of the embedding request. The top three suggestions use cosine similarity and may be unrelated. They never block a task, change a decision or enter chat automatically. No vectors are saved. Use `/memory recall` for offline lookup.

When a new statement disagrees with a saved choice, PatchDawn records both and waits for your selection. A question or coding task that depends on a disputed topic pauses before inference. Review the values, resolve the conflict and use the displayed `/continue` command for a paused task. Unrelated topics stay available. Resolving or forgetting a decision preserves the original messages, so reopening a chat can still show its earlier choices. A new statement can reintroduce a choice.

Indexing is local and incremental. The first lookup covers saved chats in the same project. It recognizes explicit decisions and a limited set of short statements in English and Spanish, such as `Usaremos SQLite como base de datos`. Only entries marked as user requests qualify. Questions, multiline text, assistant replies, summaries and tool output are excluded. Some older chats lack role metadata. The matcher uses words, aliases and a few related terms. It can miss paraphrases and flag compatible choices as conflicts. Use the same topic for each revision and different topics for independent choices.

Ordinary local chat can receive up to four matching decisions within the remaining context budget. The CLI reports omissions. External providers, separate review and agent requests, and dedicated repair prompts receive no automatic project lookup. See [Security](../SECURITY.md) for data retention and external transfers.

### Inspect and restore chat memory

Open a conversation with `/chats`. Pins and summaries belong to that chat. A new chat has its own history and can recall project decisions. PatchDawn builds each new summary locally from the original entries and keeps their numbers stable, including after a restart.

| Command | What to expect |
|---|---|
| `/memory` | See how many originals were omitted or shortened and which entries supplied the active summary, in summary order. |
| `/memory sources 2` | Open the second page of sources. |
| `/memory recover Galatea` | Preview matching requests omitted or shortened in the current summary. |
| `/memory omitted` | List missing and partial entries, ten at a time. Add a page number to continue. |
| `/memory search checkout` | Search original text locally. See up to ten recent matches, then use `/history 7` to open entry 7. |
| `/memory pin 7` | Keep your own request in ordinary chat context, even if an earlier summary omitted it. |
| `/memory pins` and `/memory unpin 7` | Check pins or remove priority. Earlier summaries and original messages stay in the chat. |
| `/compact undo` | Expand one summary. Repeat to reach the full history. Later turns, pending changes and files stay intact. |

For example, search for a product decision, inspect its original wording and pin the request by number. Only explicitly identified user requests can be pinned. Older chats may lack that metadata or a source map. Expand an old summary to inspect the originals, then use `/compact` to rebuild if the chat is long enough.

A pin reserves space in the conversation. It does not grant permissions or make the model obey. Independent reviews, repair prompts and specialist agents have their own inputs. Include essential requirements in their task descriptions. If the active conversation is too large after undo, the next request can trigger another summary. If pinned text, detected constraints and the latest failure cannot fit, the request stops. Review pins, shorten the request or use a larger local context.

## Run checks

Use `/index` to inspect definitions, `/refs name` to find uses and `/deps` to view imports with source locations. Results come from the current bounded project snapshot, including staged proposals. The in-memory index compares visible contents on each snapshot and reuses unchanged symbol matches for the same request. The Python project map caches import names, routes and entry points. It resolves links again when files appear or disappear. JavaScript, TypeScript, Rust and Go use approximate token matching, without cross-file type or alias resolution.

Use `/languages` to inspect tool paths and matching files without executing them. `/test` asks before compiling or running. Nothing is downloaded or installed by the CLI.

| Adapter | Scope |
|---|---|
| Python | Standard library unittest |
| JavaScript and TypeScript | Node test runner. TypeScript requires native type stripping, supports .test and .spec with .ts, .mts or .cts, and skips type checking. |
| Rust | Standalone .rs files with literal `#[test]` or `#[cfg(test)]` via rustc --test, edition 2021, with Apple Command Line Tools. No Cargo or build scripts. |
| Go | Directories with *_test.go, offline, standard library and package sources only. Modules, cgo and toolchain downloads are disabled. |

Rust and Go compile in temporary scratch space, then run the binary under a separate read-only profile. Each compiler adapter has a 60-second budget and accepts up to 32 test targets. Missing tools or zero effective tests leave the check unverified.

Review all detected tests before approving. Python discovery includes nested test*.py files even outside packages. Empty, skipped-only and incomplete runs are not successful checks. JavaScript suites require a Node runtime supporting `--test-isolation=none`. Recheck with `/test` after manual edits. The client blocks conflicting writes. A manual override can still apply unverified work.

With a pending proposal, `/test` can also show whether a Python test failed before the change and passed after it. It runs the original once and the proposal in separate restricted copies, after the same approval. `Fix verified` names the test. `Fix not demonstrated` gives the reason, for example that the tests already passed. Only the built-in unittest runner reports this, and the evidence covers those tests only.

### Optional browser verification

Use a trusted Google Chrome installation in Applications. To enable browser checks, install Playwright in its own environment using a compatible Python, for example

~~~sh
python3.14 -m venv "$HOME/.local/share/continuum-code/browser-venv"
"$HOME/.local/share/continuum-code/browser-venv/bin/python" -m pip install 'playwright>=1.51,<2'
~~~

Check `/doctor` and run `/web index.html`. After approval the client checks a temporary copy with a fresh browser profile. It can retry up to three times within the authorization window of five minutes. Changes to the model, test scripts or page scope can require renewed approval. For a standalone new site the prompt may limit the check to the site. Use `/test` for the remaining Python suite.

Chrome checks missing resources, script errors, keyboard interaction and up to three enabled buttons or canvas input. Compatible games have additional checks for movement, collisions, scoring or restart. Unknown canvas behavior remains unverified. Multi-page, backend and remote-resource flows may need separate tests. A compatible local vision model can inspect a screenshot and measured text bounds. Functional checks continue when vision is unavailable.

Authorized repairs can change only the approved page files in the copy. Recover a failed creation with `/resume` and `/web path/index.html`. Review changes after the rerun before applying. A visual assessment alone cannot verify gameplay.

### Named agents, routines and skills · Agentes, rutinas y habilidades

Use a project profile. Replace `my-model` with the exact local model name. These commands are available in this development checkout. The README installer downloads the published version.

Usa un perfil de proyecto y sustituye `my-model` por el nombre exacto del modelo local. Estos comandos están en la rama de desarrollo. La línea del README descarga la versión publicada.

~~~text
/agents new luna tests pending studio my-model
/agents list
/agents edit luna review both ollama my-model
/agents use luna disk store.py
/skill add tutor
/skill show tutor
/skill tutor store.py
/away watch luna 3
/away
/diff store.py
/away cancel
/agents delete luna
~~~

- **Agents.** Choose `review` to find problems or `tests` to suggest cases. Choose `disk` for saved files, `pending` for proposals or `both` for either. Use `studio` for LM Studio or `ollama` for Ollama. Saving and each query require approval. No tools, writes or chat history. Names start with a lowercase letter and use up to 32 lowercase letters, digits, underscores or hyphens.
- **Agentes.** Elige `review` para buscar problemas o `tests` para proponer pruebas. Usa `disk` para archivos guardados, `pending` para propuestas y `both` para ambos. Elige `studio` para LM Studio u `ollama` para Ollama. Hay que aprobar el guardado y cada consulta. Sin herramientas, escritura ni historial. Usa hasta 32 minúsculas, números, guiones o guiones bajos. Empieza con una letra.
- **Skills.** Enter an instruction without secrets. Decide if it can propose edits under the current mode. Check the entire preview and approve installation separately. Enter cancels at the final question. Personal skills are shared across projects.
- **Habilidades.** Escribe una instrucción sin secretos. Elige si puede proponer cambios según el modo actual. Revisa la vista previa completa y aprueba la instalación por separado. Enter cancela en la última pregunta. Las habilidades personales se comparten entre proyectos.
- **Routines.** One routine per project and profile persists across sessions. Use an agent with `pending` or `both`. Only an explicit `/diff FILE` with a pending change triggers the offer. An approved attempt costs one of 1–10 calls even if it fails. Declining costs nothing. Cancel with `/away cancel`, or Ctrl+C during a run. Changing or deleting the agent cancels the routine.
- **Rutinas.** Se conserva una por proyecto y perfil entre sesiones. Elige un agente con `pending` o `both`. Solo `/diff ARCHIVO` con cambios pendientes ofrece la revisión. Cada intento aprobado consume una de las 1–10 consultas aunque falle. Rechazarlo no gasta nada. Usa `/away cancel` o Ctrl+C durante la ejecución. Cambiar o borrar el agente cancela la rutina.

### Local tours · Recorridos locales

Open `examples/tour` as your project. Use the optional Playwright environment described above and Chrome on macOS or Chromium at `/usr/bin/chromium` on Linux. Offline mode keeps the browser closed.

Abre `examples/tour` como proyecto. Usa el entorno opcional de Playwright indicado arriba y Chrome en macOS o Chromium en `/usr/bin/chromium` en Linux. El modo sin conexión mantiene el navegador cerrado.

~~~text
/web tour index.html | fill name Ada | click save | expect result Guardado
~~~

The sample fails on purpose. The button leaves “Pendiente” on screen. Use element IDs without #. List up to five local HTML paths without spaces after `tour`, starting with the first page. Separate up to ten steps with | and end with an exact visible text check. Only the listed pages and their directly linked local scripts and styles enter the copy. External sites and form submissions are blocked. Use sample text only. Check the files and steps before approving. The final JPEG stays in the private data directory and is never sent to a model.

El ejemplo falla a propósito. El botón deja “Pendiente” en pantalla. Usa identificadores sin #. Después de `tour`, indica hasta cinco rutas HTML locales sin espacios, empezando por la página inicial. Separa hasta diez pasos con | y termina comprobando el texto visible exacto. La copia solo incluye esas páginas, sus scripts y estilos locales enlazados directamente. Se bloquean sitios externos y envíos de formularios. Usa datos ficticios. Revisa archivos y pasos antes de autorizar. El JPEG final queda en la carpeta privada de datos y no se envía al modelo.

## Task models and limits

Use `/route` to list choices. Run `/route team`, `/route agents` or `/route parallel` and select a server and an available local chat model. A route lasts until project switch or exit. For example, `/route team reset` restores use of the current model. A team checkpoint requires the original model on resumption. Ordinary chat keeps its own selection. There is no cloud fallback.

In `/settings Agent`, choose global or project limits for calls per command, per-call output tokens, elapsed inference time and CLI peak resident memory. The defaults allow 20 calls and request at most 8,192 tokens each, subject to stricter role and provider limits. Set time or memory to zero to keep the normal tool and transport limits. Known multi-role plans must fit before requesting approval. A pair reserves two calls before either worker starts. Retries and screenshot analysis share the command budget.

`/resources` reports reservations, elapsed time from first reservation through command end and the CLI process peak. The time check applies before requests and bounds individual socket waits. It cannot interrupt an already running server job or impose a wall-clock limit on approval, testing or cleanup. Peak memory includes earlier work in that process and excludes other processes, model weights and GPU allocations. These controls do not cap provider charges.

`/activity` shows up to eight recent actions for this project in this process, including role progress and consent outcomes. “Returned” means the command returned control. Check the events and the actual verification result before applying. Use `/status` for recovery options, `/diff` for proposals and `/backups` for applied work.

## Local collaboration

~~~text
/team store.py | Multiply price by quantity. For 8 and 3 return 24.
/agents pending store.py | Check the zero quantity case.
/review store.py | What does total(8, 3) return?
~~~

The team plans, edits, designs examples and reviews the proposal. After separate authorization it runs existing tests before and after the change. Use `/team pair` for two files and `/team last` for the saved report. Suggested examples are data. Review them independently.

In `/settings Agent`, choose **Agent concurrency**. Auto allows two simultaneous workers for at least 16 GiB RAM and four logical CPUs. A memory pressure warning, missing RAM or CPU data, Low power, or Single mode queues the second job until the first exits. Both still use separate copies, one shared deadline and the same approval. Other review roles already run sequentially.

`/resources` shows the parent process CPU time, mean and maximum HTTP request latency (including failed requests), and the highest current GPU load reported by macOS across the system. GPU readings are on demand and can be unavailable. The command never attributes total GPU usage to a model.

Use `/parallel fileA | goalA | fileB | goalB` for two local edits. Each gets a single source file and a goal. The same file may be used twice for separate lines. Inspect the combined preview and verify behavior before applying.

Use `/agents run file` for two read-only roles on disk, `/agents pending file` for a proposal, or `/agents review file` and `/agents tests file` for individual roles. Append a goal after a vertical bar. Use `/agents last` or `/agents clear` to manage the in-memory report. The independent `/review` command excludes the recorded implementation model when available.

## Review changes in parts

`/pick` walks through a proposal piece by piece. Keep a part with Y, reject it with N or write a comment with C for the model to correct it. Run `/test` again afterwards, because a partial selection never counts as verified. After Python's built-in tests, `/diff` also lists new lines that no test reached.

## Commits and branches

`/commit` proposes the files and a message, shows the diff and waits for your confirmation. Files you had already staged, or other unsaved work, stay as they were. `/branch new NAME` starts a branch and `/branch copy NAME` opens a separate folder for a second task. PatchDawn never pushes, rewrites history, deletes branches or skips your Git hooks. A hook can run its own programs, and you see it before confirming.

## Tests in a container

If you have installed Apple's [container](https://github.com/apple/container) tool, `/container use IMAGE` runs this project's tests in a small Linux virtual machine without a network. Without a command it uses the built-in Python or Node runner. Otherwise add your own, such as `/container use my-image -- pytest -q`.

PatchDawn never installs the tool, starts its service or downloads images. Prepare them yourself with `container system start` and `container image pull`. The image must already hold the language and packages your tests need. An approval covers one exact image. If the container is not available, nothing runs. `/check` still uses the macOS sandbox. Each run adds a few seconds to start the machine. Checked with container 1.8.0 and `python:3.14-slim` on Apple silicon.

## Accessibility

Open `/settings Accessibility`.

- **Interface colors.** Light uses dark text on pale paper. World scenes need Dark.
- **Status colors.** Color-safe replaces red and green with orange and blue. Every status also has a word.
- **Screen reader text.** Prints plain lines without drawings or redraws. Auto turns it on when VoiceOver is running. It takes effect the next time you open `pd`.
- **Vim keys.** Esc enters normal mode in the message box and I returns to typing.
- **macOS alerts.** Tells you when a task of 10 seconds or more finishes or needs an answer while another app is in front. It never includes your content. macOS may ask you to allow notifications from Script Editor.

## Where each line came from

`/why FILE` groups the lines of a file by the change that wrote them. For each change it shows your message, the plan step and project decisions, the model, the tests that ran and how you approved it. `/why FILE:LINE` answers for one line. Lines you wrote yourself, or that another program wrote, are marked as such. `/replay` walks through a saved chat one step at a time. Both only read what is already on this computer. Nothing runs again.

## Understand a change

`/explain` explains the pending or last change of a file, one new line at a time. A line that is not part of the change is never explained as if it were. `/explain quiz` adds one optional question without a score. With `/hints on`, PatchDawn guides you and cannot propose edits in this project. The explanations come from your model and can be wrong.

## Leave plans running

1. Write plans with `/goal draft` or `/goal new`, and give every step its files.
2. Queue them with `/away add PLAN`.
3. Run `/away start 8 calls=200 battery=30`. You approve the list once. The queue pauses after 8 hours, 200 model calls or at 30% battery.
4. When you return, `/away` lists what finished, what stopped and why. `/away review` shows each diff and asks before writing anything.

Every step is tested in a copy and saved locally before the next one starts. After a shutdown, `/away start` goes on from the last saved step. If the project changed meanwhile, affected plans run again. On a Mac the queue prevents idle sleep. Closing the lid of a laptop still pauses it.

## Share work between computers

`/fleet share` hands queued jobs to several computers at once. Each one needs its own permission for named files or folders. See [scoped agent queues](fleet.md#several-computers).

## Use it inside an editor

`patchdawn acp` speaks the [Agent Client Protocol](https://agentclientprotocol.com). Add it to an editor that supports custom ACP agents, with the full path from `which patchdawn` as the command and `acp` as its argument. Every edit and test still asks in the editor. Direct and full access are not available there. The messages were checked against the official schema, but no editor has been tried yet.

## Run your own command after applying

`/hook add ruff format {files}` shows the exact command and asks before saving it. After you apply a change, it runs offline in a copy. If it changes something, you see the diff and decide. `/hook off N` pauses it.

## Linux

PatchDawn runs on Linux 5.12 or later with Python 3.12 through 3.15 and unprivileged user namespaces. Tests run in a private view of the system without a network, your home folder or other programs. If the system cannot provide that, PatchDawn says so and does not run them. The startup updater and `/finder` are for macOS. On Linux, update with `install.py`.

The test suite ran on Debian 13 and Alpine 3.25 on ARM in virtual machines. Neither had Git, Node or Rust, so the tests that need them were skipped. Other distributions, x86-64 and a physical Linux computer have not been tried.

## Skills and extensions

- Use skills in the open `SKILL.md` format from `.agents/skills`, `.claude/skills` or `.github/skills` in the project, or from the first two in your home folder. `/skills` lists them. The first `/skill NAME task` shows the instructions, every file and the tools requested, then asks for approval. Any change asks again. Add another file of the skill with `+FILE`, as in `/skill NAME +references/style.md task`.
- A skill cannot grant itself anything. Its edits always wait for your review, and direct or full access goes back to ask. The model never runs its scripts. `/skill run NAME scripts/file.py` shows the script and asks each time, then runs it offline in a temporary copy.

- Try `/skill review store.py`, `/skill tests`, `/skill explain` or `/skill fix description`. Use `/skill add name`, `/skill show name` and `/skill remove name` for personal instructions. They are shared across your local projects. Older personal skills that share an English built-in name appear under `personal:name`.
- Use `/plugin check [name]` to inspect installed API 1 snapshots, enablement and permissions without executing anything. Manifest changes during approval or a file or model switch invalidate the operation.
- Run `/plugin demo`, inspect `/plugin show quality`, then authorize `/plugin enable quality`. Use `/plugin run quality search file` to find TODO, FIXME or HACK. The translate command proposes replacing TODO: with TO DO: and review requests a local review. Use `/plugin disable quality` or `/plugin remove quality`. Choose [notes.json](../examples/plugins/notes.json) with `/plugin install` for a checklist example.
- `/mcp list` reports the negotiated protocol and tool permissions. The client accepts 2025-11-25, 2025-06-18 and 2025-03-26. Calls require explicit read-only annotations, a compatible object input schema and approval. Supported inputs include typed properties, required keys, scalar enums, nested objects and homogeneous arrays. Unsupported constraints block the tool. Results must be text. Malformed replies or catalog changes disconnect the server.
- Add an installed third-party server with `/mcp add NAME [--read FOLDER] [--write FOLDER] [--network] [--env NAME] -- COMMAND`. It starts with no access beyond what you list, and an update of its code asks again. Launchers that download code, such as npx and uvx, are refused. Use `/mcp servers`, `/mcp start NAME` and `/mcp remove NAME`.
- MCP is experimental. Use `/mcp demo`, `/mcp show symbols` and `/mcp file symbols store.py` to inspect a file. The save tool is intentionally blocked. Use `/mcp call name {}` for JSON arguments and `/mcp ask question` for a separate local query about the result. Use `/mcp disconnect` to forget it. Only use `/mcp connect` with a trusted standalone Python server.

## Troubleshooting and maintenance

Run `/doctor` if anything fails. It says what to do. Check the server, port, loaded model and structured JSON support. Use `/setup` to switch to a working local model. A short context window may require a smaller change or `/compact`. `/doctor details` compares the context your server loaded with what the model allows. `/resources` separates the time a model spends reading the prompt from the time it spends writing.

If a proposed edit does not match your file, PatchDawn repairs only clear slips: lost indentation, joined blank lines or `./` before a path. It never chooses between two possible places. Python and JSON that stop being valid are sent back to the model with the reason, within your attempt limit.

External providers require explicit selection, a credential and confirmation before sending. Supported environment variables are `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` and `OPENROUTER_API_KEY`. For a compatible service use a full HTTPS chat endpoint in `CONTINUUM_API_URL` and a key in `CONTINUUM_API_KEY`. Review cost and destination before accepting.

Close existing sessions and back up your projects and `~/.local/share/continuum-code/` before updating. Run `python3 -I install.py` from the new folder. Verify it with `python3 -I install.py --check` using the same Python interpreter. To return to the version you had before, run `patchdawn rollback`. To remove the command, run `python3 -I install.py --remove`. All of them preserve sessions and backups. Series 10 keeps [these promises about commands and data](compatibility.md).

[Changes](../CHANGELOG.md) · [Roadmap](../ROADMAP.md) · [Contributing](../CONTRIBUTING.md)

## Development layout

See [the source layout and compatibility checks](architecture.md). Run the CLI from the checkout with `python3 continuum.py` or `python3 -m continuum_code`. The installed command is `patchdawn`.

### AI Profiles

At the project picker press **C** then Enter to chat without opening a folder, or **P** to choose a profile. Normal project selection keeps **Balanced**, the original coding and conversation behavior. **Developer** asks the model to stay on software topics. **Companion** starts a separate conversation without scanning a project or running project tools. A coding profile still requires a project and its usual permissions.

Use `/profile new` to choose a name, base profile and instructions. For example, choose Companion and enter “Teach me physics in Spanish. Ask one question at a time.” Use `/profile show` to review and `/profile edit` to rename or update custom instructions. Choose a local model with `/model` or `/provider`, then `/profile model` to remember it or `/profile reset` to use the default. Instructions are stored locally in profiles.json and become part of the model prompt. Keep secrets out of them. External requests still need approval.

Switch with `/profile Companion`, `/profile Developer` or a custom name. Switching starts a fresh session and clears elevated permissions. Save pending changes with `/pause` first. Use `/chats` or `/resume` after switching back. Each profile keeps its own history. Balanced retains your previous project chats.

### Everyday shortcuts

- In the interactive editor, **Ctrl+J** inserts a line break in a message (shown as ↵). **Return** sends it. Slash commands stay on one line.
- With a local project profile, mention `@src/app.py`, `@src/app.py#40-80` or `@"file name.py"` to select the source excerpts for this turn. Only existing, visible snapshot entries qualify. The selection does not erase earlier chat context, approved project rules or decisions.
- `/btw question` asks a one-off question without sending files or history. The answer is visible for this session and is not saved to the conversation. `/copy` copies the last saved answer to the macOS clipboard.
- `/profile learn` lets you type and approve a single preference, such as “Give one example first”. Use `/profile show` to inspect it or `/profile forget` to clear it. Nothing is learned from chats automatically.
- `/privacy` shows local model listeners and configured model destinations without contacting them. A listening address is not a test of network reachability. `/doctor` also warns if another computer could use your AI.
- `/eval compare ID ID` breaks down the current suite by task category and flags losses even when the overall score stays the same.

## Choose your view

Open **Settings → General → View** or type `/settings View` (`/settings Vista` in Spanish). Press Enter to cancel, or choose a number.

1. **Beginner** starts with chat, setup, study and a guide to reviewing changes.
2. **Development** puts project navigation, changes, tests and queued work first. The Developer AI profile remains a separate choice in `/profile`.
3. **Advanced** puts agents, nodes, model selection, permissions and diagnostics first.
4. **Original view** restores the previous layout and deletes the view preference.

The choice changes welcome suggestions and message hints. It never enables tools, switches models or changes approvals. `/help all` lists the commands available to the current AI profile. For example, a Companion chat still has no project commands. The private `experience` file lives beside `language` and stays out of settings exports. Upgrading does not create it.

## Chat recovery

Summaries prioritize the three latest eligible requests and the most recent explicit instruction, correction and decision. PatchDawn recognizes common English and Spanish phrases, including “I meant”, “corrijo” and “decidimos”. Up to six original requests can be selected, with duplicates removed. When space permits, their wording and line breaks survive compaction and restart. Control characters and suspected secrets are filtered. Oversized messages remain in local history.

Local models can recover missing originals from the same chat, followed by up to three relevant extracts. Matches use shared words of four or more characters, with recent messages winning ties. Preview keyword matches with `/memory recover KEYWORDS`. The final prompt depends on available space, the chat profile and whether the summary itself will be sent. A request already present in a visible summary is skipped. The recovery allowance is at most 1,024 estimated tokens, one quarter of usable model capacity and the space remaining after active history.

These extracts never authorize actions. Tool results, assistant answers, excluded messages and slash commands are ineligible. The recovery step runs locally without embeddings and without a separate index. It does not attach recovered extracts to external model requests. `/memory off` pauses recovery as well as the project decision index. New requests logged by this version during the pause remain in the conversation and are skipped by future automatic recovery. Normal active history and summaries still apply. Use `/memory recall` for decisions across chats within the project.

Try `/context summary`, inspect `/memory omitted` and use `/history 7` to check the original. A search can miss synonyms or return an obsolete instruction. Pin critical requirements explicitly with `/memory pin 7` or undo the latest summary with `/compact undo`.

## Horizons controls

When the terminal reports focus changes, PatchDawn freezes the animated background while another window is active. Text and ongoing model work can continue. Switching back resumes the scene, including transitions and world rotation. Terminal multiplexers may need focus reporting enabled. The screen reader path remains text only.

The optional `--native` installation uses Rust to paint particles, lighting and geometry in the twelve Horizons worlds. The renderer skips covered cells during color conversion, reuses unchanged pixels or rows, and restores the background as menus close. Simulations can still advance under an overlay. Python remains available without the compiled library.

In the terminal, open `/settings Appearance`. World rotation is in seconds. Set it to zero to stay on one world. Opening animation, Live metrics, Weather, Color strength and the RGB channels are separate options. The color mix applies to gallery scenes and weather applies to the outdoor scenes that support it. Scene Time follows the local clock or holds a fixed hour. Reduced motion, remote sessions and Low power suppress transitions and automatic rotation. The CPU measurement covers the PatchDawn process. Linux shows current resident memory and macOS shows peak memory. Model counters depend on the provider returning timing and token data.

Use `patchdawn --desktop` to choose a folder, or supply its path as an argument. This experimental client uses Tk and follows the language saved with `/language`. On macOS, install Python with Tk from python.org if needed. Check it with `python3 -m tkinter`. Start Ollama or the LM Studio local server, select the provider and click **Refresh**. Select a file to inspect the current proposal, use **Resume** for the latest chat, or **Pin request** to toggle the newest eligible request. Review added and removed lines before **Apply**. The desktop does not run project tests. The terminal can resume the saved chat and run tests in isolation.
