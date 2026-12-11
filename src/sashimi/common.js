// SPDX-License-Identifier: GPL-2.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Shared helpers for the sashimi sushi plugin.

import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GioUnix from 'gi://GioUnix';
import GLib from 'gi://GLib';

Gio._promisify(Gio.Subprocess.prototype, 'communicate_utf8_async', 'communicate_utf8_finish');

export const F3D = GLib.find_program_in_path('f3d');
export const CACHE_DIR = GLib.build_filenamev([GLib.get_user_cache_dir(), 'sashimi']);

/** Path of render.py next to this module (works through install symlinks). */
export const HELPER = GLib.filename_from_uri(
    GLib.Uri.resolve_relative(import.meta.url, 'render.py', GLib.UriFlags.NONE))[0];

export const log = msg => console.log(`sashimi: ${msg}`);
export const warn = msg => console.warn(`sashimi: ${msg}`);

const rgbaToHex = rgba => `#${[rgba.red, rgba.green, rgba.blue]
    .map(c => Math.round(c * 255).toString(16).padStart(2, '0'))
    .join('')}`;

/** The GNOME accent color as #rrggbb. */
export const accentHex = () => {
    const manager = Adw.StyleManager.get_default();
    return rgbaToHex(Adw.AccentColor.to_rgba(manager.get_accent_color()));
};

/** Metadata only (no rendering), for the static fallback. */
export const readInfo = async (file, cancellable) => {
    const proc = Gio.Subprocess.new([HELPER, '--info', file.get_path()],
        Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
    const [stdout] = await proc.communicate_utf8_async(null, cancellable);
    return JSON.parse(stdout);
};

export const openInF3d = (file, widget) => {
    try {
        const app = GioUnix.DesktopAppInfo.new('f3d.desktop');
        if (app)
            app.launch([file], widget.get_display().get_app_launch_context());
        else
            Gio.Subprocess.new([F3D, file.get_path()], Gio.SubprocessFlags.NONE);
    } catch (e) {
        warn(`failed to launch f3d: ${e.message}`);
    }
};

export const ioError = (message, code = Gio.IOErrorEnum.FAILED) =>
    new GLib.Error(Gio.IOErrorEnum, code, message);

export const isCancelled = e =>
    e instanceof GLib.Error && e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED);
