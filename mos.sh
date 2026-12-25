#!/bin/sh
# Runs the core from any folder on macOS and Linux. On Windows, use mos.cmd.
cd "$(dirname "$0")" || exit 1
for py in "$MOS_PYTHON" python3.14 python3.13 python3.12 python3.11 python3 python; do
  [ -n "$py" ] && command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && exec "$py" -m mos "$@"
done
echo "Python 3.11 or newer was not found. Install it from python.org." >&2
exit 9
