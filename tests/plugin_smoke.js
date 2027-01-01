// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Smoke test: load the plugin the way sushi does and preview every sample.
// Needs sushi installed (for its plugin API resource), f3d, and a display
// (use xvfb-run in CI).
//
//   gjs -m tests/plugin_smoke.js [PLUGIN_JS]
//
// PLUGIN_JS defaults to ../src/sashimi.js next to this file.

import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';
import 'gi://GioUnix?version=2.0';
import System from 'system';

const here = GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]);
const root = GLib.path_get_dirname(here);
const pluginPath = ARGV[0] ?? `${root}/src/sashimi.js`;
const samples = `${root}/docs/samples`;

const SUSHI_RESOURCES = ['/usr/share/sushi', '/usr/local/share/sushi']
    .map(dir => `${dir}/org.gnome.NautilusPreviewer.src.gresource`)
    .filter(path => GLib.file_test(path, GLib.FileTest.EXISTS));
if (!SUSHI_RESOURCES.length) {
    print('SKIP: sushi is not installed');
    System.exit(77);
}
Gio.Resource.load(SUSHI_RESOURCES[0])._register();

Adw.init();
const plugin = await import(`file://${pluginPath}`);

let failures = 0;
const check = (cond, message) => {
    print(`${cond ? 'ok  ' : 'FAIL'} ${message}`);
    if (!cond)
        failures++;
};

const wait = ms => new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
    resolve();
    return GLib.SOURCE_REMOVE;
}));

/** Show one file; resolves to the renderer once ready (rejects on failure). */
const preview = (name, timeoutMs = 60_000) => new Promise((resolve, reject) => {
    const file = Gio.File.new_for_path(`${samples}/${name}`);
    const info = file.query_info('standard::*,time::*', Gio.FileQueryInfoFlags.NONE, null);
    const renderer = new plugin.Klass(file, info);
    const timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, timeoutMs, () => {
        reject(new Error(`timeout previewing ${name}`));
        return GLib.SOURCE_REMOVE;
    });
    renderer.connect('ready', () => {
        GLib.source_remove(timer);
        resolve(renderer);
    });
    renderer.connect('failed', (_r, error) => {
        GLib.source_remove(timer);
        reject(error);
    });
});

/** Section titles shown in the info card (an overlay child with a _grid). */
const titles = renderer => {
    const card = [...childrenOf(renderer.get_child())].find(c => c._grid);
    return [...childrenOf(card?._grid)]
        .filter(w => w.has_css_class?.('sashimi-section'))
        .map(w => w.get_label());
};

function* childrenOf(widget) {
    for (let c = widget?.get_first_child(); c; c = c.get_next_sibling())
        yield c;
}

/** Kill the render helper(s) this process started. */
const killHelpers = () => {
    const read = path => new TextDecoder().decode(GLib.file_get_contents(path)[1]);
    const [, out] = GLib.spawn_command_line_sync(`ps -o pid= --ppid ${new Gio.Credentials().get_unix_pid()}`);
    const pids = new TextDecoder().decode(out).split(/\s+/).filter(Boolean).filter(pid => {
        try {
            return read(`/proc/${pid}/cmdline`).includes('sashimi/render.py');
        } catch {
            return false;  // ps itself, already gone
        }
    });
    pids.forEach(pid => GLib.spawn_command_line_sync(`kill -9 ${pid}`));
    return pids.length;
};

const until = async (cond, timeoutMs = 30_000) => {
    for (let t = 0; t < timeoutMs && !cond(); t += 100)
        await wait(100);
    return cond();
};

const win = new Gtk.Window({default_width: 800, default_height: 600});

const run = async () => {
    check(plugin.contentTypes.includes('model/stl') && plugin.contentTypes.includes('model/step'),
        'plugin exports content types');

    const expected = {
        'sample-vase.stl': ['Model', 'File'],
        'sample-vase.3mf': ['Model', 'File', 'Print'],
        'sample-bracket.step': ['Model', 'File', 'CAD'],
    };
    for (const [name, sections] of Object.entries(expected)) {
        try {
            const renderer = await preview(name);
            win.set_child(renderer);
            win.present();
            await wait(300);
            const view = renderer.get_child().get_child();
            check(view?.constructor?.name === 'ModelView', `${name}: interactive view`);
            check(JSON.stringify(titles(renderer)) === JSON.stringify(sections),
                `${name}: sections ${titles(renderer).join(', ')}`);
            check(renderer.toolbar?._dims?.get_label()?.endsWith('mm'),
                `${name}: dimensions "${renderer.toolbar?._dims?.get_label()}"`);
            const button = renderer.toolbar._colors;
            check(button.visible === !name.endsWith('.stl'),
                `${name}: colors button ${button.visible ? 'shown' : 'hidden'}`);
            if (button.visible) {
                const modes = [];
                const setOriginalColors = view.setOriginalColors;
                view.setOriginalColors = original => {
                    modes.push(original);
                    setOriginalColors.call(view, original);
                };
                button.active = true;
                button.active = false;
                check(`${modes}` === 'true,false', `${name}: colors button works`);
            }
            renderer.stop();
            renderer.cleanup();
        } catch (e) {
            check(false, `${name}: ${e.message}`);
        }
    }

    // The helper dies: it's replaced once, then the still image takes over.
    try {
        const renderer = await preview('sample-knob.step');
        win.set_child(renderer);
        await wait(500);
        const overlay = renderer.get_child();
        const view = overlay.get_child();
        renderer.toolbar._colors.active = true;
        await wait(300);
        check(killHelpers() === 1, 'recovery: helper killed');
        const sent = [];
        const setOriginalColors = view.setOriginalColors;
        view.setOriginalColors = original => {
            sent.push(original);
            setOriginalColors.call(view, original);
        };
        let frames = 0;
        const queueDraw = view.queue_draw;
        view.queue_draw = () => {
            frames++;
            queueDraw.call(view);
        };
        view.orbit(10);
        check(await until(() => frames > 0) && overlay.get_child() === view,
            'recovery: new helper, new frames');
        check(`${sent}` === 'true', 'recovery: original colors restored');
        await wait(500);
        check(killHelpers() === 1, 'recovery: second helper killed');
        view.orbit(10);
        check(await until(() => overlay.get_child() instanceof Gtk.Picture),
            'recovery: still image after a second death');
        renderer.stop();
        renderer.cleanup();
    } catch (e) {
        check(false, `recovery: ${e.message}`);
    }

    // No local path.
    try {
        const file = Gio.File.new_for_uri('nowhere://host/a.stl');
        const error = await new Promise((resolve, reject) => {
            const renderer = new plugin.Klass(file, new Gio.FileInfo());
            renderer.connect('failed', (_r, e) => resolve(e));
            renderer.connect('ready', () => reject(new Error('became ready')));
        });
        check(error.message.includes('local'), `no local path: "${error.message}"`);
    } catch (e) {
        check(false, `no local path: ${e.message}`);
    }

    // Keyboard shortcuts.
    const items = model => Array.from({length: model.get_n_items()}, (_v, i) => model.get_item(i));
    const shortcuts = renderer => {
        const controller = items(renderer.observe_controllers())
            .find(c => c instanceof Gtk.ShortcutController);
        return Object.fromEntries(items(controller).map(s => [s.trigger.to_string().split('|')[0],
            () => s.action.activate(Gtk.ShortcutActionFlags.EXCLUSIVE, renderer, null)]));
    };
    try {
        const renderer = await preview('sample-vase.stl');
        const view = renderer.get_child().get_child();
        const calls = [];
        for (const name of ['orbit', 'zoom', 'reset'])
            view[name] = (...args) => calls.push(`${name} ${args.map(a => a.toFixed(2)).join(' ')}`.trim());
        const keys = shortcuts(renderer);
        for (const key of ['<Shift>Left', '<Shift>Right', '<Shift>Up', '<Shift>Down', 'plus', 'minus', '0'])
            check(keys[key]?.(), `shortcut ${key}`);
        check(calls.join(', ') === 'orbit 10.00 0.00, orbit -10.00 0.00, orbit 0.00 -10.00, ' +
            'orbit 0.00 10.00, zoom 0.83, zoom 1.20, reset', `shortcuts: ${calls.join(', ')}`);
        const card = [...childrenOf(renderer.get_child())].find(c => c._grid);
        const before = card.visible;
        keys.i();
        check(card.visible === !before && renderer.toolbar.infoActive === !before, 'shortcut i: details');
        if (!card.visible)
            keys.i();
        card._close.emit('clicked');
        check(!card.visible && !renderer.toolbar.infoActive, 'details: close button hides the card');
        keys.i();
        check(card.visible && renderer.toolbar.infoActive, 'details: shown again after closing');
        check(view.accessible_role === Gtk.AccessibleRole.IMG, 'view: image role');
        renderer.stop();
        renderer.cleanup();
    } catch (e) {
        check(false, `shortcuts: ${e.message}`);
    }

    // Still-image fallback.
    GLib.setenv('SASHIMI_DISABLE_INTERACTIVE', '1', true);
    try {
        const renderer = await preview('sample-bracket.step');
        const child = renderer.get_child().get_child();
        check(child instanceof Gtk.Picture && child.get_paintable() !== null,
            'fallback: still image');
        check(titles(renderer).includes('CAD'), 'fallback: metadata via --info');
        check(!renderer.toolbar._colors.visible, 'fallback: no colors button');
        const keys = shortcuts(renderer);
        check(!keys['0']() && keys.i(), 'fallback: only the details shortcut works');
    } catch (e) {
        check(false, `fallback: ${e.message}`);
    }
    GLib.unsetenv('SASHIMI_DISABLE_INTERACTIVE');
};

const loop = GLib.MainLoop.new(null, false);
run().catch(e => check(false, `${e}\n${e.stack}`)).finally(() => loop.quit());
await loop.runAsync();

print(failures ? `${failures} check(s) failed` : 'all checks passed');
System.exit(failures ? 1 : 0);
