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
            renderer.stop();
            renderer.cleanup();
        } catch (e) {
            check(false, `${name}: ${e.message}`);
        }
    }

    // Still-image fallback.
    GLib.setenv('SASHIMI_DISABLE_INTERACTIVE', '1', true);
    try {
        const renderer = await preview('sample-bracket.step');
        const child = renderer.get_child().get_child();
        check(child instanceof Gtk.Picture && child.get_paintable() !== null,
            'fallback: still image');
        check(titles(renderer).includes('CAD'), 'fallback: metadata via --info');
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
