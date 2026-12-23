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
