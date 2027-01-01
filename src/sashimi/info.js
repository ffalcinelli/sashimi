// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Fabio Falcinelli
//
// The OSD toolbar (revealed by sushi on hover) and the metadata card shown
// over the preview.

import Gdk from 'gi://Gdk';
import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk';
import Pango from 'gi://Pango';

const CSS = `
.sashimi-card {
    border-radius: 12px;
    padding: 12px 16px;
}
.sashimi-card .sashimi-section {
    font-weight: bold;
    margin-top: 10px;
}
.sashimi-card .sashimi-section.first {
    margin-top: 0;
}
.sashimi-card .sashimi-close {
    min-width: 24px;
    min-height: 24px;
    padding: 0;
    margin: -4px -8px 0 8px;
}
`;

let cssLoaded = false;
const loadCss = () => {
    if (cssLoaded)
        return;
    const provider = new Gtk.CssProvider();
    provider.load_from_string(CSS);
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION);
    cssLoaded = true;
};

const osdButton = (icon, tooltip, Klass = Gtk.Button) => {
    const button = new Klass({
        icon_name: icon,
        tooltip_text: tooltip,
        css_classes: ['circular', 'flat'],
        valign: Gtk.Align.CENTER,
    });
    button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip]);
    return button;
};

/** Floating card listing the metadata sections returned by render.py. */
export class InfoCard extends Gtk.Box {
    static {
        GObject.registerClass(this);
    }

    constructor({onClose}) {
        loadCss();
        super({
            halign: Gtk.Align.END,
            valign: Gtk.Align.START,
            margin_top: 12,
            margin_end: 12,
            margin_bottom: 72,
            visible: false,
            css_classes: ['osd', 'sashimi-card'],
        });
        this._grid = new Gtk.Grid({column_spacing: 16, row_spacing: 4});
        this.append(new Gtk.ScrolledWindow({
            hscrollbar_policy: Gtk.PolicyType.NEVER,
            propagate_natural_height: true,
            propagate_natural_width: true,
            max_content_height: 520,
            child: this._grid,
        }));

        // Next to the scrolled part, so that it stays put and covers nothing.
        this._close = osdButton('window-close-symbolic', 'Hide details (I)');
        this._close.add_css_class('sashimi-close');
        this._close.set_valign(Gtk.Align.START);
        this._close.set_focus_on_click(false);
        this._close.connect('clicked', onClose);
        this.append(this._close);
    }

    setInfo(info) {
        let child;
        while ((child = this._grid.get_first_child()))
            this._grid.remove(child);

        let row = 0;
        (info?.sections ?? []).forEach((section, i) => {
            const title = new Gtk.Label({
                label: section.title,
                xalign: 0,
                css_classes: ['sashimi-section', ...(i === 0 ? ['first'] : [])],
            });
            this._grid.attach(title, 0, row++, 2, 1);
            for (const [key, value] of section.rows) {
                this._grid.attach(new Gtk.Label({
                    label: key, xalign: 1, yalign: 0, css_classes: ['dim-label'],
                }), 0, row, 1, 1);
                this._grid.attach(new Gtk.Label({
                    label: value,
                    xalign: 0,
                    yalign: 0,
                    wrap: true,
                    wrap_mode: Pango.WrapMode.WORD_CHAR,
                    max_width_chars: 36,
                    selectable: true,
                    css_classes: key === 'Dimensions' || key === 'Triangles' ? ['numeric'] : [],
                }), 1, row++, 1, 1);
            }
        });
    }
}

/** OSD pill: reset view · dimensions · colors toggle · info toggle · open in f3d. */
export class Toolbar extends Gtk.Box {
    static {
        GObject.registerClass(this);
    }

    constructor({onReset, onToggleColors, onToggleInfo, onOpen}) {
        super({
            halign: Gtk.Align.CENTER,
            valign: Gtk.Align.END,
            spacing: 6,
            css_classes: ['osd', 'pill-osd'],
        });

        this._reset = osdButton('zoom-fit-best-symbolic', 'Reset view (0 or double-click)');
        this._reset.connect('clicked', onReset);
        this.append(this._reset);

        this._dims = new Gtk.Label({
            css_classes: ['numeric'],
            margin_start: 6,
            margin_end: 6,
            visible: false,
        });
        this.append(this._dims);

        this._hasColors = false;
        this._colors = osdButton('preferences-color-symbolic', 'Original colors', Gtk.ToggleButton);
        this._colors.connect('toggled', b => onToggleColors(b.get_active()));
        this._colors.set_visible(false);
        this.append(this._colors);

        this._info = osdButton('dialog-information-symbolic', 'Show or hide details (I)', Gtk.ToggleButton);
        this._info.set_active(true);  // details are shown by default
        this._info.connect('toggled', b => onToggleInfo(b.get_active()));
        this.append(this._info);

        const open = osdButton('window-new-symbolic', 'Open in f3d');
        open.connect('clicked', onOpen);
        this.append(open);
    }

    setInfo(info) {
        const dims = info?.sections?.[0]?.rows?.find(([k]) => k === 'Dimensions')?.[1];
        this._dims.set_label(dims ?? '');
        this._dims.set_visible(!!dims);
        this._hasColors = !!info?.colors;
    }

    setInteractive(interactive) {
        this._reset.set_visible(interactive);
        this._colors.set_visible(interactive && this._hasColors);
    }

    get dimensions() {
        return this._dims.get_label();
    }

    toggleInfo() {
        this._info.set_active(!this._info.get_active());
    }

    get infoActive() {
        return this._info.get_active();
    }
}
