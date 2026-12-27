#!/bin/sh
# OC Tunneled Power Manager - loader of the service (Python, standard library)
set -eu
PLUGIN_DIR="$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)"
# shellcheck source=/dev/null
. "$PLUGIN_DIR/scripts/env.sh"
export PYTHONDONTWRITEBYTECODE=1 OC_PM_DATA="$DATA_DIR"
exec "$PYTHON" "$PLUGIN_DIR/app/power_manager.py"
