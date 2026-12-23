"""Source entry point, also retained for upgrades of existing zipapps."""

from continuum_code.core.app import main

if __name__ == "__main__":
    raise SystemExit(main())
