# Continuum Singularity Engine

## Architecture audit and implementation order

The starting point was private commit 88393a7 (2.2.1). The macOS CLI is a Python standard-library zipapp. install.py explicitly selects modules and package_macos.py builds an allowlisted source ZIP. There is no GUI toolkit or dependency on a network renderer. The original Terminal class handles the folder and mode pickers, branding and simple readline interface. console_view owns the alternate screen, scroll margins, cbreak editing, bracketed paste, slash completion, paging, chat picker and the Esc watcher. The session in continuum.py dispatches commands and owns approval and proposal lifecycles. The watcher runs only around blocking work. Competing cursor saves, writes during replies and stale geometry during a resize are the main risks.

Providers return bounded, structured JSON. Ollama disables streaming explicitly. No token stream is present in this version. Protect the actual response writer and leave transports intact. Hook waits where inference, subprocesses and browser checks actually run. Keep permission prompts and output on the main thread. Preserve user drafts and isolate animation rows from the transcript. Avoid an independent permanent drawing thread.

Storage already checks ownership of its private directory. Local model selection, workspace favorite, SQLite chat and decision history, provider credentials from the environment, project exclusions and expiring grants have distinct lifetimes. Keep these stores. Settings may invoke the existing handlers and restrict attempts. They cannot grant permissions, import secrets, silently switch to cloud or restore direct mode. Independent agents, review, plugins, MCP, backups and task recovery retain their existing contracts.

Baseline on this Apple Silicon Mac using Python 3.15.2 passed 372 tests in 10.425 seconds and the isolated installer checks. The old 12-row infinity took 1.30 ms median for each of 18 cold poses, about 1,301 bytes per pose, then stopped. Compare this with both full and incremental draws of the larger continuous scene. Model timing is separate.

1. Audit the repository and baseline.
2. Implement a bounded procedural scene, palette selection, adaptive clock and differential writer.
3. Integrate responsive branding, model metadata and the existing editor.
4. Attach real activity scopes and the transition to compact chat.
5. Add versioned, typed preferences and an inline settings editor.
6. Register commands in the existing dispatcher and completer.
7. Exercise fallback paths, resizing, cancellation and runtime costs.
8. Review terminal captures, run regressions and document limitations.

The art is inspired by a quasar, with an approximate lens and stylized orbital motion. [Shemmer et al. 2004, Table 2](https://arxiv.org/pdf/astro-ph/0406559) report a log mass estimate of 10.82 in solar units and a fitted H-beta width of 10,527 km/s for TON 618. The display rounds these numbers. The mass depends on the estimator. The rendering makes no scientific predictions.
