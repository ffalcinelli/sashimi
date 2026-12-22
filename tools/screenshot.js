// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// Render documentation screenshots of the plugin in a window that mimics
// sushi's (header bar + floating toolbar), without needing a screen grab.
//
//   gjs -m tools/screenshot.js MODEL OUT.png [--light|--dark] [--no-info] [--original]
//                               [--frames N --step DEG]   (writes OUT-00.png…)

import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';
import 'gi://GioUnix?version=2.0';
import System from 'system';

const args = [...ARGV];
const flag = name => {
    const i = args.indexOf(name);
    if (i < 0)
        return false;
    args.splice(i, 1);
    return true;
};
const option = (name, fallback) => {
    const i = args.indexOf(name);
    if (i < 0)
        return fallback;
    const [, value] = args.splice(i, 2);
    return value;
};

const light = flag('--light');
flag('--dark');
const noInfo = flag('--no-info');
const original = flag('--original');  // the file's own colors
const frames = Number(option('--frames', 0));
const step = Number(option('--step', 10));
const width = Number(option('--width', 960));
const height = Number(option('--height', 760));
const [model, out] = args;
if (!model || !out) {
    printerr('usage: screenshot.js MODEL OUT.png [--light] [--no-info] [--original] [--frames N --step DEG]');
    System.exit(2);
}

const here = GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]);
Gio.Resource.load('/usr/share/sushi/org.gnome.NautilusPreviewer.src.gresource')._register();
Adw.init();
Adw.StyleManager.get_default().set_color_scheme(
    light ? Adw.ColorScheme.FORCE_LIGHT : Adw.ColorScheme.FORCE_DARK);
const plugin = await import(`file://${here}/../src/sashimi.js`);

const wait = ms => new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
    resolve();
    return GLib.SOURCE_REMOVE;
}));

const file = Gio.File.new_for_path(model);
const info = file.query_info('standard::*,time::*', Gio.FileQueryInfoFlags.NONE, null);
const renderer = new plugin.Klass(file, info);

const win = new Adw.Window({default_width: width, default_height: height});
const view = new Adw.ToolbarView({top_bar_style: Adw.ToolbarStyle.RAISED_BORDER});
const header = new Adw.HeaderBar({
    title_widget: new Adw.WindowTitle({title: file.get_basename()}),
});
header.pack_start(new Gtk.Button({icon_name: 'view-fullscreen-symbolic'}));
view.add_top_bar(header);
const overlay = new Gtk.Overlay({css_classes: ['background']});  // window bg, as in sushi
view.set_content(overlay);
win.set_content(view);

const save = async path => {
    await wait(100);
    const snapshot = new Gtk.Snapshot();
    new Gtk.WidgetPaintable({widget: view}).snapshot(snapshot, view.get_width(), view.get_height());
    const texture = win.get_renderer().render_texture(snapshot.to_node(), null);
    texture.save_to_png(path);
    print(`wrote ${path}`);
};

const loop = GLib.MainLoop.new(null, false);
renderer.connect('failed', (_r, e) => {
    printerr(`preview failed: ${e.message}`);
    loop.quit();
});
renderer.connect('ready', async () => {
    try {
        overlay.set_child(renderer);
        const toolbar = renderer.toolbar;
        toolbar.margin_bottom = 18;
        overlay.add_overlay(toolbar);
        if (noInfo)
            toolbar._info.set_active(false);
        if (original)
            toolbar._colors.set_active(true);
        win.present();
        await wait(1500);
        if (frames) {
            const modelView = renderer.get_child().get_child();
            const stem = out.replace(/\.png$/, '');
            for (let i = 0; i < frames; i++) {
                await save(`${stem}-${String(i).padStart(2, '0')}.png`);
                modelView.orbit(step, 0);
                await wait(450);  // fast frame + settle + full-quality frame
            }
        } else {
            await save(out);
        }
    } catch (e) {
        printerr(`${e}\n${e.stack}`);
    }
    loop.quit();
});
await loop.runAsync();
System.exit(0);
