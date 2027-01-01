// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// sashimi: interactive 3D model previews for GNOME Files (sushi plugin).
//
// Installed as ~/.local/share/sushi/plugins-1/sashimi.js, next to the
// sashimi/ module directory. Sushi imports every top-level *.js in that
// folder; a module exporting `contentTypes` and `Klass` becomes the
// previewer for those types.
//
// The model is rendered by f3d in a helper process (sashimi/render.py) and
// streamed here frame by frame. If the helper can't run, a still image from
// the f3d CLI is shown instead.

import Adw from 'gi://Adw';
import Gdk from 'gi://Gdk';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk';

import {Renderer, ResizePolicy} from 'resource:///org/gnome/NautilusPreviewer/plugin-api-1.js';

import {F3D, accentHex, ioError, isCancelled, openInF3d, readInfo, warn} from './sashimi/common.js';
import {InfoCard, Toolbar} from './sashimi/info.js';
import {Session} from './sashimi/session.js';
import {pruneCache, renderStatic} from './sashimi/static.js';
import {ModelView} from './sashimi/view.js';

pruneCache();

export const contentTypes = F3D ? [
    'model/stl',
    'model/step',
    'model/3mf',
    'model/iges',
    'model/obj',
    'model/gltf-binary',
    'model/gltf+json',
    'application/vnd.ply',
    'application/vnd.off',
    'application/vnd.brep',
    'application/vnd.xbf',
    'application/x-extension-fcstd',
    'application/vnd.3ds',
    'application/vnd.fbx',
    'application/vnd.dae',
    'application/vnd.drc',
    'model/vrml',
    'application/vnd.usd',
    'application/vnd.usdc',
    'model/vnd.usda',
    'model/vnd.usdz+zip',
] : [];

const KEY_ORBIT_DEG = 10;
const KEY_ZOOM = 1.2;

const guessScale = () => {
    const monitors = Gdk.Display.get_default()?.get_monitors();
    return monitors?.get_n_items() ? monitors.get_item(0).get_scale?.() ?? 1 : 1;
};

export const Klass = class SashimiRenderer extends Adw.Bin {
    static {
        GObject.registerClass({
            Implements: [Renderer],
        }, this);
    }

    #file;
    #fileInfo;
    #overlay;
    #card;
    #toolbar;
    #session = null;
    #view = null;
    #picture = null;
    #restarted = false;     // the helper died once and was replaced

    constructor(file, fileInfo, constructProperties = {}) {
        super(constructProperties);
        this.#file = file;
        this.#fileInfo = fileInfo;

        this.#overlay = new Gtk.Overlay();
        this.set_child(this.#overlay);
        this.#card = new InfoCard({onClose: () => this.#toolbar.toggleInfo()});
        this.#overlay.add_overlay(this.#card);
        this.#toolbar = new Toolbar({
            onReset: () => this.#view?.reset(),
            onToggleColors: active => this.#view?.setOriginalColors(active),
            onToggleInfo: active => this.#card.set_visible(active),
            onOpen: () => openInF3d(this.#file, this),
        });

        Adw.StyleManager.get_default().connect_object('notify::accent-color',
            () => this.#onAccentChanged(), this, GObject.ConnectFlags.DEFAULT);

        this.#addShortcuts();

        this.markInitialized();
        this.#start().catch(e => this.#fail(e));
    }

    /** Keys that sushi doesn't use itself (it has the arrows, f, o, q, Space...). */
    #addShortcuts() {
        // Work wherever the focus is, and before the labels in the details
        // card, which use Shift+Left and Shift+Right to select text.
        const controller = new Gtk.ShortcutController({
            scope: Gtk.ShortcutScope.GLOBAL,
            propagation_phase: Gtk.PropagationPhase.CAPTURE,
        });
        const add = (trigger, callback) => controller.add_shortcut(new Gtk.Shortcut({
            trigger: Gtk.ShortcutTrigger.parse_string(trigger),
            action: Gtk.CallbackAction.new(callback),
        }));
        const addView = (trigger, callback) => add(trigger, () => {
            if (!this.#view)
                return false;
            callback(this.#view);
            return true;
        });
        // Like dragging the model in that direction.
        addView('<Shift>Left|<Shift>KP_Left', view => view.orbit(KEY_ORBIT_DEG, 0));
        addView('<Shift>Right|<Shift>KP_Right', view => view.orbit(-KEY_ORBIT_DEG, 0));
        addView('<Shift>Up|<Shift>KP_Up', view => view.orbit(0, -KEY_ORBIT_DEG));
        addView('<Shift>Down|<Shift>KP_Down', view => view.orbit(0, KEY_ORBIT_DEG));
        addView('plus|equal|KP_Add', view => view.zoom(1 / KEY_ZOOM));
        addView('minus|KP_Subtract', view => view.zoom(KEY_ZOOM));
        addView('0|KP_0', view => view.reset());
        add('i', () => {
            this.#toolbar.toggleInfo();
            return true;
        });
        this.add_controller(controller);
    }

    async #start() {
        if (this.#file.get_path() === null) {
            throw ioError('3D models can only be previewed from a local or mounted folder',
                Gio.IOErrorEnum.NOT_SUPPORTED);
        }
        if (GLib.getenv('SASHIMI_DISABLE_INTERACTIVE') === null) {
            try {
                await this.#startInteractive();
                return;
            } catch (e) {
                if (isCancelled(e) || this.cancellable.is_cancelled())
                    throw e;
                warn(`interactive preview unavailable, showing a still image: ${e.message}`);
                this.#closeSession();
            }
        }
        await this.#startStatic();
    }

    async #startInteractive() {
        const session = new Session();
        this.#session = session;
        const scale = guessScale();
        const size = [Math.round(960 * scale), Math.round(720 * scale)];
        const info = await session.open(this.#file.get_path(), accentHex(), ...size);
        this.#setInfo(info);

        const view = new ModelView(session);
        this.#view = view;
        await new Promise((resolve, reject) => {
            const ids = [
                view.connect('first-frame', () => {
                    ids.forEach(id => view.disconnect(id));
                    resolve();
                }),
                view.connect('render-failed', (_v, error) => {
                    ids.forEach(id => view.disconnect(id));
                    reject(error);
                }),
            ];
            view.start(size);
        });
        view.connect('render-failed', () => this.#recover().catch(e => this.#fail(e)));
        view.setLabel([this.#fileInfo.get_display_name(), this.#toolbar.dimensions]
            .filter(Boolean).join(', '));
        this.#overlay.set_child(view);
        this.#toolbar.setInteractive(true);
        this.markReady();
    }

    /** The helper died during the preview: replace it once, then give up on it. */
    async #recover() {
        if (this.#session?.alive || this.cancellable.is_cancelled())
            return;
        this.#session?.close();
        if (!this.#restarted) {
            this.#restarted = true;
            warn('the render helper died, starting it again');
            try {
                const session = new Session();
                this.#session = session;
                const size = this.#view.renderSize();
                await session.open(this.#file.get_path(), accentHex(), ...size);
                this.#view.setSession(session, size);
                return;
            } catch (e) {
                if (isCancelled(e) || this.cancellable.is_cancelled())
                    throw e;
                warn(`could not restart the render helper: ${e.message}`);
            }
        }
        this.#closeSession();
        await this.#startStatic();
    }

    async #startStatic() {
        this.#view = null;
        const [texture, info] = await Promise.all([
            renderStatic(this.#file, this.#fileInfo, accentHex(), this.cancellable),
            readInfo(this.#file, this.cancellable).catch(e => {
                warn(`metadata unavailable: ${e.message}`);
                return null;
            }),
        ]);
        this.#picture = new Gtk.Picture({
            paintable: texture,
            content_fit: Gtk.ContentFit.CONTAIN,
            alternative_text: this.#fileInfo.get_display_name(),
        });
        this.#overlay.set_child(this.#picture);
        this.#toolbar.setInteractive(false);
        if (info)
            this.#setInfo(info);
        this.markReady();
    }

    #setInfo(info) {
        this.#card.setInfo(info);
        this.#toolbar.setInfo(info);
        this.#card.set_visible(this.#toolbar.infoActive && !!info?.sections?.length);
    }

    #onAccentChanged() {
        const color = accentHex();
        if (this.#view) {
            this.#view.setColor(color);
        } else if (this.#picture) {
            renderStatic(this.#file, this.#fileInfo, color, this.cancellable)
                .then(texture => this.#picture?.set_paintable(texture))
                .catch(e => !isCancelled(e) && warn(e.message));
        }
    }

    #fail(error) {
        if (isCancelled(error))
            return;
        this.markFailed(error instanceof GLib.Error ? error : ioError(`${error}`));
    }

    #closeSession() {
        this.#view?.stop();
        this.#session?.close();
        this.#session = null;
    }

    stop() {
        this.#closeSession();
    }

    cleanup() {
        this.#closeSession();
        this.#picture?.set_paintable(null);
    }

    get toolbar() {
        return this.#toolbar;
    }

    get resizePolicy() {
        return ResizePolicy.SCALED;
    }

    get topBarStyle() {
        return Adw.ToolbarStyle.RAISED_BORDER;
    }
};
