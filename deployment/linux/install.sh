#!/bin/sh
set -eu
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.10 or later is required.' >&2
    exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10 or later is required.")'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$here/directplay_ai.py" "$@"
