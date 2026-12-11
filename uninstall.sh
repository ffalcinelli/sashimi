#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# Remove everything install.sh set up. Thumbnailers you wrote yourself in
# ~/.local/share/thumbnailers are left in place; only managed copies are removed.
set -euo pipefail

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
BIN="$HOME/.local/bin"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

if [ -e "$UNITS/sashimi-accent-sync.service" ]; then
    systemctl --user disable --now sashimi-accent-sync.service || true
    rm -f "$UNITS/sashimi-accent-sync.service"
    systemctl --user daemon-reload
fi

if [ -x "$BIN/sashimi-accent-sync" ]; then
    "$BIN/sashimi-accent-sync" --remove || true
fi
rm -f "$BIN/sashimi-accent-sync"

rm -f "$DATA_HOME/sushi/plugins-1/sashimi.js" "$DATA_HOME/sushi/plugins-1/sashimi"
rm -rf "$CACHE_HOME/sashimi"

pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer' || true

echo "Uninstalled."
