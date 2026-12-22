// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// ModelView: shows frames streamed by the render helper and turns pointer
// gestures into camera commands. Renders fast frames while you interact and
// one full-quality frame once you stop.

import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Graphene from 'gi://Graphene';
import Gtk from 'gi://Gtk';

import {isCancelled, warn} from './common.js';

const ORBIT_DEG_PER_PX = 0.4;
const ZOOM_STEP = 1.12;           // per scroll notch
const SETTLE_MS = 200;            // idle time before the full-quality frame
const MAX_PIXELS = 4_000_000;     // cap on render size (device pixels)
const SLOW_FRAME_MS = 33;         // fast frames slower than this get smaller...
const QUICK_FRAME_MS = 20;        // ...and quicker than this, larger again
const MIN_FAST_SCALE = 0.35;

export class ModelView extends Gtk.Widget {
    static {
        GObject.registerClass({
            Signals: {'first-frame': {}, 'render-failed': {param_types: [GObject.TYPE_JSOBJECT]}},
        }, this);
    }

    #session;
    #texture = null;
    #busy = false;                // a render request is in flight
    #dirty = null;                // null | 'fast' | 'full': what to render next
    #settleId = 0;
    #size = [0, 0];               // last size sent to the helper
    #dragMode = null;             // 'orbit' | 'pan'
    #lastDrag = [0, 0];
    #pinchScale = 1;
    #gotFirst = false;
    #failed = false;              // the helper died; waiting for setSession()
    #fastScale = 1;               // size of fast frames, adapted to their speed
    #lastQuality = null;
    #originalColors = false;

    constructor(session) {
        super({hexpand: true, vexpand: true, focusable: false,
            accessible_role: Gtk.AccessibleRole.IMG});
        this.set_cursor_from_name('grab');
        this.#session = session;

        const drag = new Gtk.GestureDrag({button: 0});
        drag.connect('drag-begin', (g, _x, _y) => {
            const button = g.get_current_button();
            const shift = (g.get_current_event_state() & 1 /* SHIFT_MASK */) !== 0;
            this.#dragMode = button === 2 || button === 3 || shift ? 'pan' : 'orbit';
            this.#lastDrag = [0, 0];
            this.set_cursor_from_name(this.#dragMode === 'pan' ? 'move' : 'grabbing');
        });
        drag.connect('drag-update', (_g, ox, oy) => {
            const dx = ox - this.#lastDrag[0], dy = oy - this.#lastDrag[1];
            this.#lastDrag = [ox, oy];
            if (this.#dragMode === 'pan') {
                this.#session.send({cmd: 'pan', fx: dx / this.get_width(), fy: dy / this.get_height()});
            } else {
                this.#session.send({cmd: 'orbit', azimuth: -dx * ORBIT_DEG_PER_PX,
                    elevation: dy * ORBIT_DEG_PER_PX});
            }
            this.#request('fast');
        });
        drag.connect('drag-end', () => {
            this.#dragMode = null;
            this.set_cursor_from_name('grab');
        });
        this.add_controller(drag);

        const scroll = new Gtk.EventControllerScroll({
            flags: Gtk.EventControllerScrollFlags.VERTICAL,
        });
        scroll.connect('scroll', (_c, _dx, dy) => {
            this.zoom(Math.pow(ZOOM_STEP, dy));
            return true;
        });
        this.add_controller(scroll);

        const pinch = new Gtk.GestureZoom();
        pinch.connect('begin', () => {
            this.#pinchScale = 1;
        });
        pinch.connect('scale-changed', (_g, scale) => {
            this.zoom(this.#pinchScale / scale);
            this.#pinchScale = scale;
        });
        this.add_controller(pinch);

        const click = new Gtk.GestureClick();
        click.connect('pressed', (_g, nPress) => {
            if (nPress === 2)
                this.reset();
        });
        this.add_controller(click);
    }

    /** What screen readers say about the picture. */
    setLabel(label) {
        this.update_property([Gtk.AccessibleProperty.LABEL], [label]);
    }

    /** Turn the camera (degrees). */
    orbit(azimuth, elevation = 0) {
        this.#session.send({cmd: 'orbit', azimuth, elevation});
        this.#request('fast');
    }

    zoom(factor) {
        this.#session.send({cmd: 'zoom', factor});
        this.#request('fast');
    }

    reset() {
        this.#session.send({cmd: 'reset'});
        this.#request('fast');
    }

    setColor(color) {
        this.#session.send({cmd: 'color', color});
        this.#request('full');
    }

    /** Show the colors stored in the file, or the accent color. */
    setOriginalColors(original) {
        this.#originalColors = original;
        this.#session.send({cmd: 'coloring', mode: original ? 'original' : 'accent'});
        this.#request('full');
    }

    /** Device-pixel size to render at for the current allocation. */
    renderSize() {
        const scale = this.get_native()?.get_surface()?.get_scale() ?? this.get_scale_factor();
        const w = Math.max(1, this.get_width()) * scale;
        const h = Math.max(1, this.get_height()) * scale;
        const k = Math.min(1, Math.sqrt(MAX_PIXELS / (w * h)));
        return [Math.round(w * k), Math.round(h * k)];
    }

    vfunc_size_allocate(_width, _height, _baseline) {
        if (this.#gotFirst)
            this.#syncSize();
    }

    #syncSize() {
        if (this.get_width() <= 1 || this.get_height() <= 1)
            return;  // not allocated yet; size_allocate will call us again
        const [w, h] = this.renderSize();
        if (w !== this.#size[0] || h !== this.#size[1]) {
            this.#size = [w, h];
            this.#session.send({cmd: 'resize', width: w, height: h});
            this.#request('fast');
        }
    }

    /** Carry on with a new helper that has the model open at `size`. */
    setSession(session, size) {
        this.#session = session;
        this.#size = size;
        this.#busy = false;
        this.#failed = false;
        if (this.#originalColors)
            this.setOriginalColors(true);
        this.#request('full');
        this.#syncSize();
    }

    /** Start rendering; the helper must already have the model open. */
    start(initialSize) {
        this.#size = initialSize;
        this.#request('full');
    }

    vfunc_measure(orientation) {
        // Natural 960×720: sushi scales it to fit the screen (ResizePolicy.SCALED).
        return [1, orientation === Gtk.Orientation.HORIZONTAL ? 960 : 720, -1, -1];
    }

    vfunc_snapshot(snapshot) {
        if (!this.#texture)
            return;
        const w = this.get_width(), h = this.get_height();
        const tw = this.#texture.get_width(), th = this.#texture.get_height();
        // Fit (contain) – the texture may lag behind a resize for a frame.
        const k = Math.min(w / tw, h / th);
        const dw = tw * k, dh = th * k;
        const x = (w - dw) / 2, y = (h - dh) / 2;
        // f3d frames are bottom row first: flip vertically.
        snapshot.save();
        snapshot.translate(new Graphene.Point({x, y: y + dh}));
        snapshot.scale(1, -1);
        snapshot.append_texture(this.#texture, new Graphene.Rect({
            origin: new Graphene.Point({x: 0, y: 0}),
            size: new Graphene.Size({width: dw, height: dh}),
        }));
        snapshot.restore();
    }

    stop() {
        if (this.#settleId) {
            GLib.source_remove(this.#settleId);
            this.#settleId = 0;
        }
        this.#dirty = null;
    }

    #request(quality) {
        // 'full' wins over 'fast' if both are pending.
        this.#dirty = this.#dirty === 'full' ? 'full' : quality;
        if (quality === 'fast')
            this.#armSettle();
        this.#pump();
    }

    #adaptScale(ms) {
        if (ms > SLOW_FRAME_MS)
            this.#fastScale *= Math.max(0.7, Math.sqrt(SLOW_FRAME_MS / ms));
        else if (ms < QUICK_FRAME_MS)
            this.#fastScale *= 1.1;
        this.#fastScale = Math.min(1, Math.max(MIN_FAST_SCALE, this.#fastScale));
    }

    #armSettle() {
        if (this.#settleId)
            GLib.source_remove(this.#settleId);
        this.#settleId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            this.#settleId = 0;
            this.#request('full');
            return GLib.SOURCE_REMOVE;
        });
    }

    #pump() {
        if (this.#busy || !this.#dirty || this.#failed)
            return;
        const session = this.#session;
        const quality = this.#dirty;
        this.#dirty = null;
        this.#busy = true;
        const start = GLib.get_monotonic_time();
        session.render(quality, quality === 'fast' ? this.#fastScale : 1).then(texture => {
            if (session !== this.#session)
                return;
            // The first fast frame after a full one also pays for the switch.
            if (quality === 'fast' && this.#lastQuality === 'fast')
                this.#adaptScale((GLib.get_monotonic_time() - start) / 1000);
            this.#lastQuality = quality;
            this.#texture = texture;
            this.queue_draw();
            if (!this.#gotFirst) {
                this.#gotFirst = true;
                this.emit('first-frame');
                this.#syncSize();  // the first frame used a guessed size
            }
        }).catch(e => {
            if (session !== this.#session)
                return;
            this.#dirty = null;
            this.#failed = !session.alive;
            if (!isCancelled(e)) {
                warn(`render failed: ${e.message}`);
                this.emit('render-failed', e);
            }
        }).finally(() => {
            if (session !== this.#session)
                return;
            this.#busy = false;
            this.#pump();
        });
    }
}
