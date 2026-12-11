// SPDX-License-Identifier: GPL-2.0-or-later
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
] : [];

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
    #content;
    #card;
    #toolbar;
    #session = null;
    #view = null;
    #picture = null;

    constructor(file, fileInfo, constructProperties = {}) {
        super(constructProperties);
        this.#file = file;
        this.#fileInfo = fileInfo;

        // [ 3D view | details panel ]: the panel sits beside the model so it
        // never covers it; hiding it gives the view the full width.
        this.#content = new Adw.Bin({hexpand: true, vexpand: true});
        this.#card = new InfoCard();
        const box = new Gtk.Box();
        box.append(this.#content);
        box.append(this.#card);
        this.set_child(box);
        this.#toolbar = new Toolbar({
            onReset: () => this.#view?.reset(),
            onToggleInfo: active => this.#card.set_visible(active),
            onOpen: () => openInF3d(this.#file, this),
        });

        Adw.StyleManager.get_default().connect_object('notify::accent-color',
            () => this.#onAccentChanged(), this, GObject.ConnectFlags.DEFAULT);

        this.markInitialized();
        this.#start().catch(e => this.#fail(e));
    }

    async #start() {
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
        this.#content.set_child(view);
        this.#toolbar.setInteractive(true);
        this.markReady();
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
        });
        this.#content.set_child(this.#picture);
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
