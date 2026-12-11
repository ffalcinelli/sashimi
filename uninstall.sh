#!/usr/bin/env bash
# Remove everything install.sh set up. Thumbnailers you wrote yourself in
# ~/.local/share/thumbnailers are left in place; only managed copies are removed.
set -euo pipefail

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
BIN="$HOME/.local/bin"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

if [ -e "$UNITS/f3d-accent-sync.service" ]; then
    systemctl --user disable --now f3d-accent-sync.service || true
    rm -f "$UNITS/f3d-accent-sync.service"
    systemctl --user daemon-reload
fi

if [ -x "$BIN/f3d-accent-sync" ]; then
    "$BIN/f3d-accent-sync" --remove || true
fi
rm -f "$BIN/f3d-accent-sync"

rm -f "$DATA_HOME/sushi/plugins-1/f3d-preview.js"
rm -rf "$CACHE_HOME/sushi-f3d"

pkill -f org.gnome.NautilusPreviewer || true

echo "Uninstalled."
