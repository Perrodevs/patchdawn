#!/bin/sh
# Run from a trusted PatchDawn checkout. Never run downloaded text in a shell.
set -eu
case "$(command -p uname -s)" in
    Linux|Darwin) ;;
    *) echo "PatchDawn requires macOS or Linux." >&2; exit 1 ;;
esac
for candidate in python3.15 python3.14 python3.13 python3.12 python3; do
    exe=$(command -v "$candidate") || continue
    case "$exe" in /*) ;; *) continue ;; esac
    if "$exe" -I -B -c 'import sys; sys.exit(not (3,12) <= sys.version_info < (3,16))' 2>/dev/null; then
        exec "$exe" -I -B "$(command -p dirname "$0")/bootstrap.py" "$@"
    fi
done
echo "Python 3.12–3.15 is required. Nothing downloaded or installed." >&2
echo "Choose Python from python.org/downloads/ on macOS or your Linux package manager." >&2
echo "After you install Python, run this command again." >&2
exit 1
