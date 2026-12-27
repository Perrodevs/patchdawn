# PatchDawn changes

## Unreleased · Horizons and chat recovery (local)

- Keep the start and end of long requests in summaries. Recover matching requests from earlier in the same chat for local models. Prioritize original instructions, corrections and decisions within the context budget. Inspect matches with `/memory recover`. Excluding a request also invalidates earlier summaries that may quote it.
- Reuse symbol matches and Python map data for unchanged files. Recheck dependencies when files appear or disappear.
- Add twelve terminal worlds, project themes, color and weather controls, scene rotation, an opening transition, CPU-aware detail and a smaller memory footprint. The optional Rust helper draws particles, lights and geometry with reusable buffers. Covered and unchanged cells need less work. Compatible terminals pause the background on focus loss.
- Refresh the terminal picker. Show process and model statistics and progress for paired agents. Open the experimental desktop client with `--desktop` for a project tree, local chat with Ollama or LM Studio, session recovery and numbered diffs in English or Spanish.

## 12.6.0 · Local reviews and browser tours (local)

- Save your own reviewers with /agents new. Each one uses a local model and reads only saved files or proposals, as you allow.
- Get a review offer after /diff FILE with /away watch. It asks each time, stops at your limit and ends with `/away cancel`.
- Try the forms of a local page with /web tour. It fills, clicks and checks the text on pages you approve, and keeps a private screenshot.
- Preview a personal skill in full and confirm its installation separately from edit permissions.
- Install the published build with one command pinned to its SHA-256.

## 12.5.1 · Python 3.12 and Intel programs

- Fix programs left open on a Mac with Python 3.12. It happened when a run finished at once. That Python lacks a system call that the check needs, so PatchDawn asks macOS itself.
- Fix tests that use an Intel Python or Node on an Apple silicon Mac.
- Fix the Rust helper for an Intel Python on an Apple silicon Mac.

## 12.5.0 · Results you can trust (local)

- `/proof` shows what changed, what was tested and what is left. It also keeps what you asked and what you allowed. Compare it with your files or save it as Markdown or JSON.
- `/timeline` and `/restore` take your files back to any moment. See how they were, compare moments, save named points and return everything, one file or some parts. “Restore the page” and “restaura la página” work too.
- Menus, messages and errors speak Spanish. Set it in `/language`, or from **Settings → General → Language**. The choice is private and separate from settings, chats and model instructions. Saved copies of receipts, technical names and instructions for the model stay in English.
- PatchDawn says what is on disk after each request, and names any file you asked for that is still missing.
- If the AI says it did something and nothing changed, PatchDawn tells you.
- “Undo that” and “deshaz eso” reverse the whole last operation without the AI. `/redo` brings it back.
- A return is all or nothing, even if the program closes halfway. It asks before replacing what you changed yourself, and says it is done only after checking the disk.
- If the AI says it restored a file and it did not, PatchDawn tells you and offers the saved version.
- “I liked the old version” shows the saved one first. Say no and the AI reads your message.
- A change is called verified only when tests that already existed ran its new lines.
- If the AI says it tested, made, changed, deleted or installed something and it did not happen, PatchDawn tells you.
- `/router auto` chooses with what each model really did on your computer and says why. It no longer loads another model when the difference can be chance.
- After a failed request, PatchDawn can name an installed model that did clearly better. It never changes it by itself.
- Git commands say that Git is not installed, instead of blaming your project.
- PatchDawn stops a program only with proof that the run started it. macOS itself refuses the signal if the number belongs to another program by then. On a Mac that cannot check that, it stops only the program that it started itself.
- Moving, deleting, `/undo` and `/redo` change every file or none, also if you edit one meanwhile or the program closes halfway. A file keeps its permissions.
- A file that you save in the very moment that PatchDawn changes it is kept. If two versions meet, the other one stays next to it, ending in `.kept`.
- After a sudden close, PatchDawn only takes away files that it wrote down as its own, never one that just looks the same.
- When a request changes nothing, PatchDawn says so whatever the AI answers.
- A file in another folder, or a new test file without tests, no longer counts as done.
- “Do not delete it” never offers to delete it, even if the AI talks about deleting.
- Questions such as “What would happen if I deleted it?” never offer to delete.
- Fix `/rewind` when a file was made and deleted in between.
- `/run`, `/move` and `/delete` work with your files after your yes. You can also ask in plain words.
- Ask for tests and the AI can write new ones. The tests you already have stay protected.
- “Run the tests” runs them. It no longer offers `/doctor`.
- A proposal is called a proposal until you accept it.
- Fix a request that stopped when the AI also tried to change a protected test. It tries again without it.
- Fix `/doctor` when its trial closes just as it is being stopped.
- Choose which commands appear first in /settings View. The original layout remains the default.
- The new install script verifies the release before opening it.
- Try a first reply before you save a local model.
- Removing the command keeps chats unless you ask to erase them.
- If a file changes during data removal, inspect the private folder shown in the warning.
- Fix rollback for new command folders created with a shared group mask.
- Check approved machines with `/fleet heartbeat`, see recent activity with `/fleet log` and cancel a running shared job from a second terminal.
- Queue up to 50 jobs with a Mesh grant. Idle machines share work within your call limits. Each job can move once to another permitted machine during a run.
- Fleet requires HTTPS or numeric loopback. A changed registration cannot inherit access.
- `/fleet allow` alone renews every permission that expired after one question. `/fleet machines` and `/doctor` name the computers that no longer receive jobs and say what to do.
- Late, empty and invalid responses cannot finish a job. Remote cancellation needs [operator support](docs/node-agent.md#optional-cancellation).
- Add 42 bilingual functional checks with per-turn disk evidence, private results and an isolated OpenCode editing pilot.
- PatchDawn installs even if others can write to its command folder, and says that `patchdawn rollback` will not work there. A link to a private folder of yours is fine.
- Each shared job gets the time you gave to its machine. A blocked job no longer makes the others wait.
- The first trial of a model asks it to answer without a long silent reasoning.

## 12.4.0 · Doctor mode and plain words

- Doctor mode checks that everything works and says what to do.
- Find it first in `/settings`, or type `/doctor`. Nothing of yours changes.
- Settings and commands are explained without technical terms.
- It tries the commands in a separate copy with invented data, without internet. It asks before checking the internet.
- `/doctor auto on` makes a short check each time you open PatchDawn.
- `/doctor details` keeps the technical report. `/doctor` and `/fit` now work in a chat without a project.
- `/status` says in words who writes to your files. Settings hide what the current profile cannot use.
- Settings pages have simpler names. The old names still open them.

## 12.3.0 · Say what you want (local)

- Write what you want and PatchDawn offers the function that does it.
- It asks before it opens anything. A no sends your message to the AI.
- A command without its word now asks for it.
- `/study`, `/goal`, `/away`, `/eval`, `/hook` and `/export` end with numbered next steps.
- The start menu says what each choice is for. Chat, study and research come first.
- An empty library or study offers to choose a document right there.
- An incomplete command shows a short list of what you can type instead of a line of syntax.
- `/backups`, `/discard` and `/plan` no longer stay silent.

## 12.2.0 · Easier research (local)

- Basic questions now get an answer. The model points to a sentence and the program copies it, so a badly copied quote no longer loses the answer.
- Ask in your own words with “search the web for…” or “busca en internet…”. It still asks before it searches.
- Type `/research` alone and it asks what you want to know.
- The answer comes first, with a short note on how far to trust it. `/research open N` keeps every quote and rating.
- Without a clear answer, you see the closest sentences of the sources instead of nothing.
- The search permission is shorter and still shows the exact words and sites.
- If a service asks for a pause, it says so. Wikipedia is asked half as often.
- Answers from `/library ask` use the same check of each sentence.

## 12.1.1 · Fairer contradictions (local)

- A statement is contradicted only if one of its sources is not weak. Before, two weak pages were enough.
- With your own SearXNG server, the permission now says that it passes your words to its search engines.

## 12.1.0 · Research Engine (local)

- Research in many places with `/research quick` or `deep`. It chooses among documentation, papers, code, forums, Wikipedia and web search.
- Check a statement with `/research verify`. It shows who supports it, who denies it, or that the evidence is not enough.
- Checked facts need independent sources with real quotes. Opinions, hypotheses, weak sources and disagreements are kept apart.
- Add your own SearXNG server or forum with `/research sources`. You still approve the exact words and sites of every search.
- Make study cards from what a research could support with `/study research`.
- Repeated searches use a local copy for 7 days, and every run has a limit of requests.
- Hidden text and orders to the AI in web pages are removed. A page that has them is rated low.

## 12.0.0 · Study and research (local)

- Study your own documents with `/study`. It makes cards with a real quote, gives hints and brings each card back when it is time.
- Take an exam with `/study exam`. You can pause it, close the program and continue later. What you miss goes back to review.
- Compare sources with `/research`. It shows where they disagree, what is missing and a checked quote for each statement.
- Research starts with your library. The web is used only if you accept the exact words and addresses it shows you first.

## 11.5.0 · Library (local)

- Ask your own documents with `/library`. It reads PDF, Word, slides, Markdown, text, saved web pages and transcripts on your computer.
- Every answer shows quotes that really are in the document. Statements without one are left out, and it says when your documents do not answer.
- Open any quote in its place with `/library cite`. Choose which documents to use and erase one with its index.
- Questions in Spanish find texts in English, and the other way around.

## 11.0.0 · Adaptive (local)

- See how fast and how good each model is on your computer with `/tune`. Every line says if it was measured, estimated or still has no data.
- Answer two questions and get a suggested model with `/tune setup`. It explains why and changes nothing until you confirm.
- Turn a proven fix into your own test with `/eval case add`. Then try other models with it. Your cases never mix with the 30 fixed tasks.
- Compare two models side by side with `/tune compare`. It warns when conditions differ or the difference can be chance.
- Erased facts and cases are overwritten in the local database instead of only being marked as free.

## 10.3.0 · What it knows and what it reads (local)

- Keep something about you for future chats with `/remember`. Nothing is saved unless you type it. Edit it, forget it or share it between profiles. Only a local model receives it.
- See each part of the next message with `/context`. Read its exact text, pin a message or leave it out. The chat keeps everything.
- See what a change can reach with `/map impact`. `/map` shows folders, links, starting points, routes and loops. Guesses are marked and excluded files never appear.
- Fix pinned messages and summaries that did not reach the model in Companion after `/compact`.
- Fix the same loss of pinned messages when a Balanced chat is only conversation.

## 10.2.0 · Your chat library and verified fixes (local)

- Keep favorite chats at hand and archive the rest without deleting them. Use `/favorite` and `/archive`, or Ctrl+F and Ctrl+A inside `/chats`. Repeat to undo.
- Try another idea in a copy of the chat with `/fork`. The original stays the same. `/fork 4` keeps messages 1 to 4 and the reply that follows.
- See which Python test failed before a change and passed after it. With your permission, `/test` compares the original and the proposal in separate restricted copies. A suite that already passed cannot demonstrate a fix.
- Find chats by date, model or project. Press Ctrl+T or Ctrl+L inside `/chats`, or type `/sessions week`, `/sessions model qwen` or `/sessions projects`.
- Chats remember the model behind each message from this version on. The name stays on this computer and is not added to what the model reads.
- Archived chats leave the list, the search and `/resume`. Pending changes always appear in their own list.
- Follow each retry in `/eval show`. See when a change applied but gave the wrong result and when an edit could not be applied.
- Local models get different retry guidance for failing tests and rejected edits.

## 10.1.0 · Say what you want (local)

- Say it in your own words in `/help`, in English or Spanish. Try `/help find a chat` or `/help cambiar el fondo`. The menu shows up to three actions, what each one does and an example.
- Type `/help buscar chat de pizza` and get `/chats pizza`. Enter fills in the suggestion and a second Enter runs it. No model is called.
- See the active profile and project while you look for a chat. If nothing matches, clear the search or choose another profile on purpose. Profiles never mix.
- Open a chat without a name and PatchDawn points to `/rename`.
- Search saved chats with less work. Messages without your words are skipped early, and the results stay the same.

## 10.0.0 · Compatibility and rollback (local)

- Return to the version you had before with `patchdawn rollback`, even if the new one cannot start. Run it again to undo.
- Print the installed version with `patchdawn --version`.
- Use `CONTINUUM_HOME` even when the account has no home folder.
- Keep commands, settings and saved data compatible throughout series 10. Tests fail if an entry of [the promise](docs/compatibility.md) disappears.

## 9.3.0 · Black box (local)

- See the message, plan step, decisions, model, tests and approval behind every line with `/why FILE[:LINE]`. Manual edits, undo and rewind keep the right origin.
- Replay a saved chat step by step with `/replay`. Nothing runs again.

## 9.2.0 · Several computers (local)

- Share queued `/fleet` jobs between computers with `/fleet share`. Each one needs permission for named files, also when a file reaches it through an earlier report.
- A computer that disconnects returns its job to the queue for another one. No job is lost or saved twice.
- List what each computer received with `/fleet data`.

## 9.1.0 · Unattended plans (local)

- Queue plans with `/away` and limit hours, model calls and battery. Review everything in one place when you return. Nothing is applied before that.
- Finished steps survive a shutdown.

## 9.0.0 · Learn (local)

- Explain a change line by line with `/explain`, with an optional question and no score.
- Get hints instead of edits with `/hints on`.

## 8.3.0 · Linux (local)

- Run on Linux with the same permissions. Tests use kernel namespaces and a system call filter. Without them, tests do not run.

## 8.2.0 · MCP servers and hooks (local)

- Add installed third-party MCP servers with only the files, network and variables you list. Changed code asks again.
- Run your own command after applying a change with `/hook`. It works in an offline copy and shows its diff.

## 8.1.0 · Editors (local)

- Work from an editor with `patchdawn acp`, the Agent Client Protocol. Edits and tests keep asking for permission.

## 8.0.0 · Open skills (local)

- Use `SKILL.md` skills written for other tools, from the project or your home folder. `/skills` lists them and `/skill show NAME` displays everything inside.
- Approve one exact version. Any change to any file asks for another review.
- Keep control of what a skill does. Requested tools are displayed and never granted, edits wait for review, and links, hidden characters and oversized folders are refused.
- Run an included script only with `/skill run`, after a separate confirmation, offline and in a temporary copy.

## 7.3.0 · Accessibility (local)

- Choose light colors, color-safe status colors, screen reader text, Vim keys and macOS alerts under `/settings Accessibility`.
- Follow VoiceOver automatically with plain lines, without drawings or redrawn text.

## 7.2.0 · Git with permission (local)

- Commit chosen files with `/commit` after reviewing the diff and message. Other staged or unsaved work stays as it was, and your hooks always run.
- Create branches with `/branch new`, one for a saved plan with `/branch goal`, or a separate working folder with `/branch copy`. Nothing is pushed, rewritten or deleted.

## 7.1.0 · Review in parts (local)

- Keep, reject or comment on each part of a proposal with `/pick`. A partial selection must be tested again before it counts as verified.
- See in `/diff` which suites passed and which new Python lines no test reached.

## 7.0.0 · Optional container (local)

- Run a project's tests in Apple's `container` tool with `/container use IMAGE`, without a network and with a read-only system. PatchDawn never installs it, downloads images or falls back to another method.
- Delete the machine after every run, even if PatchDawn is killed or its window closes. Checked with `container` 1.8.0.

## 6.5.1 · Find chats and commands

- Start with `/help` for common actions, `/help chats` for a walkthrough or `/help all` for the commands available in this profile.
- Find commands with English or Spanish keywords. Try `/tema`, `/modelo` or `/nombre`. The menu shows what Enter will do. Exact names like `/skill` and `/plugin` take priority over their plural forms.
- Type `/chats` and search saved chats by title or words you wrote, even without accents. Check the profile and project at the top of the picker and the active chat in the footer.
- Run `/history` in an empty chat to see recent conversations or how to start. In an open chat, try `/history 1` for the first message.
- Enter `/rename` or `/history search` without arguments for a prompt. A blank answer cancels.

## 6.5.0 · AI Profiles and local model recovery

- Read a short letter with release highlights at every startup. It fits above the project choices and shrinks when space is tight.
- Chat without opening a project with C, or choose Balanced, Developer, Companion and custom profiles with P or `/profile`. Each profile has separate chats, optional model selection and a preference you explicitly save.
- Preview and adjust the wordmark with `/settings Banner`. Project and mode menus redraw during window changes.
- Use Ctrl+J, @file mentions, `/btw` and `/copy`. Check model destinations with `/privacy` and compare evaluation scores by task category.
- Ask once more when a local model sends a reply that is cut off or is not valid JSON, instead of ending the task.
- Tell the model when it repeats a change that already failed, so the next attempt tries something else.
- Compare the whole copied fragment to find the right lines after a failed edit, and say when the change may already be in the file.
- Send the first and the last part of a long test or compiler log. The first error is no longer lost.
- Turn off reasoning in Ollama, as in LM Studio, so it does not use up the reply limit.

## 6.4.0 · Startup updates (local)

- Check for a newer stable GitHub release before project selection. Confirm once to download, verify, replace the installed command and restart. Skip the check in offline mode or with `PATCHDAWN_NO_UPDATE=1`.
- Measure consistency with `/eval run [MODEL] --repeat N`, from 1 to 5 runs. The summary shows the score range and the tasks that pass only some of the time. Nothing is saved unless every run finishes.
- Discard keys typed before an approval question appears, so an early `y` never answers it. This covers the full screen and line interfaces.
- Keep line breaks, tabs and indentation when you paste text into a message. The draft shows each break as `↵`. Pasted commands still take a single line.
- Say how many characters were left out when a draft reaches its 32,000 character limit.
- Wrap chat text at word boundaries and keep the indentation of code and diffs.
- Reply in the language you write in. Greetings and requests to leave the project aside skip project files, rules and decisions for that turn. A message that also asks for work keeps the normal path, and so does any message that is not clearly conversation.

## 6.3.0 · 16 new worlds (local)

- Choose Incursion, Saturn, Pulsar, Galaxy Collision, Pillars of Creation, Aurora, Deep Ocean, Firefly Forest, Neon City, Retro Sunset, Japanese Garden, Night Train, Code Rain, Living Network, Floating Islands or Pixel Aquarium with `/theme`.
- Watch worlds respond to real work. A finished task lights a star in Pillars of Creation, and Living Network shows whether the model reads, writes or runs tests.
- Set Scene Time and Scene Season under Appearance, or let them follow your clock.
- Type only the start of a name, such as `/theme neon`.

## 6.2.2 · Terminal animation pacing (local)

- Compare visible colors and glyphs before writing landscape cells. Preserve full precision inside each world.
- Smooth adaptive frame timing across large color changes. Include terminal write time and keep the existing low-power and SSH limits.
- Follow frame deadlines during tool runs and approvals. Restore still backgrounds when leaving a modal.

## 6.2.1 · Chat permissions and retry scope (local)

- Choose Ask for approval, Approve for me or Full access within the project using `/permissions`. Elevated access ends with the chat.
- Preview and approve additional files separately when a check triggers a repair. Declining preserves the earlier proposal and leaves the files on disk unchanged.

## 6.2.0 · Diagnostics and offline mode (local)

- Review type and lint errors with installed Ruff, TypeScript and Cargo tools. See new findings alongside proposals and request a correction with `/check fix`.
- Show when a proposed comment suppresses a finding. Ask again when approved tools or their configuration change.
- Enable `/offline on` across PatchDawn windows. Check the result with `/offline` or `/doctor`. Local model servers remain independent programs.
- Projects with `node_modules/.tmp` need a fresh `/test setup` to account for tool caches.

## 6.1.0 · Local rewind

- List saved turns with their recorded times and files. Review a proposed rewind before confirming it.
- Restore the earlier conversation in a separate chat, reverse its recorded writes, or do both. Keep unrelated manual edits, original conversations and project memory.
- Recover interrupted operations through a private SQLite journal. Run `python3 -B -m tools.rewind_soak` for 20 forced exits across rewind and undo on disposable files.

## 6.0.0 · PatchDawn and tests with installed packages (local)

- Rename Continuum Code to PatchDawn in the terminal, help, model instructions and macOS package.
- Launch with `patchdawn` or the short command `pd` when available. Upgrading a recognized Continuum Code installation keeps `continuum` as a shortcut to the same executable.
- Reuse existing conversations, memories, preferences, project exclusions and backups in place.
- Approve one test command per project with `/test setup`. It uses the packages you already installed for Node, Python or Rust and runs offline in a temporary copy. PatchDawn installs nothing.
- Ask again when the command, the program, a lockfile or the installed packages change. `/test show` reviews the approval and `/test forget` removes it.
- Fail a proposal when fewer tests pass than before, and stop `/goal auto` when a step changes how tests run.
- Stop tests and local MCP tools from reading the arguments and environment variables of your other open programs. Earlier versions allowed it to native code.

## 5.4.0 · Rules for each folder (local)

- Apply nested `AGENTS.md` files from the project root to the file in question, after you review each new or changed one. `/rules` shows what applies.
- Keep files out of requests with `.agentignore`.

## 5.3.0 · Faster replies (local)

- Send the text that never changes first, so LM Studio and Ollama can reuse the work of the previous message.
- Show whether the model is reading or writing. `/resources` adds the time of each part.
- Compare the loaded context with what the model allows in `/doctor`.
- Keep more of a chat in the summary when the model has a larger window. Old wishes found in a chat no longer block it, and pinned ones always stay.

## 5.2.0 · Reliable edits (local)

- Repair lost indentation, joined blank lines and unchanged parts when only one place can match. Explain every other mistake to the model with the current lines.
- Return Python or JSON that stops being valid to the model with the reason, before you see it.
- Treat an endless loop or endless output in a test as a failed check that can be corrected.
- Show every step in the `/goal auto` review and not only the final result.
- Quote whole lines in the project excerpts and say which lines are missing.
- Stop hiding files and blocking edits because of ordinary code such as `token = peek()` or `self.token = token`. Text literals and bare words after a password or token name still count as credentials.
- Let a local model vary its answer on a retry, so it does not repeat the same mistake.

## 5.1.0 · Measure local models (local)

- Find models that fit this Mac with `/fit`. It reads the chip, memory and free disk, prefers results from `/eval` over estimates and never downloads anything.

- Compare local models on your Mac with `/eval run`. It solves 30 short Python tasks in memory, checks them in the restricted copy and reports passes, time, calls and the kind of each failure.
- Review a run with `/eval show` and two runs with `/eval compare ID ID`. Continuum says when a difference can be chance.
- See measured results and an estimated memory size next to each model in `/setup`.

## 5.0.0 · Real project trials (local)

- Exercise denial, interruption, bounded automatic runs, rollback and exports with a local model on copies of real Python and Rust code. See EVALUATION.md for results and limits.
- Keep built-in templates away from test files, which the model cannot edit.

A second Mac, a physical Linux node, PS4 Slim, connections between machines and third-party MCP servers remain unverified.

## 4.5.0 · Longer recovery checks (local)

- Kill real sessions at random moments and check the project, journal and next session with `python3 -m tools.soak --minutes 10`.
- Remove the hidden `.continuum-` copy left in a project when a process died while writing. Files with other names or contents are kept.

## 4.4.0 · Offline help and narrow terminals (local)

- Read seven short guides without a connection using `/help topics` and `/help start`. They cover goals, workspaces, recovery, privacy, extensions and accessibility.
- Wrap the command list to the terminal width and keep the settings question on one line at 40 columns.

## 4.3.0 · Review exports (local)

- Save one chosen plan or the pending changes as a private Markdown file with `/export goal ID` or `/export diff [file]`. Read the exact content before confirming. Nothing is sent.
- Leave out chats, memory and task details. Refuse the whole export when it contains possible credentials, excluded files or absolute paths.

## 4.2.0 · Bounded automatic runs (local)

- Run the remaining steps of an accepted plan with `/goal auto ID [MINUTES]`. It uses the selected local model, keeps every change in memory and runs tests in the restricted copy.
- Require explicit files in every step. Stop at the time or call limit, a failed check, a file outside the plan, a browser check, a new test runner or a changed decision. Ctrl+C discards the run.
- Review one combined diff before anything is written. Verified steps keep separate tasks, evidence and rollback.

## 4.1.0 · Reusable plans (local)

- Start from a built-in implementation, research or verification outline with `/goal template use NAME OBJECTIVE`. It only creates a draft.
- Save your own plan with `/goal template save ID NAME`. Templates are available in all projects and never include file paths. Review, replace or delete them with confirmation.
- Adjust the steps, files and dependencies of a draft with `/goal edit ID` before accepting it.

## 4.0.1 · Goal recovery (local)

- Retry a discarded, cancelled or rolled back step with `/goal retry ID STEP`. Leftover writes and saved proposals must be resolved first. Earlier attempts stay in `/tasks` and keep counting toward the limit.
- Change the call limit of an active plan with `/goal budget ID CALLS` after confirmation, never below the calls already used.

## 4.0.0 · Verified multi-project changes (local)

- Review files, dependencies, permissions, saved checks and partial writes with `/workspace check ID`. Require matching test evidence with `/workspace apply-verified ID` and recheck after approvals.
- End the process when its window closes, including during a running task. Since 3.13.4 it kept running and used a full CPU core.
- Verify a dependent goal step applied before its tests passed. Explain how to continue when a step was discarded, rolled back or the call budget ran out. Name and search chats created by `/goal`.
- Remove session folders left empty or half copied by an interrupted start.
- Keep scoped memory local to the selected project. Keep goal proposals in their original workflow. Preserve ordinary apply, recovery and rollback for existing workspace plans.

## 3.15.0 · Project decision history (local)

- Track decision changes, scoped values, sources and confirmation history. Retire a decision without losing its origin. Forget a decision and its indexed predecessors while preserving original chats.
- Skip messages from the period when project memory was disabled. Keep ambiguous choices out of automatic recall and prompt before retiring a choice from a user statement.
- Warn about conflicts in plans. Stop pending steps if relevant decisions change. Link verified steps to current decisions with confirmation and clear links on undo.

## 3.14.0 · Guided execution (local)

- Draft a plan with a local model, set its budget and run one approved step at a time. Record linked tasks, check dependencies, constrain proposed edits and preserve the existing verification and rollback flow.

## 3.13.4 · Session lifetime (local)

- Keep installed code outside the system temporary directory. Protect running sessions with individual locks, handle terminal hangups and reclaim abandoned snapshots on the next launch.

## 3.13.3 · Architecture cleanup (unreleased)

- Pin the launcher and verified Rust helper for the lifetime of each terminal session. Protect older clients with a busy-store check before updating or removing the launcher.

- Move runtime modules into the continuum_code package and preserve the interactive continuum command. Keep the existing session schema, preferences, worlds and native tokenizer.
- Separate unit, integration and acceptance checks. Keep optional developer tools outside the installer. Document module-based commands and update CI discovery.
- Verify package membership, isolated imports, source launches and legacy native library detection.

## Unreleased · Add the WR 124 Stellar Genesis world

- Add WR 124 — Stellar Genesis, a procedural Wolf-Rayet star inside a volumetric nebula drawn with Braille points and terminal colors. Gas, dust, wind and waves of light follow model, tool, approval, success and error events.
- Choose it from CONTINUUM WORLDS or with `/theme WR 124`. Add 26 rows under Appearance / Stellar Genesis for quality, camera, gas, wind, stars, light and characters. TON 618 stays the default.
- Save preferences in format 7 only when this theme or one of its options is set. Formats 1 to 6 still load. Versions that predate format 7 leave the file untouched and use defaults.

## Unreleased · Milky Way — Galactic Panorama

- Select `/theme Milky Way` for a procedural view from inside the galaxy. The sky dims in free conversation space and responds to live agent events.
- Add four camera modes and 20 controls in Appearance → Milky Way. Five controls are shared with the other worlds. The offline installer includes the new star and dust generators.
- Use settings format 6 for Milky Way or its overrides. Earlier preferences still load. TON 618 remains the default.

## Unreleased · Add Winter Wonderland and a world selector

- Add Winter Wonderland, a procedural terminal landscape with a log cabin, pine forest, lake and mountains. Light follows the local clock, an accelerated cycle or a fixed hour. Weather, snow, smoke, clouds, lamps and reflections are simulated locally.
- Open CONTINUUM WORLDS with /theme and preview each world before saving it. Add 18 options under Appearance / Winter Wonderland. TON 618 stays the default and keeps its own rendering path.
- Save preferences in format 5 only when a winter option or theme is set. Older formats still load. Versions that predate this format leave the file untouched and use defaults.

## In development · Project plans

- Save, inspect, accept and cancel user-written plans with `/goal`. Validate dependencies, paths and sensitive text before writing. The original preview saved plans only. See 3.14.0 for execution.

## 3.13.2 · Bound URL scanning and preserve ordinary marker text

- Scan URL candidates once, including long credentials. Track masked snapshot contents separately from literal [REDACTED] text so unrelated edits and indexing remain available. Continue rejecting the marker in replacement snippets.

## 3.13.1 · Keep ambiguous code private and prevent accidental memory conflicts

- Use masked Python copies for narrowly recognized password assignments, warn by path and line and block placeholder edits. Recheck normalized aliases against active credentials. Keep value-only matches in preview so common words never trigger a conflict.

## 3.13.0 · Explain project recall and preview local semantic matches

- Match complete bilingual phrases before chat. Add persistent project search aliases and an optional, approved similarity preview through LM Studio. Recheck active credentials before displaying and attaching decisions.

## 3.12.2 · Keep ordinary configuration code in isolated tests

- Distinguish numeric usage limits, type annotations, identifier comparisons and local port URLs from credentials. Continue filtering ambiguous literals. Report content exclusions without showing private paths in /files and /doctor.

## 3.12.1 · Recover stale connections and report test results reliably

- Replace closed idle sockets before sending a request. Avoid repeated rescans of JWT prefixes. Keep unittest summaries visible after long output and preserve missing import diagnostics in restricted test copies.

## 3.12.0 · Harden distributed inference, recovery and native upgrades

- Reject ambiguous node responses, filter external history, bind workspace approvals to folder identity and recover interrupted staging. Make native reinstalls reproducible on the same toolchain. Add a Linux setup guide and a live CLI acceptance check.
- Treat a read-only worker echoing its objective as a failed job. Keep downstream jobs blocked until the user retries or cancels.

## 3.11.0 · Measure inference activity and read optional hardware telemetry

- Add /monitor, /benchmark and /doctor observations to the native terminal. Track bounded usage, timings and active fleet workers. Require explicit approval and a recent typed sample for remote hardware.

## 3.10.0 · Coordinate seven scoped agent roles with resumable queues

- Assign models per job, preview each request and dispatch isolated worker processes in bounded dependency order. Stage reviewed edits atomically with the chat. Retry interrupted work without repeating completed roles.

## 3.9.0 · Route requests by project policy and declared model capabilities

- Add /router manual, auto, local-only, economy, preview and chat preferences. Limit candidates to local providers and explicitly connected nodes, preserving approval and context checks.

## 3.8.0 · Connect approved inference nodes with bounded SSE and structured responses

- Register OpenAI-compatible nodes, list models, check status and benchmark from /nodes. Separate discovery from per-prompt consent. Validate responses, reject truncated streams and restrict tool calls to structured proposals.

## 3.7.0 · Coordinate isolated workspaces and accelerate cold indexing with optional Rust

- Use /workspace for scoped chats, independent indexes and permissions, opt-in sharing, dependency plans, Git inspection, recovery and rollback. The optional Rust tokenizer falls back to Python.

## 3.6.0 · Reproduce and verify the offline installer

- Fix launcher metadata and validate source modules before replacing a known installation. Compare the executable with a fresh build using python3 -I install.py --check.
- Stage the ZIP and checksum, detect concurrent launcher replacement and verify that failed upgrades and repeated removal preserve sessions. Keep the approved terminal design and schema 3.
- Document rollback, macOS scope and outstanding checks on another machine.

## 3.5.0 · Adapt concurrent edits to available resources and measure local load

- Add automatic and single-worker execution with shared budgets. Report CPU time, request latency, RAM and optional system GPU utilization on demand.

## 3.4.0 · Reduce retained diagnostics and filter sensitive project context

- Redact new history and known provider credentials. Preserve exact recovery data, keep old chats local, recheck excerpts and restrict browser diagnostics and repair hints.

## 3.3.0 · Validate MCP contracts and pin approved plugin inputs

- Report protocol and API compatibility. Validate arguments before consent and dispatch, recheck approved files, block unsupported inputs, clear failed connections and add /plugin check.

## 3.2.0 · Discover and run approved TypeScript, Rust and Go tests in isolated copies

- Add /languages, native Node TypeScript, standalone rustc and offline Go. Check test inputs before reusing approval and separate compilation from test execution.

## 3.1.0 · Index project symbols and prioritize local source excerpts

- Added /index, /refs and /deps with file, line and proposal origins. Reparse only changed source in memory. Local chat prioritizes referenced symbols within the existing excerpt budget.

## 3.0.0 · Consolidate local agent controls and document the reversible upgrade · December 22, 2026

- Check complete role plans against the available budget before asking for permission. Keep explicit integration, read-only analysis, project decisions and the approved terminal design.
- Back up and integrity-check existing SQLite data before a transactional schema upgrade. Add three lookup indexes, a maintenance lock and a confirmed offline downgrade to schema 2 that preserves newer messages.
- Keep the first reply visible when resuming an interrupted task that had no saved chat. A genuinely new chat still opens the welcome screen.
- Include compatibility, recovery and local evaluation guides in the reproducible macOS package.

## 2.6.0 · Surface real role activity, approvals and recovery options in the console · December 22, 2026

- Added /activity, live role labels, worker progress and /status recovery shortcuts. Keep eight recent actions in memory and exclude messages, arguments, file contents and error payloads.

## 2.5.0 · Route local task models and bound inference across retries and workers · December 22, 2026

- Added temporary per-project task choices and persistent model-call, output, time and client memory controls in Settings. /resources reports actual peak client memory and elapsed time. External posts require an explicitly approved matching destination.

## 2.4.0 · Compare local edits with controlled failures and regression checks · December 22, 2026

- Added a developer benchmark for two project sizes and documented real provider outcomes separately from controls in EVALUATION.md.

## 2.3.0 · Run parallel edits in separate private worktrees · December 22, 2026

- Materialize just the authorized file for each worker, even for the same path. Validate each candidate in its copy, remove both trees on return or cancellation and recheck the live files before staging. Integration still requires explicit approval.

## 2.2.3 · Persistent Universe and terminal isolation · December 22, 2026

- Deferred the sky until project and mode selection finish. Kept the Continuum banner and Finder workflow.
- Removed the 240-column cap. Added full-grid composition, aspect measurement and a resize repaint.
- Kept stars, nebula, dust and the animated disk during chat. Added eased movement, reactive colors and tool jets.
- Added local conversation scrolling, code and diff wrapping, modal prompts, signal cleanup and wheel support. Preserved the primary shell and the existing SQLite schema.
- Extended Appearance with independent intensity controls, chat scale, focus, motion timing and live previews.
- Added PTY checks for shell restoration, a long chat, Unicode, settings, pending changes and runtime costs.

## 2.2.2 · Singularity Update · December 22, 2026

- Added the native Continuum Singularity Engine, TON 618, a responsive welcome and an optional compact scene during chat. Kept the original infinity theme.
- Connected the status header to model requests, active checks, approval prompts, result output, errors and cancellation. Reserved conversation and editor rows separately.
- Added `/settings`, `/theme`, `/ambient` and `/effects`. Nine keyboard pages link to existing model, memory, permission and integration commands.
- Added private versioned preferences, project overrides, validated import and export, a reduced motion option, adaptive timing and renderer diagnostics.
- Added a terminal acceptance test, frame benchmark and regression tests. No conversation schema changes.

## 2.2.1 · December 22, 2026

- Added local project decisions with automatic lookup in ordinary local chat, source references and explicit controls for review, removal and opt-out.
- Added English and Spanish recognition for short decisions. Conflicting values pause related work until the user selects one.
- Preserved original chats, pins, summaries and entry numbers. Added interruption, restart, isolation, conflict and local model checks.

## 2.2.0 · December 22, 2026

- Added chat-local memory with numbered sources, omission counts, local search and pinned requests.
- Rebuilt summaries from originals and added `/compact undo` without renumbering history or discarding later turns.
- Preserved paused work across memory changes, including a team report followed by a summary.
- Extended credential filtering to numbered history and previews. Existing chats need no database conversion.

## 2.1.0 · December 22, 2026

- Added a project task list, pause and cancellation during inference, explicit local continuation and task-specific rollback.
- Saved progress with chat revisions and file acknowledgements. Recovery skips committed writes and reuses verified results for matching snapshots.
- Checkpointed team plans, private paired drafts, cases, reviews and baseline checks. A resumed team asks before dispatching remaining queries.
- Corrected English browser acceptance prompts and clarified how the local reviewer should represent function inputs.

## 2.0.1 · December 22, 2026

- English project selection, permission prompts, diagnostics, commands, installer, usage summaries and default model instructions. English confirmations use y or yes. Earlier affirmative replies and session command forms remain recognized.
- Restored the responsive CONTINUUM banner. The purple dotted infinity turns once in the welcome screen, remains still with reduced motion and clears before typing or opening the command menu.
- Preserved earlier history markers and personal skills. A saved skill sharing a new built-in name appears under personal:name.
- English practice project and plugin example. The included MCP demo lists symbols and blocks save.

## 2.0.0 · December 22, 2026

The macOS release introduced coordinated local edits, recoverable chats, project history, review, web verification, declarative plugins and the keyboard chat picker. MCP remains experimental. External providers are optional.

## Earlier versions

The 1.x series established interactive project selection, isolated proposals, local testing, reversible writes, skills and local reviews. The 2.0 release candidates added verification retries, session recovery, team reports, parallel editing and chat search. The source repository retains the original detailed release history in docs/es/2.0.0.
