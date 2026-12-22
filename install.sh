#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# Install sashimi, the 3D model previewer for GNOME Files (a sushi plugin),
# for the current user. See usage() below, or run with --help.
#
# Everything runs from main(), at the very end, so a download cut short by
# `curl | bash` never runs half a script.
set -euo pipefail

REPO=ffalcinelli/sashimi
DOCS=https://ffalcinelli.github.io/sashimi/installation/

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
PLUGINS="$DATA_HOME/sushi/plugins-1"
BIN="$HOME/.local/bin"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT=sashimi-accent-sync.service
SYSTEM_PLUGINS=(/usr/lib/sushi/plugins-1 /usr/lib64/sushi/plugins-1 /usr/local/lib/sushi/plugins-1)

usage() {
    cat <<EOF
Install sashimi, interactive 3D model previews for GNOME Files, in your home
directory. No root access needed.

From the web (downloads the latest release; run it again to update):
  curl -fsSL https://raw.githubusercontent.com/$REPO/main/install.sh | bash
  curl -fsSL https://raw.githubusercontent.com/$REPO/main/install.sh | bash -s -- [OPTIONS]

From a clone or an extracted release:
  ./install.sh [OPTIONS]

Options:
  --no-thumbnails    install only the previewer, without the service that keeps
                     f3d thumbnails in the GNOME accent color
  --version X.Y.Z    download and install that release instead of the latest
  --link             symlink the files from this clone instead of copying them,
                     so your edits are live (for development)
  --uninstall        remove everything sashimi installed
  -h, --help         show this help

More: $DOCS
EOF
}

info() { printf '\033[1m%s\033[0m\n' "$*"; }
warn() { printf '\033[33mwarning:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# --- Download mode ------------------------------------------------------------

TMP=""
cleanup() { if [ -n "$TMP" ]; then rm -rf "$TMP"; fi; }

fetch() {  # URL FILE
    if command -v curl >/dev/null; then
        curl -fsSL --proto '=https' -o "$2" "$1"
    elif command -v wget >/dev/null; then
        wget -q -O "$2" "$1"
    else
        die "curl or wget is needed to download sashimi"
    fi
}

latest_version() {
    # /releases/latest redirects to /releases/tag/vX.Y.Z: no API call, no rate limit.
    local url="https://github.com/$REPO/releases/latest" final=""
    if command -v curl >/dev/null; then
        final=$(curl -fsSLI -o /dev/null -w '%{url_effective}' "$url") || true
    elif command -v wget >/dev/null; then
        final=$(wget -q -S -O /dev/null "$url" 2>&1 | sed -n 's/^ *[Ll]ocation: *//p' | tail -n 1 | tr -d '\r') || true
    else
        die "curl or wget is needed to download sashimi"
    fi
    case "$final" in
        */tag/v[0-9]*) echo "${final##*/tag/v}" ;;
        *) die "could not find the latest sashimi release on GitHub (https://github.com/$REPO/releases)" ;;
    esac
}

download_and_install() {  # VERSION FROM ARGS...
    local version="$1" from="$2" archive
    shift 2
    TMP=$(mktemp -d)
    trap cleanup EXIT

    if [ -n "$from" ]; then
        archive="$TMP/sashimi.tar.gz"
        if [ -f "$from" ]; then cp "$from" "$archive"; else fetch "$from" "$archive"; fi
    else
        [ -n "$version" ] || version=$(latest_version)
        archive="$TMP/sashimi-$version.tar.gz"
        local url="https://github.com/$REPO/releases/download/v$version/sashimi-$version.tar.gz"
        info "Downloading sashimi $version"
        fetch "$url" "$archive" || die "could not download $url"
        fetch "$url.sha256" "$archive.sha256" || die "could not download $url.sha256"
        (cd "$TMP" && sha256sum --quiet -c "sashimi-$version.tar.gz.sha256") \
            || die "the download does not match its checksum; try again"
    fi

    mkdir "$TMP/src"
    tar -xzf "$archive" -C "$TMP/src" --strip-components=1
    [ -f "$TMP/src/install.sh" ] || die "$archive is not a sashimi release"
    # The release's own installer, so the install steps match its files.
    bash "$TMP/src/install.sh" "$@"
}

# --- Install ------------------------------------------------------------------

installed_version() {
    if [ -L "$PLUGINS/sashimi" ]; then
        echo "linked"
    elif [ -f "$PLUGINS/sashimi/VERSION" ]; then
        cat "$PLUGINS/sashimi/VERSION"
    fi
}

check_dependencies() {
    local src="$1"
    command -v f3d >/dev/null || die "f3d not found: install it first, see $DOCS"
    command -v sushi >/dev/null || die "sushi (the GNOME Files previewer) not found: install it first, see $DOCS"
    if command -v gresource >/dev/null; then
        local found=0 res
        for res in /usr/share/sushi/*.src.gresource /usr/local/share/sushi/*.src.gresource; do
            [ -e "$res" ] && grep -q plugin-api-1.js < <(gresource list "$res") && found=1
        done
        [ "$found" = 1 ] || warn "this sushi does not seem to have the plugin API (sushi >= 51 needed)"
    fi
    python3 -I "$src/src/sashimi/render.py" --check >/dev/null 2>&1 \
        || warn "f3d Python bindings not found: previews will be still images, not interactive"

    local dir
    for dir in "${SYSTEM_PLUGINS[@]}"; do
        [ -e "$dir/sashimi.js" ] \
            && warn "sashimi is also installed system-wide in $dir; this copy in your home takes precedence"
    done
    return 0
}

install_plugin() {
    local src="$1" link="$2"
    mkdir -p "$PLUGINS"
    # Remove what is there, whether copies or symlinks into a clone.
    rm -rf "$PLUGINS/sashimi.js" "$PLUGINS/sashimi"
    if [ "$link" = 1 ]; then
        chmod +x "$src/src/sashimi/render.py"
        ln -s "$src/src/sashimi.js" "$PLUGINS/sashimi.js"
        ln -s "$src/src/sashimi" "$PLUGINS/sashimi"
    else
        install -m 644 "$src/src/sashimi.js" "$PLUGINS/sashimi.js"
        install -d "$PLUGINS/sashimi"
        install -m 644 "$src"/src/sashimi/*.js "$src/VERSION" "$PLUGINS/sashimi/"
        install -m 755 "$src/src/sashimi/render.py" "$PLUGINS/sashimi/"
    fi
    echo "plugin   -> $PLUGINS/sashimi.js"
}

install_service() {
    local src="$1" link="$2"
    mkdir -p "$BIN" "$UNITS"
    rm -f "$BIN/sashimi-accent-sync"
    if [ "$link" = 1 ]; then
        chmod +x "$src/src/sashimi-accent-sync.py"
        ln -s "$src/src/sashimi-accent-sync.py" "$BIN/sashimi-accent-sync"
    else
        install -m 755 "$src/src/sashimi-accent-sync.py" "$BIN/sashimi-accent-sync"
    fi
    sed "s|@bindir@|$BIN|g" "$src/data/$UNIT.in" > "$UNITS/$UNIT"
    "$BIN/sashimi-accent-sync"
    systemctl --user daemon-reload
    systemctl --user enable "$UNIT"
    systemctl --user restart "$UNIT"
    echo "service  -> $UNIT (enabled)"
}

restart_sushi() {
    # sushi stays resident after the first preview; stop it so the next one
    # loads the current plugin.
    pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer' || true
}

install_from() {  # SRC LINK THUMBNAILS
    local src="$1" link="$2" thumbnails="$3" before after
    check_dependencies "$src"
    before=$(installed_version)
    after=$(cat "$src/VERSION")

    install_plugin "$src" "$link"
    if [ "$thumbnails" = 1 ]; then
        install_service "$src" "$link"
    fi
    restart_sushi

    if [ "$link" = 1 ]; then
        info "sashimi $after is linked from $src."
    elif [ -n "$before" ] && [ "$before" != "linked" ] && [ "$before" != "$after" ]; then
        info "sashimi updated: $before -> $after."
    else
        info "sashimi $after is installed."
    fi
    echo "Select a 3D model in Files and press Space. Sample models:"
    echo "  https://github.com/$REPO/tree/main/docs/samples"
}

# --- Uninstall ----------------------------------------------------------------

uninstall() {
    if [ -e "$UNITS/$UNIT" ]; then
        systemctl --user disable --now "$UNIT" || true
        rm -f "$UNITS/$UNIT"
        systemctl --user daemon-reload || true
    fi
    # Remove the thumbnailers sashimi manages; those you wrote yourself stay.
    if [ -x "$BIN/sashimi-accent-sync" ]; then
        "$BIN/sashimi-accent-sync" --remove || true
    fi
    rm -f "$BIN/sashimi-accent-sync"
    rm -rf "$PLUGINS/sashimi.js" "$PLUGINS/sashimi" "$CACHE_HOME/sashimi"
    restart_sushi

    local dir
    for dir in "${SYSTEM_PLUGINS[@]}"; do
        [ -e "$dir/sashimi.js" ] \
            && warn "sashimi is still installed system-wide in $dir: remove it with your package manager"
    done
    info "sashimi is uninstalled."
}

# --- Main ---------------------------------------------------------------------

main() {
    local link=0 thumbnails=1 version="" from="" action=install src=""
    local passthrough=()
    while [ $# -gt 0 ]; do
        case "$1" in
            --no-thumbnails) thumbnails=0; passthrough+=("$1") ;;
            --link) link=1 ;;
            --uninstall) action=uninstall ;;
            --version)
                [ $# -ge 2 ] || die "--version needs a version number, like 0.0.1"
                version="${2#v}"; shift ;;
            --version=*) version="${1#--version=}"; version="${version#v}" ;;
            # Install from a given release tarball (a path or an https URL).
            --from)
                [ $# -ge 2 ] || die "--from needs a tarball path or URL"
                from="$2"; shift ;;
            -h|--help) usage; exit 0 ;;
            *) usage >&2; echo >&2; die "unknown option: $1" ;;
        esac
        shift
    done

    if [ "$action" = uninstall ]; then
        uninstall
        return
    fi

    # Run from a sashimi tree (a clone or an extracted release), not piped in?
    if [ -f "${BASH_SOURCE[0]:-}" ]; then
        local here
        here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
        [ -f "$here/src/sashimi.js" ] && [ -f "$here/VERSION" ] && src="$here"
    fi

    if [ -n "$src" ] && [ -z "$version" ] && [ -z "$from" ]; then
        install_from "$src" "$link" "$thumbnails"
    else
        [ "$link" = 0 ] || die "--link needs a clone: git clone https://github.com/$REPO.git"
        download_and_install "$version" "$from" ${passthrough[@]+"${passthrough[@]}"}
    fi
}

main "$@"
