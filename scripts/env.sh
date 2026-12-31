#!/bin/sh
# Sourced by the other scripts: where things are on the SBC.
# shellcheck disable=SC2034
PLUGIN_DIR="${OC_PLUGIN_DIR:-$PLUGIN_DIR}"
PYTHON="$(command -v python3 || echo /usr/bin/python3)"
DATA_DIR="$HOME/printer_data/oc_power_manager_data"
CONFIG_DIR="${OC_CONFIG_DIR:-$HOME/printer_data/config}"
MY_NAME="$(ip -4 route get 192.0.2.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1)"
ICON="M12,2A10,10 0 1,0 12,22A10,10 0 0,0 12,2M13,3.1V11H19.9A8,8 0 1,1 13,3.1Z"
if ( : < /dev/tty > /dev/tty ) 2>/dev/null; then TTY=1; else TTY=0; fi
# oc-plugin shows the output of the scripts only at the end: what must be seen now goes to the terminal
say() { if [ "$TTY" = 1 ]; then printf '%s\n' "$*" > /dev/tty; [ ! -t 1 ] || return 0; fi; printf '%s\n' "$*"; }
menu() { NAVI="$CONFIG_DIR/.theme/navi.json" NAVI_HOST="$MY_NAME" "$PYTHON" -I "$PLUGIN_DIR/scripts/oc_navi.py" "$1" "Power Manager" 8890 "/" "$ICON" 92 || true; }
