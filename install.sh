#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# Install sashimi, the 3D model previewer for GNOME Files (a sushi plugin),
# and, unless --no-thumbnails is given, the service that keeps f3d
# thumbnails in the GNOME accent color.
#
# Files are symlinked from this checkout, so keep it where it is
# (or re-run this script after moving it).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
PLUGINS="$DATA_HOME/sushi/plugins-1"
BIN="$HOME/.local/bin"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

with_thumbnails=1
for arg in "$@"; do
    case "$arg" in
        --no-thumbnails) with_thumbnails=0 ;;
        -h|--help) sed -n '5,10s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

warn() { printf '\033[33mwarning:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }

command -v f3d >/dev/null || die "f3d not found: install it first (https://f3d.app)"
command -v sushi >/dev/null || die "sushi (GNOME Files previewer) not found"
if command -v gresource >/dev/null; then
    found=0
    for res in /usr/share/sushi/*.src.gresource /usr/local/share/sushi/*.src.gresource; do
        [ -e "$res" ] && gresource list "$res" | grep -q plugin-api-1.js && found=1
    done
    [ "$found" = 1 ] || warn "this sushi does not seem to have the plugin API (sushi >= 51 needed)"
fi

python3 -I "$SRC/src/sashimi/render.py" --check >/dev/null 2>&1 \
    || warn "f3d Python bindings not found: previews will be still images, not interactive"

mkdir -p "$PLUGINS"
chmod +x "$SRC/src/sashimi/render.py"
ln -sfn "$SRC/src/sashimi.js" "$PLUGINS/sashimi.js"
ln -sfn "$SRC/src/sashimi" "$PLUGINS/sashimi"
echo "plugin   -> $PLUGINS/sashimi.js"

if [ "$with_thumbnails" = 1 ]; then
    mkdir -p "$BIN" "$UNITS"
    chmod +x "$SRC/src/sashimi-accent-sync.py"
    ln -sfn "$SRC/src/sashimi-accent-sync.py" "$BIN/sashimi-accent-sync"
    install -m 644 "$SRC/data/sashimi-accent-sync.service" "$UNITS/sashimi-accent-sync.service"
    "$BIN/sashimi-accent-sync"
    systemctl --user daemon-reload
    systemctl --user enable sashimi-accent-sync.service
    systemctl --user restart sashimi-accent-sync.service
    echo "service  -> sashimi-accent-sync.service (enabled)"
fi

# sushi stays resident after the first preview; restart it to load the plugin.
pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer' || true

echo "Done. Select a 3D model in Files and press Space."
