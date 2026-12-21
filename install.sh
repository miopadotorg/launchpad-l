#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/launchpad"

install -Dm755 "$SCRIPT_DIR/launchpad" "$HOME/.local/bin/launchpad"
mkdir -p "$CONFIG_HOME/backgrounds"

if [[ ! -f "$CONFIG_HOME/config.json" ]]; then
    install -m644 "$SCRIPT_DIR/config/config.json" "$CONFIG_HOME/config.json"
fi
if [[ ! -f "$CONFIG_HOME/style.css" ]]; then
    install -m644 "$SCRIPT_DIR/config/style.css" "$CONFIG_HOME/style.css"
fi

echo "Installed launchpad to $HOME/.local/bin/launchpad"
echo "Config directory: $CONFIG_HOME"
