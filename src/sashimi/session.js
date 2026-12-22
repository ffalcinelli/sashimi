// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Talks to render.py: JSON commands on stdin, JSON replies (+ raw frames)
// on stdout. Only `open` and `render` get replies, always in order.

import Gdk from 'gi://Gdk';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {HELPER, ioError, warn} from './common.js';

Gio._promisify(Gio.DataInputStream.prototype, 'read_line_async', 'read_line_finish_utf8');
Gio._promisify(Gio.InputStream.prototype, 'read_bytes_async', 'read_bytes_finish');

const encoder = new TextEncoder();

export class Session {
    #proc;
    #stdin;
    #stdout;
    #pending = [];          // [{cmd, resolve, reject}] in request order
    #cancellable = new Gio.Cancellable();
    #dead = null;           // GLib.Error once the helper is gone

    constructor() {
        const launcher = new Gio.SubprocessLauncher({
            flags: Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE |
                Gio.SubprocessFlags.STDERR_SILENCE,
        });
        if (GLib.getenv('SASHIMI_DEBUG'))
            launcher.set_flags(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
        this.#proc = launcher.spawnv([HELPER]);
        this.#stdin = this.#proc.get_stdin_pipe();
        this.#stdout = new Gio.DataInputStream({
            base_stream: this.#proc.get_stdout_pipe(),
            buffer_size: 1 << 20,
        });
        this.#readLoop().catch(e => this.#die(e));
    }

    /** @returns {Promise<object>} metadata from the helper */
    open(path, color, width, height) {
        return this.#request({cmd: 'open', path, color, width, height});
    }

    /**
     * @param {string} quality 'fast' or 'full'
     * @param {number} scale shrinks this frame only (0 to 1)
     * @returns {Promise<Gdk.Texture>} RGBA texture, bottom row first
     */
    render(quality, scale = 1) {
        return this.#request({cmd: 'render', quality, scale});
    }

    /** False once the helper is gone; a failed request alone doesn't end it. */
    get alive() {
        return this.#dead === null;
    }

    /** Fire-and-forget state change (orbit, pan, zoom, reset, color, resize). */
    send(cmd) {
        if (this.#dead)
            return;
        try {
            this.#stdin.write_all(encoder.encode(`${JSON.stringify(cmd)}\n`), null);
        } catch (e) {
            this.#die(e);
        }
    }

    close() {
        this.#cancellable.cancel();
        try {
            this.#stdin.close(null);
        } catch {}
        this.#proc.force_exit();
        this.#die(ioError('closed', Gio.IOErrorEnum.CANCELLED));
    }

    #request(cmd) {
        if (this.#dead)
            return Promise.reject(this.#dead);
        return new Promise((resolve, reject) => {
            this.#pending.push({cmd: cmd.cmd, resolve, reject});
            this.send(cmd);
        });
    }

    #die(error) {
        if (this.#dead)
            return;
        this.#dead = error instanceof GLib.Error ? error : ioError(`${error}`);
        for (const p of this.#pending.splice(0))
            p.reject(this.#dead);
    }

    async #readLoop() {
        for (;;) {
            const [line] = await this.#stdout.read_line_async(GLib.PRIORITY_DEFAULT, this.#cancellable);
            if (line === null)
                throw ioError('render helper exited');
            const msg = JSON.parse(line);

            if (msg.type === 'frame') {
                const data = await this.#readExactly(msg.height * msg.stride);
                const texture = Gdk.MemoryTexture.new(msg.width, msg.height,
                    Gdk.MemoryFormat.R8G8B8A8, data, msg.stride);
                this.#settle('render', p => p.resolve(texture));
            } else if (msg.type === 'info') {
                this.#settle('open', p => p.resolve(msg));
            } else if (msg.type === 'error') {
                if (msg.fatal)
                    throw ioError(msg.message);
                if (msg.cmd === 'open' || msg.cmd === 'render')
                    this.#settle(msg.cmd, p => p.reject(ioError(msg.message)));
                else
                    warn(`helper: ${msg.cmd ?? '?'}: ${msg.message}`);
            }
        }
    }

    #settle(cmd, fn) {
        const p = this.#pending.shift();
        if (!p || p.cmd !== cmd)
            throw ioError(`protocol error: got reply to ${cmd}, expected ${p?.cmd}`);
        fn(p);
    }

    async #readExactly(size) {
        const chunks = [];
        let got = 0;
        while (got < size) {
            const bytes = await this.#stdout.read_bytes_async(size - got,
                GLib.PRIORITY_DEFAULT, this.#cancellable);
            if (bytes.get_size() === 0)
                throw ioError('render helper exited mid-frame');
            chunks.push(bytes);
            got += bytes.get_size();
        }
        if (chunks.length === 1)
            return chunks[0];
        const all = new Uint8Array(size);
        let offset = 0;
        for (const c of chunks) {
            const arr = c.toArray();
            all.set(arr, offset);
            offset += arr.length;
        }
        return new GLib.Bytes(all);
    }
}
