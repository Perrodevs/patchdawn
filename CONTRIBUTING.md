# Contributing

Use macOS, Python 3.12 or newer, Git and Node supporting `--test-isolation=none`. Run tests in disposable directories. Keep project data, logs, credentials and local backups out of commits. Read [Security](SECURITY.md) first.

## Development layout

Start with [the package map](docs/architecture.md). Run checks from the repository root. Acceptance scripts are in `tests/acceptance/`. Invoke them by module name, e.g. `python3 -m tests.acceptance.acceptance_chats`. Only run checks that have the required permissions and dependencies.

## Verification

For all language adapter checks, place Node with native TypeScript support, the stable rustc binary (not the rustup proxy) and Go on PATH. Install Apple Command Line Tools for Rust. The verifier isolates HOME. Check the final unittest summary for skips. Run `python3 -I install.py --check` to compare the installed command with a rebuild using that interpreter.


- Run `python3 verify.py --skip-mcp` for the suite without MCP. Run `python3 -m unittest tests.unit.test_mcp_simulated` for simulated MCP faults. The default `python3 verify.py` also starts bundled test servers. Verification checks reproducible ZIPs, executable contents, installation, update, removal and user data retention in an isolated home.
- Install pexpect in a development environment for terminal checks. Run `python3 -m tests.acceptance.acceptance_chats` for 25 synthetic chats. Run `python3 -m tests.acceptance.acceptance_browser` with Chrome and the browser environment from the [reference](docs/reference.md#optional-browser-verification) to exercise routing, failures, interactions and cancellation without vision.
- Pass a writable temporary parent directory as the first argument to acceptance_terminal.py, acceptance_plugins.py and acceptance_mcp.py. The terminal test uses a local model. Plugins and MCP support optional `--qwen`. Only run MCP with permission to launch its test servers.
- Run `python3 -m tests.acceptance.acceptance_resources TEMP_DIRECTORY` for local routing and trace checks. Run `python3 -m tools.evaluate_local` for the opt-in benchmark documented in EVALUATION.md. Keep model outcomes separate from unit tests and record failures.
- Optional model checks include acceptance.py, acceptance_team.py, acceptance_history.py, acceptance_integrated.py, acceptance_parallel.py, acceptance_review.py and acceptance_agents.py. Inspect the scripts for model and environment requirements. Use a disposable test folder. Set CONTINUUM_TEST_DIRECT=1 only for supported tests with isolated fixtures. Some tests keep Spanish inputs and legacy examples to check compatibility.
- Compare team and solo behavior using acceptance_team.py with modes team, solo, pair, pair-local and scale. Scale uses 1,200 synthetic files and 48 test files. Check baseline failures, post-change results, unaffected files, history, cancellation, conflicts and undo. Report model variability separately from reproducible failures.
- Use `python3 package_macos.py` to build the allowlisted archive. Verify the checksum, compare a clean rebuild, test a separate Mac and record skipped checks and limitations before distribution. Preserve rollback copies and review changes for private data.

## Version number

Describe your change under `## Unreleased · Title (local)` at the top of [Changes](CHANGELOG.md). Start fixes with "Fix". After merging into `main`, run `python3 -m tools.version --apply` and commit. It raises the last number for fixes and the middle one for anything new, then updates the welcome letter and the reference. A test fails if `main` keeps program changes without a new number. Lines that start with "Breaking" need a decision about the next series. The tool never tags or publishes. Links to the published version change when it is released.

## Terminal verification

- `python3 -m tools.benchmark_singularity` measures incremental frame time and output volume in memory. Append a path to a trusted local PatchDawn executable to time it in a PTY with the optional pexpect test dependency.
- `python3 -m tests.acceptance.acceptance_singularity TEMP_DIRECTORY` installs into a temporary folder, exercises search, a resize, refusal, a generated unittest in the macOS sandbox, a bad theme name and exit. Supply the installed binary as a second argument to check that build.
- `python3 -m tests.acceptance.acceptance_universe TEMP_DIRECTORY` exercises a disposable 180-entry history, wheel events, page keys, restored diff, terminal resizing and return to a real shell after EOF and SIGTERM. Pass a trusted executable as the second argument to test it directly. The test uses pexpect and does not call a provider.
- Capture real terminal windows only in disposable projects. Keep screenshots and local test logs out of distribution. Document the terminal, color mode, size and actual provider for each test.

## Plugin API 1

See [notes.json](examples/plugins/notes.json). Supply exactly api, name, version, permissions and commands. Use a regular UTF-8 JSON file up to 16 KiB with one to twelve commands. Each command declares a type and its parameters. Permissions must equal the union required by all commands.

| Type | Parameters | Permissions |
|---|---|---|
| find | terms, one to twelve literal strings | read |
| replace | before and after | read, propose |
| review | prompt | read, local-model |

Test malformed JSON, extra keys, duplicated keys, paths, denial, disable, removal, restart, preview and rollback. Keep the host in charge of file selection, confirmations and writes. Preserve the interactive-only entry point and plain-text fallback.

## Recovery checks

Run `python3 -m unittest tests.integration.test_tasks tests.unit.test_team` for deterministic tests, including real process exits with simulated proposals. With a local model running, use `python3 -m tests.acceptance.acceptance_tasks /path/to/disposable-lab` in an environment with pexpect. The script terminates only its own test CLI and checks recovery in another process. Record real provider outcomes separately from simulated ones.

## Memory checks

Run `python3 -m tests.acceptance.acceptance_project_memory /path/to/disposable-lab` with pexpect and a local model. The CLI must recover a random label from a different conversation, stop on a contradictory declaration, retain the selected label after restart and keep the original row identical. A second project must have an empty index. Record these results separately from deterministic tests using simulated inference. The chat-local trial below disables project recall so it can exercise pinning independently.

Run `python3 -m unittest tests.unit.test_memory tests.unit.test_project_memory tests.unit.test_context_history tests.unit.test_team` for offline coverage. With pexpect and a local model, run `python3 -m tests.acceptance.acceptance_memory /path/to/disposable-lab`. It seeds 402 synthetic messages and five summaries, checks an omitted random label, pins the source and restarts the CLI. A real local inference must recover that exact label. The test then expands a summary, removes the pin and checks original text and SQLite integrity.
