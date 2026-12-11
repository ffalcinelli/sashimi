// SPDX-License-Identifier: GPL-2.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Static fallback: a single `f3d --output` render, cached on disk. Used when
// the interactive helper can't run (e.g. f3d built without Python bindings).

import Gdk from 'gi://Gdk';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {CACHE_DIR, F3D, ioError, warn} from './common.js';

Gio._promisify(Gio.Subprocess.prototype, 'wait_check_async', 'wait_check_finish');

const RESOLUTION = '1600,1200';
const CACHE_VERSION = 2;  // bump when the render options change
const CACHE_MAX_AGE_SECONDS = 30 * 24 * 3600;

export const pruneCache = () => {
    try {
        const dir = Gio.File.new_for_path(CACHE_DIR);
        const now = GLib.get_real_time() / 1_000_000;
        const enumerator = dir.enumerate_children('standard::name,time::modified',
            Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
        for (const info of enumerator) {
            if (now - info.get_attribute_uint64('time::modified') > CACHE_MAX_AGE_SECONDS)
                enumerator.get_child(info).delete(null);
        }
    } catch (e) {
        if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
            warn(`cache pruning failed: ${e.message}`);
    }
};

const cachePathFor = (file, fileInfo, color) => {
    const key = [
        file.get_uri(),
        fileInfo.get_modification_date_time()?.to_unix() ?? 0,
        fileInfo.get_size(),
        color,
        RESOLUTION,
        CACHE_VERSION,
    ].join('|');
    const hash = GLib.compute_checksum_for_string(GLib.ChecksumType.SHA256, key, -1);
    return GLib.build_filenamev([CACHE_DIR, `${hash}.png`]);
};

/** Render (or load from cache) a still image; resolves to a Gdk.Texture. */
export const renderStatic = async (file, fileInfo, color, cancellable) => {
    const path = cachePathFor(file, fileInfo, color);
    if (!GLib.file_test(path, GLib.FileTest.EXISTS)) {
        GLib.mkdir_with_parents(CACHE_DIR, 0o700);
        const tmp = `${path}.${GLib.random_int()}.tmp.png`;
        const proc = Gio.Subprocess.new([
            F3D, '--config=thumbnail', '--no-background=true', `--color=${color}`,
            // the STEP/IGES thumbnail config shows file colors; we want the accent
            '--coloring-mode=material',
            '--roughness=0.35', '--metallic=0.15', '--ambient-occlusion=true',
            '--light-intensity=1.3', '--max-size=500', '--verbose=quiet',
            `--resolution=${RESOLUTION}`, `--output=${tmp}`, file.get_path(),
        ], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
        const killId = cancellable.connect(() => proc.force_exit());
        try {
            await proc.wait_check_async(cancellable);
            Gio.File.new_for_path(tmp).move(Gio.File.new_for_path(path),
                Gio.FileCopyFlags.OVERWRITE, null, null);
        } catch (e) {
            if (cancellable.is_cancelled())
                throw ioError('cancelled', Gio.IOErrorEnum.CANCELLED);
            throw ioError(`f3d could not render this model (${e.message})`);
        } finally {
            cancellable.disconnect(killId);
            try {
                Gio.File.new_for_path(tmp).delete(null);
            } catch {}
        }
    }
    return Gdk.Texture.new_from_filename(path);
};
