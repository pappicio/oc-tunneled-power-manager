#!/bin/sh
# Removes only what this plugin wrote: its lines in the macros and the menu entry. The settings stay.
set -u
PLUGIN_DIR="$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)"
# shellcheck source=/dev/null
. "$PLUGIN_DIR/scripts/env.sh"
if [ -f "$DATA_DIR/config.json" ]; then
    PYTHONDONTWRITEBYTECODE=1 OC_PM_DATA="$DATA_DIR" "$PYTHON" "$PLUGIN_DIR/app/power_manager.py" --remove-config || true
fi
menu remove
echo "Settings kept in $DATA_DIR"
exit 0
