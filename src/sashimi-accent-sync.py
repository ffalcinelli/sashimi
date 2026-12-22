#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""Keep the f3d thumbnailers' model color in sync with the GNOME accent color.

Sets --color=... in $XDG_DATA_HOME/thumbnailers/f3d-plugin-*.thumbnailer and,
when the color changes, deletes cached thumbnails of 3D models so the file
manager regenerates them. Missing user thumbnailers are created from the
system ones (installed by f3d) and marked as managed; existing user
thumbnailers are kept and only their color is changed.

Usage: sashimi-accent-sync           sync once
       sashimi-accent-sync --watch   sync now, then on every accent change
       sashimi-accent-sync --remove  delete managed thumbnailers, purge thumbnails
"""

import os
import re
import subprocess
import sys
import time
import zlib
from pathlib import Path
from urllib.parse import unquote, urlparse

ACCENTS = {
    "blue": "#3584e4",
    "teal": "#2190a4",
    "green": "#3a944a",
    "yellow": "#c88800",
    "orange": "#ed5b00",
    "red": "#e62d42",
    "pink": "#d56199",
    "purple": "#9141ac",
    "slate": "#6f8396",
}
# Same as FORMATS in sashimi/render.py
MODEL_EXTS = (".stl", ".step", ".stp", ".3mf", ".obj", ".ply",
              ".igs", ".iges", ".glb", ".gltf", ".off",
              ".brep", ".xbf", ".fcstd", ".3ds", ".fbx", ".dae", ".drc",
              ".wrl", ".vrml", ".usd", ".usda", ".usdc", ".usdz")

HOME = Path.home()
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share")
CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME") or HOME / ".cache")
DATA_DIRS = [Path(d) for d in (os.environ.get("XDG_DATA_DIRS")
                               or "/usr/local/share:/usr/share").split(":") if d]
THUMBNAILERS = DATA_HOME / "thumbnailers"
THUMB_CACHE = CACHE_HOME / "thumbnails"
GLOB = "f3d-plugin-*.thumbnailer"
MARKER = ("# Managed by sashimi (sashimi-accent-sync). "
          "Delete this file to restore the system thumbnailer.\n")
COLOR_RE = re.compile(r"--color=#[0-9a-fA-F]{6}")
SCHEMA, KEY = "org.gnome.desktop.interface", "accent-color"
POKE_SETTLE = 3.0  # seconds before restoring the bumped mtimes


def log(msg):
    print(msg, flush=True)


def current_accent():
    # GNOME < 47 has no accent-color key: fall back to the default blue.
    out = subprocess.run(["gsettings", "get", SCHEMA, KEY],
                         capture_output=True, text=True).stdout
    return ACCENTS.get(out.strip().strip("'"), ACCENTS["blue"])


def is_managed(path):
    try:
        return path.read_text().startswith(MARKER)
    except OSError:
        return False


def remove_managed():
    for path in THUMBNAILERS.glob(GLOB):
        if is_managed(path):
            path.unlink()
            log(f"removed {path}")
    log(f"{purge_model_thumbnails()} cached model thumbnails removed")


def with_color(text, color):
    """Set --color, and force material coloring: f3d's STEP/IGES thumbnail
    config otherwise paints models with the colors stored in the file."""
    if COLOR_RE.search(text):
        text = COLOR_RE.sub(f"--color={color}", text)
    else:
        text = re.sub(r"^(Exec=f3d )", rf"\1--color={color} ", text, flags=re.M)
    if "--coloring-mode=" not in text:
        text = re.sub(r"(--color=#[0-9a-fA-F]{6})", r"\1 --coloring-mode=material", text)
    return text


def system_thumbnailers():
    """f3d thumbnailers shipped by the system, earlier XDG_DATA_DIRS winning."""
    found = {}
    for data_dir in DATA_DIRS:
        for path in sorted((data_dir / "thumbnailers").glob(GLOB)):
            found.setdefault(path.name, path)
    return found


def update_thumbnailers(color):
    """Bring user thumbnailers to `color`; return True if any file changed.

    Files we manage are regenerated from the system copy (so f3d package
    updates are picked up); files the user wrote get only their color set.
    """
    THUMBNAILERS.mkdir(parents=True, exist_ok=True)
    targets = {}
    for name, system in system_thumbnailers().items():
        user = THUMBNAILERS / name
        if not user.exists() or is_managed(user):
            targets[user] = MARKER + with_color(system.read_text(), color)
    changed = False
    for user in THUMBNAILERS.glob(GLOB):
        if user in targets:
            continue
        if is_managed(user):  # its system thumbnailer was uninstalled
            user.unlink()
            changed = True
        else:
            targets[user] = with_color(user.read_text(), color)

    for path, new in sorted(targets.items()):
        if not path.exists() or path.read_text() != new:
            path.write_text(new)
            changed = True
    return changed


def thumb_uri(png):
    """Return the Thumb::URI text chunk of a thumbnail PNG, or None."""
    try:
        data = png.read_bytes()
    except OSError:
        return None
    pos = 8
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if ctype in (b"tEXt", b"zTXt", b"iTXt"):
            key, _, rest = body.partition(b"\0")
            if key == b"Thumb::URI":
                if ctype == b"zTXt":
                    rest = zlib.decompress(rest[1:])
                elif ctype == b"iTXt":
                    # compression flag, method, lang\0, translated\0, text
                    flag, rest = rest[0], rest[2:]
                    rest = rest.split(b"\0", 2)[2]
                    if flag:
                        rest = zlib.decompress(rest)
                return rest.decode("utf-8", "replace")
        if ctype == b"IDAT":
            break  # text chunks for thumbnails come before image data
        pos += 12 + length
    return None


def purge_model_thumbnails():
    removed, files = 0, set()
    for png in THUMB_CACHE.glob("**/*.png"):
        uri = thumb_uri(png)
        if uri and unquote(uri).lower().endswith(MODEL_EXTS):
            png.unlink(missing_ok=True)
            removed += 1
            parsed = urlparse(uri)
            if parsed.scheme == "file":
                files.add(unquote(parsed.path))
    poke(files)
    return removed


def poke(paths, settle=None):
    """Make a running file manager re-thumbnail these files.

    Files ignores attribute changes that leave the modification time as it
    was, so each file's mtime is moved forward by one second, which makes it
    drop its cached thumbnail. After `settle` seconds the original mtime is
    restored, unless something else modified the file in the meantime. The
    restore makes Files refresh once more, against the real timestamp.
    """
    bumped = []
    for path in paths:
        try:
            st = os.stat(path)
            new = st.st_mtime_ns + 1_000_000_000
            os.utime(path, ns=(st.st_atime_ns, new))
            bumped.append((path, st.st_mtime_ns, new, st.st_size))
        except OSError:
            pass
    if not bumped:
        return
    time.sleep(POKE_SETTLE if settle is None else settle)
    for path, original, new, size in bumped:
        try:
            st = os.stat(path)
            if st.st_mtime_ns == new and st.st_size == size:
                os.utime(path, ns=(st.st_atime_ns, original))
        except OSError:
            pass


def sync():
    color = current_accent()
    if update_thumbnailers(color):
        removed = purge_model_thumbnails()
        log(f"accent {color}: thumbnailers updated, "
            f"{removed} cached model thumbnails removed")
    else:
        log(f"accent {color}: thumbnailers already up to date")


def watch():
    sync()
    with subprocess.Popen(["gsettings", "monitor", SCHEMA, KEY],
                          stdout=subprocess.PIPE, text=True) as proc:
        assert proc.stdout is not None
        for _ in proc.stdout:
            sync()
    sys.exit(proc.returncode or 1)


if __name__ == "__main__":
    if "--remove" in sys.argv[1:]:
        remove_managed()
    elif "--watch" in sys.argv[1:]:
        watch()
    else:
        sync()
