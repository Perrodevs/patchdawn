# Architecture and compatibility checks

The pre-migration tree at 9dbd22f had 150 top-level Python files, 550 distinct local import edges, 60 unittest modules and 22 acceptance scripts. The baseline suite discovered 696 tests. Keep the interactive command, the isolated installer, settings format 7, session paths and the native library identity stable across the move.

## Migration checkpoints

1. Record the baseline before changing imports.
2. Separate discovery, optional acceptance runs and development tools.
3. Teach the offline installer and source package to preserve package paths.
4. Move the world engine and its themes without changing rendering.
5. Group the remaining modules and preserve the source and installed entry points.
6. Check clean installation, upgrades, rollback and terminal behavior.

Run `python3 -B verify.py` after each structural change. Verify the installed executable from outside the checkout in a disposable home. Check the number of tests as well as the exit status. Never use a live session database as a migration fixture.

## Source layout in 3.13.3

- `continuum.py` keeps the source launch path and exports Session and main. The installed zipapp calls main through this entry point. `python3 -m continuum_code` calls the same function.
- `continuum_code/core/app.py` owns Session and command dispatch. The move preserves existing lazy imports back to the session from workspace commands.
- `agents`, `models`, `memory`, `execution`, `workspace` and `security` group existing services. MCP and remote node transports live under `integrations`.
- `terminal` owns presentation and preferences. `worlds/engine` keeps the shared clock and cell encoding. Original remains a fallback in the engine. TON 618, Winter Wonderland, Milky Way and WR 124 retain their existing identifiers. `worlds/gallery` holds 16 more worlds on one shared canvas.
- `native/rust/native_index.rs` builds the optional tokenizer. The installer recognizes both the old and new embedded digest locations. Keep the previous launcher and its matching library together for rollback.
- `tests/unit` and `tests/integration` use standard unittest discovery. Run an individual case by its qualified name. Run optional checks with `python3 -m tests.acceptance.acceptance_universe TEMP_DIRECTORY` or `python3 -m tools.benchmark_singularity`. These modules are available in the development checkout only.

## Adding modules

Use absolute package imports. Add each runtime path, including package initializers, to MODULES in install.py without the .py suffix. Both archives use this explicit list. The source distribution adds the installer, Rust source and selected documents. Tests check that no runtime source is missing and no development helper is included. The isolated installer must be able to build with the standard library alone.

Internal flat imports such as `from storage import Store` are now `from continuum_code.memory.storage import Store`. Update private development scripts accordingly. There are no global path hooks or aliases. Keep older developer tools in the corresponding checkout if needed.
