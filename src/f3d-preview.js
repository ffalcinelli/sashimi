// SPDX-License-Identifier: GPL-2.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Sushi (GNOME Files previewer) plugin: render 3D models with f3d.
//
// Installed as ~/.local/share/sushi/plugins-1/f3d-preview.js (symlink).
// The model is drawn in the GNOME accent color on a transparent background,
// so it follows both the accent and the light/dark style.

import Adw from 'gi://Adw';
import Gdk from 'gi://Gdk';
import Gio from 'gi://Gio';
import GioUnix from 'gi://GioUnix';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk';

import {Renderer, ResizePolicy} from 'resource:///org/gnome/NautilusPreviewer/plugin-api-1.js';

Gio._promisify(Gio.Subprocess.prototype, 'wait_check_async', 'wait_check_finish');

const F3D = GLib.find_program_in_path('f3d');
const RESOLUTION = '1600,1200';
const CACHE_DIR = GLib.build_filenamev([GLib.get_user_cache_dir(), 'sushi-f3d']);
const CACHE_MAX_AGE_SECONDS = 30 * 24 * 3600;

export const contentTypes = F3D ? [
    'model/stl',
    'model/step',
    'model/3mf',
    'model/iges',
    'model/obj',
    'model/gltf-binary',
    'model/gltf+json',
    'application/vnd.ply',
] : [];

const pruneCache = () => {
    try {
        const dir = Gio.File.new_for_path(CACHE_DIR);
        const now = GLib.get_real_time() / 1_000_000;
        const enumerator = dir.enumerate_children('standard::name,time::modified',
            Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
        for (const info of enumerator) {
            const mtime = info.get_attribute_uint64('time::modified');
            if (now - mtime > CACHE_MAX_AGE_SECONDS)
                enumerator.get_child(info).delete(null);
        }
    } catch (e) {
        if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
            console.warn(`f3d-preview: cache pruning failed: ${e.message}`);
    }
};
pruneCache();

const rgbaToHex = rgba => '#' + [rgba.red, rgba.green, rgba.blue]
    .map(c => Math.round(c * 255).toString(16).padStart(2, '0'))
    .join('');

const accentHex = () => {
    const manager = Adw.StyleManager.get_default();
    return rgbaToHex(Adw.AccentColor.to_rgba(manager.get_accent_color()));
};

const cachePathFor = (file, fileInfo, color) => {
    const key = [
        file.get_uri(),
        fileInfo.get_modification_date_time()?.to_unix() ?? 0,
        fileInfo.get_size(),
        color,
        RESOLUTION,
    ].join('|');
    const hash = GLib.compute_checksum_for_string(GLib.ChecksumType.SHA256, key, -1);
    return GLib.build_filenamev([CACHE_DIR, `${hash}.png`]);
};

export const Klass = class F3dRenderer extends Gtk.Picture {
    static {
        GObject.registerClass({
            Implements: [Renderer],
        }, this);
    }

    #file;
    #fileInfo;
    #process = null;
    #renderCancellable = null;
    #toolbar = null;

    constructor(file, fileInfo, constructProperties = {}) {
        super({
            ...constructProperties,
            content_fit: Gtk.ContentFit.SCALE_DOWN,
            halign: Gtk.Align.CENTER,
            valign: Gtk.Align.CENTER,
        });

        this.#file = file;
        this.#fileInfo = fileInfo;

        const click = new Gtk.GestureClick();
        click.connect('pressed', (_gesture, numClicks) => {
            if (numClicks === 2)
                this.activate_action('win.fullscreen', null);
        });
        this.add_controller(click);

        Adw.StyleManager.get_default().connect_object('notify::accent-color',
            () => this.#render().catch(e => this.#onRenderError(e)),
            this, GObject.ConnectFlags.DEFAULT);

        this.markInitialized();
        this.#render()
            .then(() => this.markReady())
            .catch(e => this.#onRenderError(e));
    }

    #onRenderError(error) {
        if (error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
            return;
        this.markFailed(error instanceof GLib.Error ? error
            : new GLib.Error(Gio.IOErrorEnum, Gio.IOErrorEnum.FAILED, `${error}`));
    }

    async #render() {
        // Abort a render still in progress (e.g. accent changed mid-render).
        this.#renderCancellable?.cancel();
        const cancellable = new Gio.Cancellable();
        this.#renderCancellable = cancellable;
        const outer = this.cancellable.connect(() => cancellable.cancel());

        try {
            const color = accentHex();
            const path = cachePathFor(this.#file, this.#fileInfo, color);
            if (!GLib.file_test(path, GLib.FileTest.EXISTS))
                await this.#runF3d(color, path, cancellable);

            if (cancellable.is_cancelled())
                return;
            const texture = Gdk.Texture.new_from_filename(path);
            this._texture = texture;
            this.set_paintable(texture);
            this.queue_resize();
        } finally {
            this.cancellable.disconnect(outer);
            if (this.#renderCancellable === cancellable)
                this.#renderCancellable = null;
        }
    }

    async #runF3d(color, path, cancellable) {
        GLib.mkdir_with_parents(CACHE_DIR, 0o700);
        const tmp = `${path}.${GLib.random_int()}.tmp.png`;
        const argv = [
            F3D,
            '--config=thumbnail',
            '--no-background=true',
            `--color=${color}`,
            '--roughness=0.35',
            '--metallic=0.15',
            '--ambient-occlusion=true',
            '--light-intensity=1.3',
            '--max-size=500',
            '--verbose=quiet',
            `--resolution=${RESOLUTION}`,
            `--output=${tmp}`,
            this.#file.get_path(),
        ];

        const process = Gio.Subprocess.new(argv,
            Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE);
        this.#process = process;
        const killId = cancellable.connect(() => process.force_exit());

        try {
            await process.wait_check_async(cancellable);
            if (!GLib.file_test(tmp, GLib.FileTest.EXISTS))
                throw new Error('f3d produced no image');
            Gio.File.new_for_path(tmp).move(Gio.File.new_for_path(path),
                Gio.FileCopyFlags.OVERWRITE, null, null);
        } catch (e) {
            if (cancellable.is_cancelled())
                throw new GLib.Error(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED, 'cancelled');
            let stderr = '';
            try {
                stderr = process.get_stderr_pipe()?.read_bytes(4096, null)?.toArray() ?? '';
                stderr = new TextDecoder().decode(stderr).trim();
            } catch {}
            throw new GLib.Error(Gio.IOErrorEnum, Gio.IOErrorEnum.FAILED,
                `f3d could not render this model${stderr ? `: ${stderr}` : ''}`);
        } finally {
            cancellable.disconnect(killId);
            this.#process = null;
            try {
                Gio.File.new_for_path(tmp).delete(null);
            } catch {}
        }
    }

    #openInF3d() {
        const app = GioUnix.DesktopAppInfo.new('f3d.desktop');
        const ctx = this.get_display().get_app_launch_context();
        try {
            if (app)
                app.launch([this.#file], ctx);
            else
                Gio.Subprocess.new([F3D, this.#file.get_path()], Gio.SubprocessFlags.NONE);
        } catch (e) {
            console.error(`f3d-preview: failed to launch f3d: ${e.message}`);
        }
    }

    stop() {
        this.#renderCancellable?.cancel();
        this.#process?.force_exit();
    }

    cleanup() {
        this.set_paintable(null);
    }

    get toolbar() {
        if (this.#toolbar)
            return this.#toolbar;

        const button = new Gtk.Button({
            icon_name: 'object-rotate-right-symbolic',
            tooltip_text: 'Open in f3d (rotate, zoom)',
            css_classes: ['circular', 'flat'],
        });
        button.update_property([Gtk.AccessibleProperty.LABEL], ['Open in f3d']);
        button.connect('clicked', () => this.#openInF3d());

        this.#toolbar = new Gtk.Box({
            halign: Gtk.Align.CENTER,
            valign: Gtk.Align.END,
            spacing: 18,
            css_classes: ['osd', 'pill-osd'],
        });
        this.#toolbar.append(button);
        return this.#toolbar;
    }

    vfunc_measure(orientation, _forSize) {
        const scale = this.#fractionalScale();
        const size = orientation === Gtk.Orientation.VERTICAL
            ? this._texture?.get_height() ?? 1200
            : this._texture?.get_width() ?? 1600;
        return [1, size / scale, -1, -1];
    }

    #fractionalScale() {
        const surface = this.get_native()?.get_surface();
        return surface?.get_scale() ?? 1;
    }

    get resizePolicy() {
        return ResizePolicy.SCALED;
    }

    get topBarStyle() {
        return Adw.ToolbarStyle.RAISED_BORDER;
    }
};
