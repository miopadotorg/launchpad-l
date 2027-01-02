#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/launchpad"
BIN="$HOME/.local/bin/launchpad"
LIB="$HOME/.local/share/launchpad-l/lib"

install -Dm755 "$SCRIPT_DIR/launchpad" "$BIN"

(cd "$SCRIPT_DIR" && find launchpad_l -type f \( -name '*.py' -o -name '*.css' \)) |
    while IFS= read -r file; do
        install -Dm644 "$SCRIPT_DIR/$file" "$LIB/$file"
    done

mkdir -p "$CONFIG_HOME/backgrounds"
if [[ ! -f "$CONFIG_HOME/config.json" ]]; then
    install -m644 "$SCRIPT_DIR/config/config.json" "$CONFIG_HOME/config.json"
fi

# A daemon from an earlier version would keep running the old code.
"$BIN" --quit >/dev/null 2>&1 || true

echo "Installed launchpad to $BIN"
echo "Config directory: $CONFIG_HOME"
