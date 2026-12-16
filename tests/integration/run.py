#!/usr/bin/env python3
"""Integration tests: boot isolated Cinnamon sessions on a dummy Xorg and exercise Vitrin.

Every scenario gets its own HOME, D-Bus session and X server, so the desktop running the tests is
never touched. Requires Xorg's dummy video driver (xserver-xorg-video-dummy), python3-gi and
python3-pil.

    tests/integration/run.py              run every scenario
    tests/integration/run.py NAME...      run some scenarios
    tests/integration/run.py --list       list scenarios
"""
import argparse
import functools
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from gi.repository import Gio, GLib
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UUID = 'vitrin'
ROUNDED_CORNERS = 'RoundedCorners@klangman'
FILES = Path(os.environ.get('VITRIN_SRC') or ROOT / 'src')
OUT = Path(os.environ.get('VITRIN_OUT') or HERE / 'out')
HIDE_DELAY = 1000

DEFAULTS = dict(res=(1920, 1080), scale=1, height=40, panels={1: 'bottom'}, autohide='false',
                show_desktop=True, wallpaper='color', cinnamon_theme=None, settings={})

SCENARIOS = {
    '1080p-glass': dict(lifecycle=True, menu=True, menu_independent=True, popups=True, stacking=True, fullscreen=True),
    '1080p-mint-x': dict(cinnamon_theme='Mint-X'),
    '768p-theme-small': dict(res=(1366, 768), height=24, show_desktop=False, menu=True, settings={'background': 'theme'}, popups=True),
    '1440p-top-tall': dict(res=(2560, 1440), height=56, panels={1: 'top'}, menu=True),
    '4k-hidpi-autohide': dict(res=(3840, 2160), scale=2, height=45, autohide='intel', menu=True),
    '1080p-left-vertical': dict(panels={1: 'left'}, height=48, menu=True, popups=True),
    '1080p-right-vertical': dict(panels={1: 'right'}, height=48, menu=True),
    '1080p-side-margins': dict(margin_clicks=True, settings={'gap': 16, 'side-margin': 300, 'radius': 20}),
    '1080p-two-panels': dict(panels={1: 'bottom', 2: 'top'}),
    '1080p-features-off': dict(autohide='intel', settings={'edge-buttons': False, 'instant-hide': False, 'round-menu': False}),
    '1080p-dark-no-padding': dict(wallpaper='dark', settings={'inner-padding': 0}),
    '1080p-white': dict(wallpaper='white', menu=True, popups=True),
    '1080p-dark-timing': dict(wallpaper='dark', autohide='intel', timing=True, settings={'instant-hide': False}),
    '1440p-split-hidpi': dict(res=(2560, 1440), scale=2, wallpaper='split', popups=True),
    '1440p-hidpi-color': dict(res=(2560, 1440), scale=2),
    '1080p-titlebars': dict(wallpaper='dark', titlebars=True, settings={'titlebar-enabled': True, 'adapt-glyphs': False}),
    '1080p-tooltips': dict(tooltips=True, settings={'tooltip-enabled': True}),
    '1080p-notifications': dict(notifications=True, settings={'notification-enabled': True}),
    '1080p-osd': dict(osd=True, settings={'osd-enabled': True}),
    '1080p-alttab': dict(alttab=True, settings={'alttab-enabled': True}),
    '1080p-matrix': dict(matrix=True),
    '1080p-presets': dict(presets=True, wallpaper='stripes'),
}

POPUP_APPLETS = ['calendar@cinnamon.org', 'sound@cinnamon.org', 'power@cinnamon.org', 'network@cinnamon.org', 'keyboard@cinnamon.org',
                 'printers@cinnamon.org', 'notifications@cinnamon.org', 'removable-drives@cinnamon.org', 'favorites@cinnamon.org']
POPUPS = POPUP_APPLETS + ['calendar@cinnamon.org:context', 'panel', 'preview']

BASELINE = {'frost': 0.15, 'adapt-glyphs': True}

EXPECTED_LIGHT = {'white': [True, True], 'dark': [False, False], 'split': [True, False]}

JS_HELPERS = r'''
global.__vtProto = [imports.ui.popupMenu.PopupMenu.prototype.open, imports.ui.popupMenu.PopupMenu.prototype.close];
global.__vt = {
    mod() {
        const ext = imports.ui.extension.getExtension('%(uuid)s');
        return ext ? ext.module ?? imports.misc.fileUtils.getModuleByIndex(ext.moduleIndex) : null;
    },
    list() {
        return Main.panelManager.panels.filter(p => p && !p._destroyed);
    },
    applets(p) {
        const axis = p.is_vertical ? 1 : 0;
        return [p._leftBox, p._centerBox, p._rightBox]
            .flatMap(b => b.get_children())
            .filter(c => c._applet && c.visible && c.width > 0 && c.height > 0)
            .map(c => {
                const [x, y] = c.get_transformed_position();
                return { uuid: c._applet._uuid, x, y, width: c.width, height: c.height };
            })
            .sort((a, b) => (axis ? a.y - b.y : a.x - b.x));
    },
    panels() {
        const m = this.mod();
        return this.list().map(p => {
            const mon = global.display.get_monitor_geometry(p.monitorIndex);
            const s = m && m.panels.get(p);
            const out = {
                id: p.panelId, position: p.panelPosition, vertical: p.is_vertical,
                x: p.actor.x, y: p.actor.y, width: p.actor.get_width(), height: p.actor.get_height(),
                thickness: p.is_vertical ? p.actor.get_width() : p.actor.get_height(),
                content: p.heightForZones ?? p.height, style: p.actor.get_style(), children: p.actor.get_n_children(),
                classes: p.actor.get_style_class_name(),
                workArea: (r => [r.x, r.y, r.width, r.height])(global.workspace_manager.get_active_workspace().get_work_area_for_monitor(p.monitorIndex)),
                hidden: p._hidden, scale: global.ui_scale,
                monitor: { x: mon.x, y: mon.y, width: mon.width, height: mon.height },
                applets: this.applets(p),
            };
            if (s) {
                const box = s.bg.get_allocation_box();
                out.bg = { x1: box.x1, y1: box.y1, x2: box.x2, y2: box.y2,
                           effects: s.bg.get_effects().filter(e => e.enabled).length,
                           clones: s.scene ? s.scene.get_n_children() : 0 };
                const c = s.bg.get_theme_node().get_background_color();
                out.bg.color = [c.red, c.green, c.blue, c.alpha];
            }
            return out;
        });
    },
    errors() {
        return (Main._errorLogStack || [])
            .filter(e => e.category === 'error' && /vitrin/i.test(e.message))
            .map(e => e.message);
    },
    hoverStyle(x, y) {
        const actor = global.stage.get_actor_at_pos(imports.gi.Clutter.PickMode.REACTIVE, x, y);
        let box = actor;
        while (box && !box._applet)
            box = box.get_parent();
        if (!box)
            return null;
        const node = box.get_theme_node();
        const c = node.get_background_color();
        return { hover: box.has_style_pseudo_class('hover'), radius: node.get_border_radius(imports.gi.St.Corner.TOPLEFT),
                 height: box.height, background: [c.red, c.green, c.blue, c.alpha] };
    },
    glyphs(p) {
        const light = [p._leftBox, p._rightBox].map(b => b.has_style_class_name('vitrin-light'));
        const calendar = p._rightBox.get_children().find(c => c._applet && c._applet._uuid === 'calendar@cinnamon.org');
        const find = a => a instanceof imports.gi.St.Label ? a : a.get_children().map(find).find(Boolean);
        const label = calendar && find(calendar);
        const c = label && label.get_theme_node().get_foreground_color();
        const icons = [];
        const walk = a => {
            if (a instanceof imports.gi.St.Icon && a.mapped) {
                const fg = a.get_theme_node().get_foreground_color();
                let name = a.icon_name || '';
                try { name = name || (a.gicon ? a.gicon.to_string() : ''); } catch (e) {}
                icons.push({ name: String(name), glyph: a.has_style_class_name('vitrin-glyph'),
                             fg: [fg.red, fg.green, fg.blue], opacity: a.opacity });
            }
            a.get_children().forEach(walk);
        };
        [p._leftBox, p._rightBox].forEach(walk);
        return { light, clock: c ? [c.red, c.green, c.blue] : null, icons };
    },
    light(p) {
        return [p._leftBox, p._rightBox].some(b => b.has_style_class_name('vitrin-light'));
    },
    poll(done, record) {
        const t0 = Date.now();
        imports.mainloop.timeout_add(2, () => {
            if (done()) {
                record(Date.now());
                return false;
            }
            return Date.now() - t0 < 5000;
        });
    },
    armFirstFrame() {
        const p = this.list()[0];
        global.__timing = {};
        const id = global.display.connect('window-created', (d, win) => {
            global.display.disconnect(id);
            const actor = win.get_compositor_private();
            const ff = actor.connect('first-frame', () => {
                actor.disconnect(ff);
                global.__timing.frame = Date.now();
                this.poll(() => this.light(p), t => global.__timing.light = t);
            });
        });
    },
    showDark() {
        const p = this.list()[0];
        [p._leftBox, p._rightBox].forEach(b => b.remove_style_class_name('vitrin-light'));
        global.__timing = { show: Date.now() };
        this.poll(() => this.light(p), t => global.__timing.light = t);
        p._showPanel();
    },
    menuApplet() {
        return imports.ui.appletManager.getRunningInstancesForUuid('menu@cinnamon.org')[0];
    },
    menuSnapshot() {
        const m = this.menuApplet().menu;
        const own = name => Object.prototype.hasOwnProperty.call(m, name);
        return { classes: m.actor.get_style_class_name(), children: m._boxWrapper.get_n_children(),
                 patched: own('_calculatePosition') || own('_updateStyleClassName') };
    },
    openMenu() {
        this.menuApplet().menu.open(false);
        return true;
    },
    closeMenu() {
        this.menuApplet().menu.close(false);
        return true;
    },
    menuState() {
        const St = imports.gi.St;
        const ap = this.menuApplet(), m = ap.menu, a = m.actor;
        const [x, y] = a.get_transformed_position();
        const ms = this.mod() && this.mod().menus.get(m);
        const find = actor => actor instanceof St.Label && actor.mapped && actor.text.trim() ? actor
            : actor.get_children().map(find).find(Boolean);
        const label = find(m.box);
        const fg = label && label.get_theme_node().get_foreground_color();
        const findHandle = actor => actor.get_name && actor.get_name() === 'vhandle' && actor.mapped ? actor
            : actor.get_children().map(findHandle).find(Boolean);
        const handle = findHandle(m.box);
        const icons = [];
        const walkIcons = actor => {
            if (actor instanceof St.Icon && actor.mapped) {
                let name = '';
                try { name = actor.icon_name || (actor.gicon ? actor.gicon.to_string() : ''); } catch (e) {}
                if (/(^|\s)xsi-|-symbolic/.test(name)) {
                    const c = actor.get_theme_node().get_foreground_color();
                    let power = false;
                    for (let p = actor.get_parent(); p; p = p.get_parent())
                        power = power || !!(p.has_style_class_name && p.has_style_class_name('appmenu-system-button-shutdown'));
                    icons.push({ name: name.split(' ').pop(), tagged: actor.has_style_class_name('vitrin-glyph'), fg: [c.red, c.green, c.blue], power });
                }
            }
            actor.get_children().forEach(walkIcons);
        };
        walkIcons(m.box);
        const hc = handle && handle.get_theme_node().get_background_color();
        const mon = imports.ui.main.layoutManager.findMonitorForActor(a);
        return {
            open: m.isOpen, x, y, width: a.width, height: a.height, classes: a.get_style_class_name(),
            radius: a.get_theme_node().get_border_radius(St.Corner.TOPLEFT),
            padding: m.box.get_theme_node().get_padding(St.Side.TOP),
            effects: ms && ms.effects ? ms.bg.get_effects().filter(e => e.enabled).length : 0,
            light: a.has_style_class_name('vitrin-light'),
            label: label ? label.text : null, labelFg: fg ? [fg.red, fg.green, fg.blue] : null,
            handle: hc ? [hc.red, hc.green, hc.blue, hc.alpha] : null,
            icons,
            monitor: { x: mon.x, y: mon.y, width: mon.width, height: mon.height },
        };
    },
    previewGroup() {
        const ap = imports.ui.appletManager.getRunningInstancesForUuid('grouped-window-list@cinnamon.org')[0];
        return (ap && ap.state.trigger('getCurrentWorkspace').appGroups.find(g => g.groupState.metaWindows.length)) || null;
    },
    previewButton() {
        const group = this.previewGroup();
        if (!group || !group.actor.mapped)
            return null;
        const [x, y] = group.actor.get_transformed_position();
        return [Math.round(x + group.actor.width / 2), Math.round(y + group.actor.height / 2)];
    },
    popup(name) {
        if (name === 'panel')
            return this.list()[0]._context_menu;
        if (name === 'preview') {
            const group = this.previewGroup();
            return (group && group.hoverMenu) || null;
        }
        const [uuid, kind] = name.split(':');
        const ap = imports.ui.appletManager.getRunningInstancesForUuid(uuid)[0];
        return ap ? (kind === 'context' ? ap._applet_context_menu : ap.menu) : null;
    },
    popupState(name) {
        const St = imports.gi.St;
        const m = this.popup(name);
        if (!m)
            return null;
        const a = m.actor, ms = this.mod() && this.mod().menus.get(m);
        const [x, y] = a.get_transformed_position();
        const find = (actor, cls) => actor.has_style_class_name && actor.has_style_class_name(cls) ? actor
            : actor.get_children().map(c => find(c, cls)).find(Boolean);
        const rgba = c => c ? [c.red, c.green, c.blue, c.alpha] : null;
        const pane = find(m.box, 'calendar');
        const slider = find(m.box, 'popup-slider-menu-item');
        const item = find(m.box, 'item-box');
        const row = find(m.box, 'popup-menu-item');
        let rowRadius = null;
        if (row) {
            row.add_style_pseudo_class('active');
            rowRadius = row.get_theme_node().get_border_radius(St.Corner.TOPLEFT);
            row.remove_style_pseudo_class('active');
        }
        const thumbs = [], icons = [];
        const walk = actor => {
            if (actor instanceof St.Icon && (actor.has_style_class_name('popup-menu-icon') || actor.has_style_class_name('popup-menu-arrow')))
                icons.push({ name: String(actor.icon_name), width: actor.width, mapped: actor.mapped, glyph: actor.has_style_class_name('vitrin-glyph'),
                             pinned: actor.icon_size });
            if (actor.has_style_class_name && actor.has_style_class_name('thumbnail')) {
                const e = actor.get_effect('vitrin-round');
                thumbs.push({ round: e && e.uniforms ? e.uniforms.radius : null, clip: actor.clip_to_allocation, width: actor.width });
            }
            actor.get_children().forEach(walk);
        };
        walk(m.box);
        const mon = imports.ui.main.layoutManager.findMonitorForActor(a);
        return {
            open: m.isOpen, x, y, width: a.width, height: a.height, visible: a.visible,
            sourceVisible: !!m.sourceActor && m.sourceActor.mapped,
            translation: [a.translation_x, a.translation_y], clipped: a.has_clip,
            classes: a.get_style_class_name(), radius: a.get_theme_node().get_border_radius(St.Corner.TOPLEFT),
            effects: ms && ms.effects ? ms.bg.get_effects().filter(e => e.enabled).length : 0,
            own: ['_calculatePosition', '_updateStyleClassName', 'open', 'close'].filter(n => Object.prototype.hasOwnProperty.call(m, n)),
            calendar: pane ? rgba(pane.get_theme_node().get_background_color()) : null,
            slider: slider ? rgba(slider.get_theme_node().get_color('-slider-background-color')) : null,
            light: a.has_style_class_name('vitrin-light'),
            thumbs, icons, rowRadius, itemRadius: item ? item.get_theme_node().get_border_radius(St.Corner.TOPLEFT) : null,
            monitor: { x: mon.x, y: mon.y, width: mon.width, height: mon.height },
        };
    },
    openPopup(name) {
        const m = this.popup(name);
        imports.gi.St.Settings.get().animations_enabled = true;
        try {
            name === 'preview' ? m.open(true) : m.open(false);
        } finally {
            imports.gi.St.Settings.get().animations_enabled = false;
        }
        return { translation: [m.actor.translation_x, m.actor.translation_y], clipped: m.actor.has_clip };
    },
    closePopup(name) {
        const m = this.popup(name);
        name === 'preview' ? m.close(true) : m.close(false);
        return true;
    },
    colorWindow(title) {
        const actor = global.get_window_actors().find(a => a.meta_window.get_title() === title);
        return actor ? actor.meta_window : null;
    },
    placeWindow(title, x, y, width, height) {
        const win = this.colorWindow(title);
        win.move_resize_frame(true, x, y, width, height);
        const r = win.get_frame_rect();
        return [r.x, r.y, r.width, r.height];
    },
    raiseWindow(title) {
        Main.activateWindow(this.colorWindow(title), global.get_current_time());
        return true;
    },
    titlebars() {
        const Meta = imports.gi.Meta;
        const m = this.mod();
        return global.get_window_actors().filter(a => (a.meta_window.get_title() || '').startsWith('vitrin-')).map(a => {
            const w = a.meta_window, f = w.get_frame_rect();
            const surface = a.get_children().find(c => c.get_content && c.get_content() instanceof Meta.ShapedTexture);
            const t = m && m.titlebars.get(w);
            return {
                title: w.get_title(), tracked: !!t, visible: a.visible,
                lens: t ? t.effects[0].uniforms.bezel : null,
                layers: surface ? surface.get_n_children() : 0,
                frame: [f.x, f.y, f.width, f.height], bar: w.frame_rect_to_client_rect(f).y - f.y,
                backdrop: t ? t.scene.get_children().map(c => c.source && c.source.meta_window ? c.source.meta_window.get_title() : 'background') : null,
                effects: surface ? surface.get_effects().map(e => e.get_name()) : [],
            };
        });
    },
    windowOp(title, op) {
        const Meta = imports.gi.Meta;
        const w = this.colorWindow(title);
        ({
            fullscreen: () => w.make_fullscreen(), unfullscreen: () => w.unmake_fullscreen(),
            maximize: () => w.maximize(Meta.MaximizeFlags.BOTH), unmaximize: () => w.unmaximize(Meta.MaximizeFlags.BOTH),
            minimize: () => w.minimize(), unminimize: () => w.unminimize(),
            away: () => w.change_workspace_by_index(1, false), back: () => w.change_workspace_by_index(0, false),
        })[op]();
        return true;
    },
    fullscreenAnimated(title, duration) {
        const actor = global.get_window_actors().find(a => a.meta_window.get_title() === title);
        const St = imports.gi.St;
        actor.meta_window.make_fullscreen();
        St.Settings.get().animations_enabled = true;
        try {
            actor.set_pivot_point(0.5, 0.5);
            actor.set_scale(0.5, 0.5);
            actor.ease({ scale_x: 1, scale_y: 1, duration, mode: imports.gi.Clutter.AnimationMode.LINEAR });
        } finally {
            St.Settings.get().animations_enabled = false;
        }
        return true;
    },
    cloneWindow(title, x, y) {
        const actor = global.get_window_actors().find(a => a.meta_window.get_title() === title);
        global.__vtClone = new imports.gi.Clutter.Clone({ source: actor, x, y });
        global.stage.add_child(global.__vtClone);
        return [actor.x, actor.y];
    },
    dropClone() {
        global.__vtClone.destroy();
        delete global.__vtClone;
        return true;
    },
    countPaints() {
        global.__vtPaints = { n: 0 };
        global.__vtPaints.id = global.stage.connect('after-paint', () => global.__vtPaints.n++);
        return true;
    },
    paints() {
        global.stage.disconnect(global.__vtPaints.id);
        return global.__vtPaints.n;
    },
    sceneState() {
        const p = this.list()[0], s = this.mod().panels.get(p);
        return { hidden: p._hidden, scene: s && s.scene ? s.scene.visible : null,
                 moving: !!(p.actor.get_transition('x') || p.actor.get_transition('y')) };
    },
    forceScene(visible) {
        this.mod().panels.get(this.list()[0]).scene.visible = visible;
        return true;
    },
    menuGlass() {
        const ms = this.mod().menus.get(this.menuApplet().menu);
        return { built: !!(ms && ms.bg), effects: ms && ms.bg ? ms.bg.get_effects().length : 0,
                 clones: ms && ms.scene ? ms.scene.get_n_children() : 0 };
    },
    reopenGlass() {
        const m = this.menuApplet().menu;
        m.open(false);
        const out = this.menuGlass();
        m.close(false);
        return out;
    },
    settingsData() {
        const data = imports.ui.main.settingsManager.uuids['vitrin']['vitrin'].settingsData;
        return Object.fromEntries(Object.entries(data).filter(([key, item]) => item && typeof item === 'object')
            .map(([key, item]) => [key, { value: item.value, default: item.default }]));
    },
    protoRestored() {
        const P = imports.ui.popupMenu.PopupMenu.prototype;
        return P.open === global.__vtProto[0] && P.close === global.__vtProto[1];
    },
    slideOpen() {
        imports.gi.St.Settings.get().animations_enabled = true;
        const m = this.menuApplet().menu, a = m.actor;
        const t0 = Date.now();
        m.open(false);
        const clip = a.has_clip ? a.get_clip() : null;
        global.__slide = { start: [a.translation_x, a.translation_y], clip };
        imports.mainloop.timeout_add(120, () => {
            global.__slide.mid = [a.translation_x, a.translation_y];
            global.__slide.midClip = a.has_clip ? a.get_clip() : null;
            return false;
        });
        return global.__slide;
    },
    slideState() {
        const m = this.menuApplet().menu, a = m.actor;
        return { translation: [a.translation_x, a.translation_y], clipped: a.has_clip, visible: a.visible, open: m.isOpen };
    },
    slideClose() {
        this.menuApplet().menu.close(false);
        return this.slideState();
    },
    wrapOpen() {
        const P = imports.ui.popupMenu.PopupMenu.prototype;
        const base = P.open;
        global.__foreign = { calls: 0 };
        global.__foreign.open = function (animate) {
            global.__foreign.calls++;
            return base.call(this, animate);
        };
        P.open = global.__foreign.open;
        return true;
    },
    wrapPanel() {
        const panel = this.list()[0], inner = panel._showPanel;
        const foreign = global.__foreignPanel = { calls: 0, mod: this.mod() };
        foreign.show = function () {
            foreign.calls++;
            return inner.apply(this, arguments);
        };
        panel._showPanel = foreign.show;
        return true;
    },
    wrappedPanelAfterDisable() {
        const panel = this.list()[0], foreign = global.__foreignPanel;
        const out = { kept: panel._showPanel === foreign.show, error: null, again: null, calls: -foreign.calls };
        try {
            panel._showPanel();
        } catch (e) {
            out.error = e.message;
        }
        out.calls += foreign.calls;
        delete panel._showPanel;
        try {
            foreign.mod.disable();
        } catch (e) {
            out.again = e.message;
        }
        return out;
    },
    wrappedOpenAfterDisable() {
        const P = imports.ui.popupMenu.PopupMenu.prototype;
        const kept = P.open === global.__foreign.open;
        const m = this.popup('calendar@cinnamon.org');
        m.open(false);
        const out = { kept, calls: global.__foreign.calls, open: m.isOpen, classes: m.actor.get_style_class_name() };
        m.close(false);
        P.open = global.__vtProto[0];
        return out;
    },
    slideDone() {
        imports.gi.St.Settings.get().animations_enabled = false;
        return true;
    },
    panelGlassRadius() {
        const p = this.list()[0];
        const s = this.mod().panels.get(p);
        return s && s.effects ? s.effects[0].uniforms.radius : null;
    },
    hotplug() {
        const pm = Main.panelManager;
        const old = pm.panels[1];
        const s = this.mod().panels.get(old);
        global.__hotplug = { oldBgDestroyed: false };
        s.bg.connect('destroy', () => global.__hotplug.oldBgDestroyed = true);
        old.destroy(false);
        delete pm.panels[1];
        pm.panelCount -= 1;
        Main.layoutManager.emit('monitors-changed');
        const fresh = pm.panels[1];
        const fs = fresh && this.mod().panels.get(fresh);
        Object.assign(global.__hotplug, {
            recreated: !!fresh && fresh !== old,
            attached: !!fs && fresh.actor.has_style_class_name('vitrin'),
            effects: fs ? fs.bg.get_effects().length : 0,
            tracked: this.mod().panels.size,
            staleTracked: this.mod().panels.has(old),
        });
        return global.__hotplug;
    },
    purge() {
        global.display.emit('gl-video-memory-purged');
        return true;
    },
    runtimeSheets() {
        const dir = GLib.get_user_runtime_dir();
        const out = [];
        const d = imports.gi.Gio.File.new_for_path(dir).enumerate_children('standard::name', 0, null);
        let info;
        while ((info = d.next_file(null)))
            if (info.get_name().startsWith('%(uuid)s'))
                out.push(info.get_name());
        return out;
    },
    addTrayGlyph() {
        const p = this.list()[0];
        const icon = new imports.gi.St.Icon({ icon_name: 'dialog-information-symbolic', icon_size: 16 });
        p._rightBox.insert_child_at_index(icon, 0);
        global.__trayGlyph = icon;
    },
    attentionStyle() {
        const find = actor => actor.has_style_class_name?.('grouped-window-list-item-box')
            ? actor : actor.get_children().map(find).find(Boolean);
        const item = this.list().map(p => find(p._leftBox)).find(Boolean);
        if (!item)
            return null;
        item.add_style_class_name('grouped-window-list-item-demands-attention');
        const node = item.get_theme_node();
        const c = node.get_background_color();
        const out = { themeColor: this.mod().attentionColor() !== null,
                      radius: node.get_border_radius(imports.gi.St.Corner.TOPLEFT), gradient: node.get_background_gradient()[0],
                      background: [c.red, c.green, c.blue, c.alpha] };
        item.remove_style_class_name('grouped-window-list-item-demands-attention');
        return out;
    },
    pointer() {
        if (!global.__vp) {
            const C = imports.gi.Clutter;
            global.__vp = C.get_default_backend().get_default_seat().create_virtual_device(C.InputDeviceType.POINTER_DEVICE);
        }
        return global.__vp;
    },
    move(x, y) {
        this.pointer().notify_absolute_motion(global.get_current_time() * 1000, x, y);
    },
    click() {
        const C = imports.gi.Clutter;
        const t = global.get_current_time() * 1000;
        this.pointer().notify_button(t, C.BUTTON_PRIMARY, C.ButtonState.PRESSED);
        this.pointer().notify_button(t + 50000, C.BUTTON_PRIMARY, C.ButtonState.RELEASED);
    },
    arm() {
        global.__hits = [];
        for (const p of this.list())
            for (const box of [p._leftBox, p._centerBox, p._rightBox])
                for (const c of box.get_children())
                    if (c._applet) {
                        const ap = c._applet;
                        ap.on_applet_clicked = () => global.__hits.push(ap._uuid);
                    }
    },
    disarm() {
        for (const p of this.list())
            for (const box of [p._leftBox, p._centerBox, p._rightBox])
                for (const c of box.get_children())
                    if (c._applet)
                        delete c._applet.on_applet_clicked;
        return global.__hits;
    },
    rect(actor) {
        actor.get_allocation_box();
        return [...actor.get_transformed_position(), ...actor.get_transformed_size()].map(Math.round);
    },
    rgba(color) {
        return [color.red, color.green, color.blue, color.alpha];
    },
    floatState(actor, holder = actor) {
        const St = imports.gi.St;
        const m = this.mod(), f = m && m.floats.get(actor), bg = f && f.bg;
        const node = actor.get_theme_node(), siblings = holder.get_parent().get_children();
        return {
            classes: actor.get_style_class_name() || '', box: this.rect(actor), opacity: holder.opacity,
            radius: node.get_border_radius(St.Corner.TOPLEFT), background: this.rgba(node.get_background_color()),
            border: node.get_border_width(St.Side.TOP), padding: node.get_padding(St.Side.TOP),
            glass: bg ? { below: siblings.indexOf(bg) === siblings.indexOf(holder) - 1, box: this.rect(bg), opacity: bg.opacity,
                          effects: bg.get_effects().filter(e => e.enabled).length, clones: f.scene.get_n_children(),
                          lens: f.effects[0].uniforms.bezel, radius: f.effects[0].uniforms.radius } : null,
        };
    },
    tooltips() {
        return Main.uiGroup.get_children().filter(a => a instanceof imports.gi.St.Label && a.get_name() === 'Tooltip' && a.visible)
            .map(a => ({ text: a.text, ...this.floatState(a) }));
    },
    uiChildren() {
        return Main.uiGroup.get_n_children();
    },
    presetState() {
        const m = this.mod(), Lib = m.Lib, c = m.config, s = m.panels.get(this.list()[0]);
        const u = s.effects[0].uniforms, presets = this.vitrinSettings().settingsData.preset.presets;
        const read = prefix => Object.fromEntries(Object.keys(presets.morion).filter(k => prefix === '' || Lib.TARGETS.menu.includes(k))
            .map(k => [k, c[Lib.camel(prefix + k)]]));
        return {
            preset: c.preset, values: read(''), menu: read('menu-'), presets,
            glass: { 'lens-width': u.bezel, refraction: u.lens, fringe: u.fringe, vibrancy: u.saturation, frost: u.frost, highlight: u.rim,
                     shadow: u.shadow, blur: s.effects[2].uniforms.dx / (global.ui_scale / 4) },
        };
    },
    vitrinSettings() {
        return imports.ui.main.settingsManager.uuids['%(uuid)s']['%(uuid)s'];
    },
    countSaves() {
        const s = this.vitrinSettings();
        global.__vtSaves = 0;
        s._saveToFile = function () {
            global.__vtSaves++;
            return Object.getPrototypeOf(s)._saveToFile.apply(this, arguments);
        };
        return true;
    },
    saves() {
        delete this.vitrinSettings()._saveToFile;
        return global.__vtSaves;
    },
    watchInput() {
        const Screenshot = imports.gi.Cinnamon.Screenshot.prototype;
        const state = global.__vtInput = { rects: null, picks: 0, pick: Screenshot.pick_color };
        global.set_stage_input_region = function (rects) {
            state.rects = rects.map(r => [r.x, r.y, r.width, r.height]);
            return Object.getPrototypeOf(global).set_stage_input_region.call(global, rects);
        };
        Screenshot.pick_color = function () {
            state.picks++;
            return state.pick.apply(this, arguments);
        };
        return true;
    },
    inputState(reset) {
        Main.layoutManager._chrome.updateRegions();
        const out = { rects: global.__vtInput.rects, picks: global.__vtInput.picks };
        if (reset)
            global.__vtInput.picks = 0;
        return out;
    },
    unwatchInput() {
        delete global.set_stage_input_region;
        imports.gi.Cinnamon.Screenshot.prototype.pick_color = global.__vtInput.pick;
        return true;
    },
    hideBackgrounds(hide) {
        if (hide)
            global.get_background_actors = () => [];
        else
            delete global.get_background_actors;
        this.mod().queueTitlebars();
        return true;
    },
    closeAnimated(title) {
        const St = imports.gi.St;
        St.Settings.get().animations_enabled = true;
        try {
            this.colorWindow(title).delete(global.get_current_time());
        } finally {
            imports.mainloop.timeout_add(1000, () => {
                St.Settings.get().animations_enabled = false;
                return false;
            });
        }
        return true;
    },
    notify(title, critical = true) {
        const MessageTray = imports.ui.messageTray;
        const source = new MessageTray.SystemNotificationSource();
        Main.messageTray.add(source);
        const n = new MessageTray.Notification(source, title, 'A notification body that is long enough to wrap onto a second line of text.');
        if (critical)
            n.setUrgency(MessageTray.Urgency.CRITICAL);
        source.notify(n);
        global.__vtNote = n;
        return true;
    },
    dismiss() {
        global.__vtNote.setUrgency(imports.ui.messageTray.Urgency.NORMAL);
        Main.messageTray._updateNotificationTimeout(1);
        return true;
    },
    countSounds() {
        const sm = Main.soundManager;
        global.__vtSounds = { n: 0, play: sm.play };
        sm.play = function (name, ...args) {
            if (name === 'notification')
                global.__vtSounds.n++;
            return global.__vtSounds.play.call(this, name, ...args);
        };
        return true;
    },
    sounds() {
        Main.soundManager.play = global.__vtSounds.play;
        return global.__vtSounds.n;
    },
    osdWindows() {
        return Main.uiGroup.get_children().filter(a => a instanceof imports.ui.osdWindow.OsdWindow && a.visible);
    },
    showOsd() {
        Main.osdWindowManager.show(0, imports.gi.Gio.ThemedIcon.new('audio-volume-medium-symbolic'), null, 60);
        for (const win of this.osdWindows()) {
            if (win._hideTimeoutId)
                imports.gi.GLib.source_remove(win._hideTimeoutId);
            win._hideTimeoutId = 0;
        }
        return true;
    },
    hideOsd() {
        this.osdWindows().forEach(win => win._hide());
        return true;
    },
    osd() {
        const win = this.osdWindows()[0];
        if (!win)
            return null;
        const level = win._level.get_theme_node().get_color('-barlevel-active-background-color');
        return { ...this.floatState(win._hbox, win), level: this.rgba(level) };
    },
    key(name, down) {
        const C = imports.gi.Clutter;
        if (!global.__vk)
            global.__vk = C.get_default_backend().get_default_seat().create_virtual_device(C.InputDeviceType.KEYBOARD_DEVICE);
        global.__vk.notify_keyval(global.get_current_time() * 1000, C[`KEY_${name}`], down ? C.KeyState.PRESSED : C.KeyState.RELEASED);
        return true;
    },
    alttab() {
        const St = imports.gi.St;
        const popup = Main.uiGroup.get_children().find(a => a.get_name() === 'altTabPopup');
        if (!popup)
            return null;
        const children = popup.get_children();
        const find = (actor, test) => test(actor) ? actor : actor.get_children().map(c => find(c, test)).find(Boolean);
        const lists = children.filter(a => a.has_style_class_name && a.has_style_class_name('switcher-list') && a.visible).map(list => {
            const item = find(list, a => a.has_style_class_name && a.has_style_class_name('item-box') && a.has_style_pseudo_class('selected') && a.visible);
            const node = item && item.get_theme_node();
            return { ...this.floatState(list),
                     item: item ? { background: this.rgba(node.get_background_color()), radius: node.get_border_radius(St.Corner.TOPLEFT) } : null };
        });
        return { lists, opacity: popup.opacity, children: children.length,
                 backdrop: children.some(a => a.has_style_class_name && a.has_style_class_name('switcher-preview-backdrop')) };
    },
    noteClasses() {
        return global.__vtNote._table.get_style_class_name() || '';
    },
    banner() {
        const bin = Main.messageTray._notificationBin;
        const table = bin.child && bin.child.get_child ? bin.child.get_child() : null;
        if (!bin.visible || !table)
            return null;
        const title = table.get_children().flatMap(a => a.get_children()).find(a => a instanceof imports.gi.St.Label && a.visible);
        return { title: title ? title.text : null, skipped: Main.uiGroup.get_skip_paint(bin), ...this.floatState(table, bin) };
    },
    armDodge() {
        const p = this.list().find(x => x._autohideSettings === 'intel');
        global.__dodge = { t0: 0, t1: 0 };
        const id = global.display.connect('window-created', () => {
            global.display.disconnect(id);
            global.__dodge.t0 = Date.now();
            imports.mainloop.timeout_add(5, () => {
                if (p._hidden) {
                    global.__dodge.t1 = Date.now();
                    return false;
                }
                return Date.now() - global.__dodge.t0 < 5000;
            });
        });
    },
};
'ok';
''' % {'uuid': UUID}

WALLPAPER_PY = '''
import sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk
w = Gtk.Window(title="vitrin-wallpaper")
w.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
w.set_decorated(False)
w.add(Gtk.Image.new_from_file(sys.argv[1]))
w.move(0, 0)
w.show_all()
Gtk.main()
'''

WINDOW_PY = '''
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
w = Gtk.Window(title="vitrin-test")
w.maximize()
w.connect("destroy", Gtk.main_quit)
w.show_all()
Gtk.main()
'''


COLOR_WINDOW_PY = '''
import sys
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
w = Gtk.Window(title=sys.argv[1])
if sys.argv[3:] == ["csd"]:
    w.set_titlebar(Gtk.HeaderBar(title=sys.argv[1], show_close_button=True))
css = Gtk.CssProvider()
css.load_from_data(("window { background: %s; }" % sys.argv[2]).encode())
Gtk.StyleContext.add_provider_for_screen(w.get_screen(), css, 800)
w.set_default_size(400, 300)
w.connect("destroy", Gtk.main_quit)
w.show_all()
Gtk.main()
'''


SETTINGS_WINDOW_PY = r'''
import json
import runpy
import sys
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

SCRIPT = '/usr/share/cinnamon/cinnamon-settings/xlet-settings.py'
PICK = sys.argv[1]
out = {}


def widgets(widget):
    found = [widget]
    for child in widget.get_children() if isinstance(widget, Gtk.Container) else []:
        found += widgets(child)
    return found


def pick(widget, value):
    combo = widget.content_widget
    combo.set_active([row[0] for row in combo.get_model()].index(value))


def shown(by_key, preview):
    keys = ['gap', 'menu-style', 'notification-style', 'notification-background', 'notification-radius', 'notification-blur']
    first = next(by_key[key] for key in ('menu-style', 'notification-style') if by_key[key].get_mapped())
    return {**{key: by_key[key].get_mapped() for key in keys}, 'sample': preview.get_mapped(),
            'published': by_key['surface'].settings.get_value('notification-preview') != 0,
            'below': first.translate_coordinates(by_key['surface'], 0, 0)[1]}


def state(by_key):
    combo = by_key['preset'].content_widget
    return {'preset': combo.get_model()[combo.get_active_iter()][0], 'blur': by_key['blur'].content_widget.get_value()}


def drive():
    window = next(w for w in Gtk.Window.list_toplevels() if w.get_title() == 'Vitrin')
    found = widgets(window)
    by_key = {w.key: w for w in found if getattr(w, 'key', None) and not isinstance(w, Gtk.Revealer)}
    preview = next(w for w in found if type(w).__name__ == 'Preview')
    stack = next(w for w in found if isinstance(w, Gtk.Stack) and w.get_child_by_name('page-style'))
    combo = by_key['preset'].content_widget
    out['options'] = [row[0] for row in combo.get_model()]
    out['labels'] = [row[1] for row in combo.get_model()]
    out['start'] = state(by_key)
    combo.set_active(out['options'].index(PICK))
    out['picked'] = state(by_key)
    by_key['blur'].content_widget.set_value(by_key['blur'].content_widget.get_value() + 1.5)
    steps = [
        lambda: (out.update(edited=state(by_key), tabs=[stack.child_get_property(c, 'title') for c in stack.get_children()]),
                 stack.set_visible_child_name('page-surfaces'), pick(by_key['surface'], 'notification')),
        lambda: (out.update(notification=shown(by_key, preview)), pick(by_key['notification-style'], 'own')),
        lambda: (out.update(glass=shown(by_key, preview)), pick(by_key['notification-background'], 'theme')),
        lambda: (out.update(theme=shown(by_key, preview)), pick(by_key['surface'], 'menu')),
        lambda: (out.update(menu=shown(by_key, preview)), print(json.dumps(out), flush=True), GLib.timeout_add(1000, Gtk.main_quit)),
    ]
    GLib.timeout_add(700, step, steps)
    return False


def step(steps):
    try:
        steps.pop(0)()
    except Exception as e:
        out['error'] = repr(e)
        print(json.dumps(out), flush=True)
        Gtk.main_quit()
        return False
    if steps:
        GLib.timeout_add(700, step, steps)
    return False


main = Gtk.main
Gtk.main = lambda: (GLib.timeout_add(2500, step, [drive]), GLib.timeout_add(20000, Gtk.main_quit), main())
sys.argv = [SCRIPT, 'extension', 'vitrin', '-t', '0']
sys.path.insert(0, '/usr/share/cinnamon/cinnamon-settings')
runpy.run_path(SCRIPT, run_name='__main__')
'''


def scenario(name):
    sc = dict(DEFAULTS)
    sc.update(SCENARIOS[name])
    sc['settings'] = {**BASELINE, **sc['settings']}
    return sc


def applets(panel_id, show_desktop, popups):
    base = panel_id * 100
    right = POPUP_APPLETS[1:] if popups else []
    out = [f'panel{panel_id}:left:0:menu@cinnamon.org:{base}',
           f'panel{panel_id}:left:1:grouped-window-list@cinnamon.org:{base + 1}']
    out += [f'panel{panel_id}:right:{i}:{uuid}:{base + 10 + i}' for i, uuid in enumerate(right)]
    out.append(f'panel{panel_id}:right:{len(right)}:calendar@cinnamon.org:{base + 2}')
    if show_desktop:
        out.append(f'panel{panel_id}:right:{len(right) + 1}:cornerbar@cinnamon.org:{base + 3}')
    return out


def gset(schema, key, value):
    subprocess.run(['gsettings', 'set', schema, key, value], check=True)


def strv(items):
    return '[' + ', '.join(f"'{i}'" for i in items) + ']'


def free_display():
    for n in range(90, 200):
        if not Path(f'/tmp/.X11-unix/X{n}').exists() and not Path(f'/tmp/.X{n}-lock').exists():
            return n
    raise RuntimeError('no free X display')


def make_wallpaper(path, w, h, kind):
    from PIL import ImageDraw, ImageFilter
    import showcase
    if kind in showcase.WALLPAPERS:
        showcase.WALLPAPERS[kind](path, w, h)
        return
    if kind in ('dark', 'white', 'split'):
        image = Image.new('RGB', (w, h), (8, 9, 11) if kind == 'dark' else (245, 245, 245))
        if kind == 'split':
            image.paste((8, 9, 11), (w // 2, 0, w, h))
        image.save(path)
        return
    small = Image.new('RGB', (160, 90))
    px = small.load()
    for y in range(90):
        for x in range(160):
            px[x, y] = (int(40 + 180 * x / 159), int(70 + 120 * y / 89), int(210 - 120 * x / 159))
    draw = ImageDraw.Draw(small)
    for cx, cy, r, c in [(30, 70, 22, (250, 190, 60)), (110, 20, 26, (240, 80, 120)), (140, 80, 18, (80, 220, 200))]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    small.filter(ImageFilter.GaussianBlur(4)).resize((w, h), Image.BICUBIC).save(path)


def start_xorg(tmp, w, h):
    for refresh in (60, 50, 40, 30, 24, 20, 15):
        out = subprocess.run(['cvt', str(w), str(h), str(refresh)], capture_output=True, text=True, check=True).stdout
        modeline = next(l for l in out.splitlines() if l.startswith('Modeline'))
        if float(modeline.split()[2]) < 300:
            break
    timings = modeline.split('"', 2)[2].split()
    timings[1], timings[5] = str(w), str(h)
    modeline = 'Modeline "vitrin" ' + ' '.join(timings)
    (tmp / 'xorg.conf').write_text(f'''
Section "ServerFlags"
  Option "AutoAddDevices" "false"
  Option "AutoAddGPU" "false"
EndSection
Section "Device"
  Identifier "dummy"
  Driver "dummy"
  VideoRam {max(256000, w * h * 4 * 3 // 1024)}
EndSection
Section "Monitor"
  Identifier "monitor"
  HorizSync 5.0-1000.0
  VertRefresh 5.0-200.0
  {modeline}
EndSection
Section "Screen"
  Identifier "screen"
  Device "dummy"
  Monitor "monitor"
  DefaultDepth 24
  SubSection "Display"
    Depth 24
    Modes "vitrin"
  EndSubSection
EndSection
''')
    n = free_display()
    proc = subprocess.Popen(['/usr/lib/xorg/Xorg', f':{n}', '-config', 'xorg.conf', '-logfile', str(tmp / 'xorg.log'),
                             '-noreset', '-nolisten', 'tcp'], cwd=tmp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if Path(f'/tmp/.X11-unix/X{n}').exists():
            return proc, f':{n}'
        time.sleep(0.1)
    raise RuntimeError('Xorg did not start')


class Cinnamon:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def call(self, method, signature, args, reply=None):
        return self.bus.call_sync('org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', method, GLib.Variant(signature, args),
                                  reply and GLib.VariantType(reply), 0, 10000, None)

    def eval(self, code):
        ok, out = self.call('Eval', '(s)', (code,), '(bs)').unpack()
        if not ok:
            raise RuntimeError(f'Eval failed: {out}\n{code}')
        return json.loads(out) if out else None

    def update_setting(self, key, value, uuid=UUID):
        self.call('updateSetting', '(ssss)', (uuid, uuid, key, json.dumps(value)))

    def restart(self):
        self.call('RestartCinnamon', '(b)', (False,))

    def activate_callback(self, name):
        self.call('activateCallback', '(sss)', (name, UUID, UUID))

    def wait(self, code, timeout=20.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                value = self.eval(code)
                if value:
                    return value
            except Exception:
                pass
            time.sleep(0.2)
        raise TimeoutError(code)

    def try_wait(self, code, timeout=20.0):
        try:
            return self.wait(code, timeout)
        except TimeoutError:
            return None


class Checks:
    def __init__(self):
        self.results = []

    def check(self, name, ok, detail=''):
        self.results.append({'check': name, 'ok': bool(ok), 'detail': detail})
        return ok


def dist(a, b):
    return max(abs(int(x) - int(y)) for x, y in zip(a[:3], b[:3]))


def screenshot(display, path):
    subprocess.run(['import', '-display', display, '-window', 'root', str(path)], check=True)
    return Image.open(path).convert('RGB')


def open_window(cin, env, procs, log, title, color, kind='ssd'):
    procs.append(subprocess.Popen([sys.executable, '-c', COLOR_WINDOW_PY, title, color, kind], env=env, stdout=log, stderr=log))
    cin.wait(f'global.__vt.colorWindow({json.dumps(title)}) !== null', 10)
    return procs[-1]


def click_at(cin, point, settle=0.4):
    cin.eval('global.__vt.arm(); global.__vt.move(%d, %d)' % point)
    time.sleep(0.4)
    cin.eval('global.__vt.click()')
    time.sleep(settle)
    return cin.eval('global.__vt.disarm()')


def camel(key):
    return key.split('-')[0] + ''.join(part.title() for part in key.split('-')[1:])


def setting(cin, home, key, value):
    write_settings(cin, home, {key: value})
    cin.wait(f'JSON.stringify(global.__vt.mod().config["{camel(key)}"]) === {json.dumps(json.dumps(value))}', 10)


def capture_float(display, tmp, wall, name, state, margin, bottom=None):
    image = screenshot(display, tmp / 'float.png')
    x, y, w, h = state['box']
    point = (x + w // 2, y + state['padding'] // 2 + state['border'])
    OUT.mkdir(exist_ok=True)
    image.crop((max(x - margin, 0), max(y - margin, 0), min(x + w + margin, image.width),
                bottom or min(y + h + margin, image.height))).save(OUT / f'{name}.png')
    return state, image.getpixel(point), wall.getpixel(point)


def check_float(checks, kind, glass, theme, children, left, extra=True, hidden=True, note=''):
    state, px, wall_px = glass
    plain, plain_px, _ = theme
    color, radius = plain['background'][:3], settings_value('radius', {})
    g, classes = state['glass'] or {}, state['classes'].split()
    checks.check(f'{kind}-glass', f'vitrin-{kind}' in classes and f'vitrin-{kind}-glass' in classes and g.get('below')
                 and g.get('box') == state['box'] and g.get('effects') == 3 and g.get('clones', 0) > 0 and g.get('opacity') == 255
                 and g.get('radius') == radius and g.get('lens', 99) <= math.ceil(state['box'][3] * 0.75) and state['radius'] == radius
                 and state['background'][3] == 0 and state['border'] == 0 and dist(px, wall_px) < dist(px, color) and extra,
                 f'{json.dumps(state)}; pixel {px}, wallpaper {wall_px}, theme {color}')
    checks.check(f'{kind}-hide-drops-glass', left == children and hidden,
                 f'{children} actors in the UI group before, {left} after it hid{note}')
    checks.check(f'{kind}-disable-restores-theme', not plain['glass'] and 'vitrin' not in plain['classes'] and plain['radius'] != state['radius']
                 and plain['background'][3] > 0 and dist(plain_px, color) < dist(plain_px, wall_px), f'{json.dumps(plain)}; pixel {plain_px}')


def write_settings(cin, home, values, uuid=UUID):
    """Change settings the way the settings window does: rewrite the file, then notify Cinnamon."""
    path = home / '.config' / 'cinnamon' / 'spices' / uuid / f'{uuid}.json'
    for _ in range(50):
        try:
            data = json.loads(path.read_text())
            break
        except ValueError:
            time.sleep(0.1)
    else:
        raise RuntimeError(f'{path} never held valid JSON')
    for key, value in values.items():
        data[key]['value'] = value
    path.write_text(json.dumps(data, indent=4))
    for key, value in values.items():
        cin.update_setting(key, value, uuid)


def check_menu(cin, checks, sc, display, tmp, p, glass, shot_name):
    scale = sc['scale']
    gap = settings_value('gap', sc['settings']) * scale
    side = settings_value('side-margin', sc['settings']) * scale
    radius = settings_value('radius', sc['settings'])
    cin.eval('global.__vt.openMenu()')
    time.sleep(1.2)
    st = cin.eval('global.__vt.menuState()')
    classes = st['classes'].split()
    checks.check('menu-attached', st['open'] and 'vitrin-menu' in classes and ('vitrin-menu-glass' in classes) == glass
                 and st['effects'] == (3 if glass else 0), json.dumps(st))
    checks.check('menu-shape', st['radius'] == radius * scale and st['padding'] == math.ceil(radius / 2) * scale,
                 f'radius {st["radius"]}, padding {st["padding"]}, expected {radius * scale} and {math.ceil(radius / 2) * scale}')
    m = st['monitor']
    x, y, w, h = round(st['x']), round(st['y']), round(st['width']), round(st['height'])
    inset = (gap, side) if p['vertical'] else (side, gap)
    inside = x >= m['x'] + inset[0] - 1 and x + w <= m['x'] + m['width'] - inset[0] + 1 \
        and y >= m['y'] + inset[1] - 1 and y + h <= m['y'] + m['height'] - inset[1] + 1
    edge = {0: y - (p['y'] + p['height']), 1: p['y'] - (y + h), 2: x - (p['x'] + p['width']), 3: p['x'] - (x + w)}[p['position']]
    fits = {0: y + h < m['y'] + m['height'] - gap, 1: y > m['y'] + gap, 2: x + w < m['x'] + m['width'] - gap, 3: x > m['x'] + gap}[p['position']]
    checks.check('menu-floats', inside and (abs(edge) <= 1 if fits else edge >= -1),
                 f'menu {x},{y} {w}x{h}, panel {p["x"]},{p["y"]} {p["width"]}x{p["height"]}, distance to panel actor {edge}')
    shot = tmp / 'menu.png'
    image = screenshot(display, shot)
    shutil.copy(shot, OUT / f'{shot_name}.png')
    wall = Image.open(tmp / 'wall.png').convert('RGB')
    corner = (x + 1, y + 1)
    inner = (x + w // 2, y + max(2, round(radius * scale * 0.3)))
    checks.check('menu-rounded-corner', dist(image.getpixel(corner), wall.getpixel(corner)) <= 60,
                 f'corner {image.getpixel(corner)} vs wallpaper {wall.getpixel(corner)}')
    if glass and sc['wallpaper'] != 'white':
        tone, alpha = ([0, 0, 0], (55, 75)) if st['light'] else ([255, 255, 255], (80, 100))
        checks.check('menu-scrollbar-glass', st['handle'] and st['handle'][:3] == tone and alpha[0] <= st['handle'][3] <= alpha[1],
                     f'handle {st["handle"]}, menu light {st["light"]}')
    if glass and sc['wallpaper'] == 'white':
        cin.try_wait('global.__vt.menuState().light', 5)
        st = cin.eval('global.__vt.menuState()')
        checks.check('menu-adapts-to-light', st['light'] and st['labelFg'] and max(st['labelFg']) < 60, json.dumps(st))
        wrong = [i for i in st['icons'] if not i['tagged'] or (max(i['fg']) >= 60) != i['power']]
        checks.check('menu-symbolic-icons-adapt', st['icons'] and not wrong, f'{len(st["icons"])} symbolic icons, wrong: {wrong[:6]}')
        checks.check('menu-scrollbar-follows-light', st['handle'] and st['handle'][:3] == [0, 0, 0] and 55 <= st['handle'][3] <= 75,
                     f'handle {st["handle"]}')
    cin.eval('global.__vt.closeMenu()')
    time.sleep(0.4)
    closed = cin.eval('global.__vt.menuGlass()')
    reopened = cin.eval('global.__vt.reopenGlass()')
    checks.check('menu-glass-freed-when-closed', not closed['built'] and (reopened['effects'] == 3 and reopened['clones'] > 0
                 if glass else not reopened['built']), f'closed {closed}, right after reopening {reopened}')

    axis = 0 if p['vertical'] else 1
    sign = {0: -1, 1: 1, 2: -1, 3: 1}[p['position']]
    try:
        for _ in range(3):
            start = cin.eval('global.__vt.slideOpen()')
            time.sleep(0.5)
            rest = cin.eval('global.__vt.slideState()')
            mid = cin.eval('global.__slide.mid')
            mid_clip = cin.eval('global.__slide.midClip')
            if mid != start['start']:
                break
            cin.eval('global.__vt.closeMenu()')
            time.sleep(0.5)
        begin = start['start'][axis]
        clip = start['clip']
        hidden = clip is not None and (clip[2] == 0 or clip[3] == 0)
        checks.check('menu-slides-in', begin * sign > 0 and start['start'][1 - axis] == 0 and hidden
                     and mid is not None and 0 < mid[axis] * sign < begin * sign
                     and rest['translation'] == [0, 0] and not rest['clipped'] and rest['visible'],
                     f'start {start}, mid {mid}, rest {rest}')
        if mid is not None and mid_clip is not None:
            edge = {0: p['y'] + p['height'] - gap, 1: p['y'] + gap, 2: p['x'] + p['width'] - gap, 3: p['x'] + gap}[p['position']]
            offset = mid[axis]
            within = lambda v, size: min(max(v, 0), size)
            expected = {0: h - within(edge - y - offset, h), 1: within(edge - y - offset, h),
                        2: w - within(edge - x - offset, w), 3: within(edge - x - offset, w)}[p['position']]
            visible = mid_clip[3] if axis else mid_clip[2]
            checks.check('menu-slide-clip-matches-bar-edge', abs(visible - expected) <= 1,
                         f'visible {visible}, expected {expected} at offset {offset} (clip {mid_clip})')
        closed = cin.eval('global.__vt.slideClose()')
        cin.eval('global.__vt.slideOpen()')
        interrupted = cin.eval('global.__vt.slideClose()')
        reopened = cin.eval('global.__vt.slideOpen()')
        time.sleep(0.5)
        rest = cin.eval('global.__vt.slideState()')
        cin.eval('global.__vt.closeMenu()')
        clean = lambda st: not st['visible'] and not st['open'] and st['translation'] == [0, 0] and not st['clipped']
        checks.check('menu-closes-at-once', clean(closed) and clean(interrupted) and reopened['start'][axis] * sign > 0
                     and rest['translation'] == [0, 0] and rest['visible'],
                     f'closed {closed}, closed mid-slide {interrupted}, reopened {reopened}, settled {rest}')
    finally:
        cin.eval('global.__vt.slideDone()')


def check_fullscreen(cin, checks, home, env, procs, log):
    title = 'vitrin-full'
    covered = 'Main.uiGroup.get_skip_paint(global.__vt.list()[0].actor)'
    open_window(cin, env, procs, log, title, '#103050', 'ssd')
    setting(cin, home, 'notification-enabled', True)
    p = cin.eval('global.__vt.panels()')[0]
    on_panel = lambda rects: [r for r in rects or [] if r[0] < p['x'] + p['width'] and p['x'] < r[0] + r[2]
                              and r[1] < p['y'] + p['height'] and p['y'] < r[1] + r[3]]
    cin.eval('global.__vt.watchInput()')
    cin.eval(f'global.__vt.windowOp({json.dumps(title)}, "fullscreen")')
    cin.wait(covered, 10)
    time.sleep(1)
    state = cin.eval('global.__vt.inputState(true)')
    checks.check('fullscreen-window-gets-the-panel-area', state['rects'] is not None and not on_panel(state['rects']),
                 f'input rectangles over the panel {p["x"], p["y"], p["width"], p["height"]} under a fullscreen window: {on_panel(state["rects"])}')
    cin.eval('global.__vt.notify("vitrin-quiet", false)')
    note = cin.try_wait('(b => b && b.opacity === 255 ? b : null)(global.__vt.banner())', 5) or cin.eval('global.__vt.banner()')
    checks.check('fullscreen-hides-notification-glass', note and note['skipped'] and not note['glass'], json.dumps(note))
    cin.eval('global.__vt.inputState(true)')
    time.sleep(2.5)
    picks = cin.eval('global.__vt.inputState(true)')['picks']
    checks.check('fullscreen-pauses-backdrop-sampling', picks == 0, f'{picks} backdrop samples in 2.5 s under a fullscreen window')
    cin.eval(f'global.__vt.windowOp({json.dumps(title)}, "unfullscreen")')
    cin.wait(f'!{covered}', 10)
    time.sleep(2.5)
    back = cin.eval('global.__vt.inputState()')
    checks.check('leaving-fullscreen-restores-input-and-sampling', on_panel(back['rects']) and back['picks'] > 0,
                 f'input rectangles over the panel {on_panel(back["rects"])}, {back["picks"]} backdrop samples in 2.5 s')
    cin.eval('global.__vt.unwatchInput()')
    cin.wait('!global.__vt.banner()', 10)
    cin.eval('global.__vtNote.destroy()')
    setting(cin, home, 'notification-enabled', False)
    cin.eval(f'global.__vt.colorWindow({json.dumps(title)}).delete(global.get_current_time())')
    cin.wait(f'global.__vt.colorWindow({json.dumps(title)}) === null', 10)


def check_presets(cin, checks, home, display, env):
    path = home / '.config' / 'cinnamon' / 'spices' / UUID / f'{UUID}.json'
    saved = lambda: json.loads(path.read_text())
    state = lambda: cin.eval('global.__vt.presetState()')

    def written(name, want=None, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            try:
                data = saved()
                if data['preset']['value'] == name and (want is None or all(close(data[k]['value'], want[k]) for k in keys)):
                    break
            except ValueError:
                pass
            time.sleep(0.2)
        return saved()
    keys = ('background', 'lens-width', 'adapt-glyphs', 'blur', 'refraction', 'fringe', 'highlight', 'frost', 'vibrancy', 'shadow',
            'glyph-shadow', 'highlight-color')
    close = lambda a, b: abs(a - b) < 0.006 if isinstance(a, (int, float)) and not isinstance(a, bool) else a == b

    def wait_for(test, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            now = state()
            if test(now):
                return now
            time.sleep(0.2)
        return state()

    first = state()
    presets = first['presets']
    checks.check('preset-is-custom-when-the-values-are-not-a-preset', first['preset'] == 'manual'
                 and saved()['preset']['value'] == 'manual', f'the test baseline changes two values, preset is {first["preset"]}')
    results = {}
    for name in ('onyx', 'howlite', 'diamond', 'fire-opal', 'morion'):
        want = presets[name]
        cin.eval('global.__vt.countSaves()')
        write_settings(cin, home, {'preset': name})
        now = wait_for(lambda st: st['preset'] == name and close(st['values']['frost'], want['frost']))
        on_disk = written(name, want)
        time.sleep(0.5)
        now, writes = state(), cin.eval('global.__vt.saves()')
        wrong = {k: (now['values'][k], want[k]) for k in keys if not close(now['values'][k], want[k])}
        file_wrong = {k: (on_disk[k]['value'], want[k]) for k in keys if not close(on_disk[k]['value'], want[k])}
        glass = {k: (now['glass'][k], want[k]) for k in now['glass'] if not close(now['glass'][k], want[k])}
        mirrored = {k: (now['menu'][k], want[k]) for k in now['menu'] if not close(now['menu'][k], want[k])}
        cin.eval('global.__vt.openMenu()')
        time.sleep(1)
        OUT.mkdir(exist_ok=True)
        screenshot(display, OUT / f'1080p-presets-{name}.png')
        cin.eval('global.__vt.closeMenu()')
        time.sleep(0.4)
        results[name] = not (wrong or file_wrong or glass or mirrored) and now['preset'] == name and on_disk['preset']['value'] == name
        checks.check(f'preset-{name}-sets-every-value', results[name] and writes == 1,
                     f'config {wrong}; settings file {file_wrong}; panel glass {glass}; following pop-ups {mirrored}; '
                     f'preset {now["preset"]} (file {on_disk["preset"]["value"]}); {writes} settings file writes')

    want = presets['howlite']
    write_settings(cin, home, {'preset': 'howlite'})
    wait_for(lambda st: st['preset'] == 'howlite')
    write_settings(cin, home, {'blur': want['blur'] + 1})
    edited = wait_for(lambda st: st['preset'] == 'manual')
    on_disk = written('manual')
    checks.check('editing-a-value-switches-to-custom', edited['preset'] == 'manual' and on_disk['preset']['value'] == 'manual'
                 and close(edited['values']['blur'], want['blur'] + 1) and close(edited['values']['frost'], want['frost']),
                 f'preset {edited["preset"]} (file {on_disk["preset"]["value"]}), blur {edited["values"]["blur"]}, frost {edited["values"]["frost"]}')
    write_settings(cin, home, {'blur': want['blur']})
    back = wait_for(lambda st: st['preset'] == 'howlite')
    on_disk = written('howlite')
    checks.check('matching-values-bring-the-preset-back', back['preset'] == 'howlite' and on_disk['preset']['value'] == 'howlite',
                 f'preset {back["preset"]} (file {on_disk["preset"]["value"]})')

    write_settings(cin, home, {'preset': 'manual'})
    time.sleep(1.5)
    kept = state()
    checks.check('picking-custom-changes-nothing', kept['preset'] == 'manual' and all(close(kept['values'][k], want[k]) for k in keys),
                 f'preset {kept["preset"]}, values {kept["values"]}')
    write_settings(cin, home, {'frost': 0.123})
    time.sleep(0.5)
    gset('org.cinnamon', 'enabled-extensions', '[]')
    cin.wait('global.__vt.mod() === null', 10)
    gset('org.cinnamon', 'enabled-extensions', strv([UUID]))
    cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 10)
    time.sleep(1)
    again = state()
    checks.check('custom-values-survive-a-restart', again['preset'] == 'manual' and close(again['values']['frost'], 0.123),
                 f'preset {again["preset"]}, frost {again["values"]["frost"]}')
    data = saved()
    for key in keys:
        data[key]['value'] = presets['diamond'][key]
    data['preset']['value'] = 'manual'
    gset('org.cinnamon', 'enabled-extensions', '[]')
    cin.wait('global.__vt.mod() === null', 10)
    path.write_text(json.dumps(data, indent=4))
    gset('org.cinnamon', 'enabled-extensions', strv([UUID]))
    cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 10)
    named, on_disk = state(), written('diamond', presets['diamond'])
    checks.check('values-that-match-a-preset-are-named-at-start', named['preset'] == 'diamond' and on_disk['preset']['value'] == 'diamond',
                 f'preset {named["preset"]} (file {on_disk["preset"]["value"]})')

    data = saved()
    for key in [k for k in data if k.endswith('-style')]:
        del data[key]
    old = {'menu': (False, 'theme'), 'tooltip': (False, 'glass'), 'titlebar': (False, None), 'osd': (True, 'theme')}
    for kind, (follow, background) in old.items():
        data[f'{kind}-follow']['value'] = follow
        if background:
            data[f'{kind}-background']['value'] = background
    data['__md5__'] = 'vitrin-1.3.0'
    gset('org.cinnamon', 'enabled-extensions', '[]')
    cin.wait('global.__vt.mod() === null', 10)
    path.write_text(json.dumps(data, indent=4))
    gset('org.cinnamon', 'enabled-extensions', strv([UUID]))
    cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 10)
    time.sleep(1)
    styles = cin.eval("(() => { const m = global.__vt.mod(), c = m.config; return [c.menuStyle, c.tooltipStyle, c.titlebarStyle, c.osdStyle, "
                      "c.notificationStyle, m.Lib.styleFor(c, 'menu').background]; })()")
    on_disk = saved()
    follows = [on_disk[f'{kind}-follow']['value'] for kind in old]
    stored = [on_disk.get(f'{kind}-style', {}).get('value') for kind in old]
    checks.check('own-styles-from-1.3.0-become-custom-styles', styles == ['own', 'own', 'own', 'inherit', 'inherit', 'theme']
                 and follows == [True] * 4 and stored == ['own', 'own', 'own', 'inherit'],
                 f'styles and menu background {styles}; on disk: follow {follows}, style {stored}')
    write_settings(cin, home, {**{k: settings_value(k, {}) for k in keys}, **BASELINE, 'menu-style': 'inherit', 'tooltip-style': 'inherit',
                               'titlebar-style': 'inherit'})
    wait_for(lambda st: st['preset'] == 'manual')
    written('manual')
    time.sleep(2.5)
    run = subprocess.run([sys.executable, '-c', SETTINGS_WINDOW_PY, 'onyx'], env=env, capture_output=True, text=True, timeout=60)
    window = json.loads(next((line for line in run.stdout.splitlines() if line.startswith('{')), 'null'))
    want = presets['onyx']
    applied = wait_for(lambda st: st['preset'] == 'manual' and close(st['values']['frost'], want['frost']))
    checks.check('settings-window-preset-list', window and window['options'] == [*presets, 'manual'] and window['labels'][-1] == 'Custom'
                 and window['start']['preset'] == 'manual', f'{json.dumps(window)}; {run.stderr[-300:]}')
    checks.check('settings-window-applies-a-preset-at-once', window and window['picked'] == {'preset': 'onyx', 'blur': want['blur']},
                 json.dumps(window))
    checks.check('settings-window-switches-to-custom-at-once', window and window['edited'] == {'preset': 'manual', 'blur': want['blur'] + 1.5}
                 and applied['preset'] == 'manual' and close(applied['values']['blur'], want['blur'] + 1.5),
                 f'window {json.dumps(window and window["edited"])}; Vitrin then has preset {applied["preset"]}, blur {applied["values"]["blur"]}')
    hidden = {'gap': False, 'menu-style': False, 'notification-style': True, 'notification-background': False, 'notification-radius': False,
              'notification-blur': False,
              'sample': True, 'published': True}
    checks.check('settings-window-tabs', window and window.get('tabs') == ['Style', 'Surfaces', 'Behavior'], json.dumps(window))
    below = window and 'menu' in window and {window[k].pop('below') for k in ('notification', 'glass', 'theme', 'menu')}
    checks.check('settings-window-puts-every-surface-right-below-the-picker', below and len(below) == 1, f'{below}')
    custom = {**hidden, 'notification-background': True, 'notification-radius': True}
    checks.check('settings-window-shows-the-picked-surface-and-its-glass-only-for-a-custom-molten-quartz-style', window and 'menu' in window
                 and window['notification'] == hidden and window['glass'] == {**custom, 'notification-blur': True} and window['theme'] == custom
                 and window['menu'] == {**hidden, 'menu-style': True, 'notification-style': False, 'sample': False, 'published': False},
                 json.dumps(window and {k: window.get(k) for k in ('notification', 'glass', 'theme', 'menu', 'error')}))
    write_settings(cin, home, {**BASELINE, 'notification-style': 'inherit', 'notification-background': 'glass', 'surface': 'panel'})
    wait_for(lambda st: st['preset'] == 'manual')


MATRIX_KINDS = ['menu', 'titlebar', 'tooltip', 'notification', 'osd', 'alttab']
MATRIX_STATES = [(False, 'inherit', 'glass'), (False, 'own', 'glass'), (False, 'own', 'theme'),
                 (True, 'inherit', 'glass'), (True, 'own', 'glass'), (True, 'own', 'theme')]


def check_matrix(cin, checks, home, env, procs, log):
    """Rotate every surface through every on, off, inherit and custom state over both global backgrounds, with its neighbours in other states."""
    for title, color, x, y in (('vitrin-one', '#c03030', 100, 100), ('vitrin-two', '#3030c0', 1300, 500)):
        open_window(cin, env, procs, log, title, color, 'ssd')
        cin.eval(f'global.__vt.placeWindow({json.dumps(title)}, {x}, {y}, 500, 350)')
    gset('org.cinnamon', 'alttab-switcher-style', "'icons+thumbnails'")
    radius, own_radius, own_lens = settings_value('radius', {}), 12, 11

    def menu():
        cin.eval('global.__vt.openMenu()')
        cin.try_wait('global.__vt.menuState().open', 5)
        time.sleep(0.6)
        st = cin.eval('global.__vt.menuState()')
        cin.eval('global.__vt.closeMenu()')
        time.sleep(0.3)
        classes = st['classes'].split()
        return {'styled': 'vitrin-menu' in classes, 'glass': 'vitrin-menu-glass' in classes and st['effects'] > 0, 'radius': st['radius'], 'lens': None}

    def float_(state):
        if not state:
            return None
        g = state['glass']
        return {'styled': any(c.startswith('vitrin-') for c in state['classes'].split()), 'glass': bool(g), 'radius': state['radius'],
                'lens': g and g['lens']}

    def tooltip():
        p = cin.eval('global.__vt.panels()')[0]
        calendar = next(a for a in p['applets'] if a['uuid'] == 'calendar@cinnamon.org')
        shown = '(() => { const t = global.__vt.tooltips(); return t.length ? t[0] : null; })()'
        cin.eval('global.__vt.move(960, 400)')
        cin.try_wait(f'!{shown}', 5)
        cin.eval('global.__vt.move(%d, %d)' % (calendar['x'] + calendar['width'] // 2, calendar['y'] + calendar['height'] // 2))
        cin.try_wait(shown, 5)
        time.sleep(0.5)
        state = cin.eval(shown)
        cin.eval('global.__vt.move(960, 400)')
        return float_(state)

    def notification():
        cin.eval('global.__vt.notify("vitrin-matrix")')
        cin.try_wait('(b => b && b.opacity === 255)(global.__vt.banner())', 5)
        time.sleep(0.4)
        state = cin.eval('global.__vt.banner()')
        cin.eval('global.__vt.dismiss()')
        cin.try_wait('!global.__vt.banner()', 5)
        return float_(state)

    def osd():
        cin.try_wait('!global.__vt.osd()', 5)
        cin.eval('global.__vt.showOsd()')
        cin.try_wait('(o => o && o.opacity === 255)(global.__vt.osd())', 3)
        time.sleep(0.3)
        state = cin.eval('global.__vt.osd()')
        cin.eval('global.__vt.hideOsd()')
        return float_(state)

    def alttab():
        cin.eval('global.__vt.key("Alt_L", true)')
        time.sleep(0.1)
        cin.eval('global.__vt.key("Tab", true); global.__vt.key("Tab", false)')
        cin.try_wait('(s => s && s.opacity === 255 && s.lists.length === 2)(global.__vt.alttab())', 5)
        time.sleep(0.4)
        state = cin.eval('global.__vt.alttab()')
        cin.eval('global.__vt.key("Alt_L", false)')
        cin.try_wait('!global.__vt.alttab()', 5)
        return float_(state and state['lists'][0])

    def titlebar(expect):
        test = f'(t => t && t.tracked === {json.dumps(expect)})(global.__vt.titlebars().find(t => t.title === "vitrin-one"))'
        cin.try_wait(test, 5)
        t = next((t for t in cin.eval('global.__vt.titlebars()') if t['title'] == 'vitrin-one'), None)
        return t and {'styled': t['tracked'], 'glass': t['tracked'] and t['layers'] > 0, 'radius': None, 'lens': t['lens']}

    observe = {'menu': menu, 'tooltip': tooltip, 'notification': notification, 'osd': osd, 'alttab': alttab}
    for background in ('glass', 'theme'):
        for turn in range(len(MATRIX_STATES)):
            panel = turn % 2 == 0
            states = {kind: MATRIX_STATES[(i + turn) % len(MATRIX_STATES)] for i, kind in enumerate(MATRIX_KINDS)}
            values = {'background': background, 'panel-enabled': panel}
            for kind, (enabled, style, own) in states.items():
                values.update({f'{kind}-enabled': enabled, f'{kind}-style': style})
                if style == 'own':
                    values.update({f'{kind}-background': own, f'{kind}-lens-width': own_lens})
                    if kind != 'titlebar':
                        values[f'{kind}-radius'] = own_radius
            write_settings(cin, home, values)
            applied = ' && '.join(f'JSON.stringify(c.{camel(k)}) === {json.dumps(json.dumps(v))}' for k, v in values.items())
            cin.try_wait(f'(c => {applied})(global.__vt.mod().config)', 10)
            time.sleep(1)
            p = cin.eval('global.__vt.panels()')[0]
            checks.check(f'matrix-{background}-turn{turn}-panel-{"on" if panel else "off"}',
                         ('bg' in p) == panel and (not panel or (p['bg']['effects'] > 0) == (background == 'glass')), json.dumps(p.get('bg')))
            for kind, (enabled, style, own) in states.items():
                custom = style == 'own'
                glass = (own if custom else background) == 'glass'
                shown = enabled and (kind != 'titlebar' or glass)
                got = titlebar(shown) if kind == 'titlebar' else observe[kind]()
                want = {'styled': shown, 'glass': shown and glass}
                ok = got is not None and {k: got[k] for k in want} == want
                if ok and shown and kind != 'titlebar':
                    ok = got['radius'] == (own_radius if custom else radius)
                if ok and shown and glass and got['lens'] is not None:
                    ok = (got['lens'] == own_lens) == custom
                label = f'{"on" if enabled else "off"}-{"custom-" + own if custom else "inherit"}'
                checks.check(f'matrix-{background}-{kind}-{label}', ok,
                             f'expected {want}, radius {own_radius if custom else radius}, {"own" if custom else "inherited"} lens; got {got}; '
                             f'neighbours {states}')
    gset('org.cinnamon', 'alttab-switcher-style', "'icons+preview'")
    write_settings(cin, home, {'background': 'glass', 'panel-enabled': True,
                               **{f'{kind}-{key}': settings_value(f'{kind}-{key}', {}) for kind in MATRIX_KINDS for key in ('enabled', 'style')}})


def check_stacking(cin, checks, display, tmp, p, env, procs, log):
    point = bar_samples(p)[1]
    shot = tmp / 'stacking.png'

    def sample():
        time.sleep(0.8)
        return screenshot(display, shot).getpixel(point)

    before = sample()
    windows = []
    for title, color in (('vitrin-red', '#d02020'), ('vitrin-blue', '#2020d0')):
        windows.append(open_window(cin, env, procs, log, title, color))
    time.sleep(1)
    under = (point[0] - 200, point[1] - 250, 400, 270)
    rects = [cin.eval('global.__vt.placeWindow(%s, %d, %d, %d, %d)' % (json.dumps(t), *under)) for t in ('vitrin-red', 'vitrin-blue')]
    cin.eval('global.__vt.raiseWindow("vitrin-red")')
    red = sample()
    cin.eval('global.__vt.raiseWindow("vitrin-blue")')
    blue = sample()
    cin.eval('global.__vt.placeWindow("vitrin-blue", 40, 40, 400, 270)')
    moved = sample()
    cin.eval('global.__vt.placeWindow("vitrin-red", 500, 40, 400, 270)')
    clear = sample()
    for window in windows:
        window.terminate()
        window.wait()
    reddish = lambda px: px[0] > px[2] + 60
    bluish = lambda px: px[2] > px[0] + 60
    covered = all(r[0] <= point[0] < r[0] + r[2] and r[1] <= point[1] < r[1] + r[3] for r in rects)
    checks.check('glass-follows-window-stacking-and-moves', covered and reddish(red) and bluish(blue) and reddish(moved)
                 and dist(clear, before) <= 12,
                 f'at {point}: before {before}, red on top {red}, blue on top {blue}, blue moved away {moved}, '
                 f'both moved away {clear}; window frames {rects}')


def check_titlebars(cin, checks, display, tmp, home, env, procs, log):
    shot = tmp / 'titlebars.png'
    lum = lambda px: 0.2126 * px[0] + 0.7152 * px[1] + 0.0722 * px[2]
    green = lambda px: px[1] - max(px[0], px[2])

    def capture(name=None):
        time.sleep(0.8)
        image = screenshot(display, shot)
        if name:
            OUT.mkdir(exist_ok=True)
            image.save(OUT / f'{name}.png')
        return image

    def state():
        time.sleep(0.8)
        return {t['title']: t for t in cin.eval('global.__vt.titlebars()')}

    def op(title, action):
        cin.eval(f'global.__vt.windowOp({json.dumps(title)}, {json.dumps(action)})')

    def place(title, x, y):
        cin.eval('global.__vt.placeWindow(%s, %d, %d, 700, 500)' % (json.dumps(title), x, y))

    def extensions(*uuids):
        gset('org.cinnamon', 'enabled-extensions', strv(uuids))
        loaded = ' && '.join(f"imports.ui.extensionSystem.runningExtensions.includes({json.dumps(u)})" for u in uuids) or 'true'
        cin.wait(loaded, 15)
        if UUID in uuids:
            cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 15)
        time.sleep(1)

    def glass(enabled):
        setting(cin, home, 'titlebar-enabled', enabled)
        time.sleep(0.5)

    def corners(f):
        x, y, w = f['frame'][0], f['frame'][1], f['frame'][2]
        return [(x + 1, y + 1), (x + 2, y + 1), (x + 1, y + 2), (x + w - 2, y + 1), (x + w - 3, y + 1), (x + w - 2, y + 2)]

    def worst(a, b, points):
        return max(dist(a.getpixel(pt), b.getpixel(pt)) for pt in points)

    extensions(UUID, ROUNDED_CORNERS)
    rc_file = home / '.config' / 'cinnamon' / 'spices' / ROUNDED_CORNERS / f'{ROUNDED_CORNERS}.json'
    for _ in range(50):
        if rc_file.exists():
            break
        time.sleep(0.1)
    write_settings(cin, home, {'auto-include': True}, ROUNDED_CORNERS)
    glass(True)
    for title, color, kind in (('vitrin-lower', '#00c000', 'ssd'), ('vitrin-upper', '#c000c0', 'ssd'), ('vitrin-csd', '#4060ff', 'csd')):
        open_window(cin, env, procs, log, title, color, kind)
    time.sleep(1)
    place('vitrin-lower', 300, 200)
    place('vitrin-upper', 600, 350)
    cin.eval('global.__vt.placeWindow("vitrin-csd", 1400, 60, 450, 250)')
    for title in ('vitrin-lower', 'vitrin-upper', 'vitrin-csd'):
        cin.eval(f'global.__vt.raiseWindow({json.dumps(title)})')
    st = state()
    low, up, csd = st['vitrin-lower'], st['vitrin-upper'], st['vitrin-csd']
    checks.check('title-bar-glass-on-decorated-windows-only',
                 low['tracked'] and up['tracked'] and low['layers'] == 1 and up['layers'] == 1 and not csd['tracked'] and csd['layers'] == 0
                 and 'vitrin-lower' in up['backdrop'] and 'vitrin-upper' not in low['backdrop'] and 'corner' in up['effects'],
                 json.dumps(st))

    limit = -(-up['bar'] * 3 // 4)
    write_settings(cin, home, {'lens-width': 40, 'blur': 3})
    time.sleep(0.5)
    followed = state()['vitrin-upper']['lens']
    mirrored = cin.eval("(() => { const s = imports.ui.main.settingsManager.uuids['vitrin']['vitrin']; "
                        "return [s.getValue('titlebar-blur'), s.getValue('menu-blur'), s.getValue('titlebar-lens-width')]; })()")
    checks.check('followed-values-are-mirrored', mirrored == [3, 3, limit], f'title bar blur, menu blur, title bar lens: {mirrored}')
    setting(cin, home, 'titlebar-style', 'own')
    time.sleep(0.5)
    own = cin.eval("(() => { const d = imports.ui.main.settingsManager.uuids['vitrin']['vitrin'].settingsData['titlebar-lens-width']; "
                   "return { max: d.max, value: d.value }; })()")
    checks.check('title-bar-lens-capped-to-three-quarters-of-the-bar', followed == limit and own['max'] == limit and own['value'] <= limit,
                 f'bar {up["bar"]} px, lens while following {followed}, own setting {own}')
    write_settings(cin, home, {'titlebar-style': 'inherit', 'blur': settings_value('blur', {})})
    cin.wait("global.__vt.mod().config.titlebarStyle === 'inherit'", 10)

    on = capture('1080p-titlebars-on')
    glass(False)
    off = capture('1080p-titlebars-off')
    glass(True)
    fx, fy, fw = up['frame'][:3]
    bar = up['bar']
    over_lower, over_wall = (fx + 60, fy + bar // 2), (fx + fw - 200, fy + bar // 2)
    checks.check('title-bar-shows-the-window-below',
                 green(on.getpixel(over_lower)) - green(on.getpixel(over_wall)) > 25 and green(off.getpixel(over_lower)) < 10
                 and dist(on.getpixel(over_wall), off.getpixel(over_wall)) > 20,
                 f'glass over the green window {on.getpixel(over_lower)}, over the wallpaper {on.getpixel(over_wall)}, '
                 f'original bar {off.getpixel(over_lower)}')
    region = [(x, y) for x in range(fx + fw // 2 - 80, fx + fw // 2 + 80) for y in range(fy + 4, fy + bar - 4)]
    bg = max(set(off.getpixel(pt) for pt in region), key=lambda c: sum(1 for pt in region if off.getpixel(pt) == c))
    text = [pt for pt in region if lum(off.getpixel(pt)) < lum(bg) - 80]
    drift = [lum(on.getpixel(pt)) - lum(off.getpixel(pt)) for pt in text]
    checks.check('title-text-stays-crisp', len(text) > 20 and sum(drift) / len(drift) < 25 and sum(1 for d in drift if abs(d) > 60) < len(drift) / 10,
                 f'{len(text)} text pixels, mean luminance change {sum(drift) / max(len(drift), 1):.1f}')
    checks.check('title-bar-glass-has-no-theme-color', lum(on.getpixel(over_wall)) < 80 < lum(off.getpixel(over_wall)),
                 f'glass over the near-black wallpaper {on.getpixel(over_wall)}, theme bar {off.getpixel(over_wall)}')
    near_text = set(text)
    ring = [pt for pt in region if pt not in near_text and lum(off.getpixel(pt)) > lum(bg) - 20
            and any((pt[0] + dx, pt[1] + dy) in near_text for dx in (-2, 0, 2) for dy in (-2, 0, 2))]
    halo = sum(lum(on.getpixel(pt)) for pt in ring) / max(len(ring), 1)
    checks.check('title-text-keeps-a-halo', len(ring) > 20 and halo > lum(on.getpixel(over_wall)) + 30,
                 f'{len(ring)} pixels around the title, mean luminance {halo:.1f}, plain glass {lum(on.getpixel(over_wall)):.1f}')
    checks.check('no-glass-outside-rounded-corners', worst(on, off, corners(up)) <= 12, f'worst corner difference {worst(on, off, corners(up))}')
    shadow = [(fx - 6, fy + 150), (fx + fw + 5, fy + 150)]
    checks.check('rounded-corners-shadow-unchanged', worst(on, off, shadow) <= 8, f'worst shadow difference {worst(on, off, shadow)}')

    def copy_of_upper():
        ax, ay = cin.eval('global.__vt.cloneWindow("vitrin-upper", 1200, 500)')
        image = capture()
        cin.eval('global.__vt.dropClone()')
        return image.getpixel((1200 + over_wall[0] - ax, 500 + over_wall[1] - ay)), capture().getpixel(over_wall)

    copied, after = copy_of_upper()
    checks.check('window-copies-leave-title-bar-glass-intact', dist(after, on.getpixel(over_wall)) <= 8
                 and min(dist(copied, on.getpixel(over_wall)), dist(copied, off.getpixel(over_wall))) <= 12,
                 f'copy {copied}, window after the copy {after}, glass {on.getpixel(over_wall)}, original bar {off.getpixel(over_wall)}')

    place('vitrin-upper', 200, 450)
    moved_up = state()['vitrin-upper']
    mx, my = moved_up['frame'][:2]
    moved = capture()
    outside, inside = (mx + 50, my + bar // 2), (mx + 200, my + bar // 2)
    checks.check('title-bar-glass-follows-moves', green(moved.getpixel(inside)) - green(moved.getpixel(outside)) > 25,
                 f'over the green window {moved.getpixel(inside)}, over the wallpaper {moved.getpixel(outside)}')
    place('vitrin-upper', 600, 350)

    gone = lambda t: not t['tracked'] and t['layers'] == 0
    kept = lambda t: t['tracked'] and t['layers'] == 1
    op('vitrin-upper', 'fullscreen')
    st = state()
    checks.check('fullscreen-window-culls-every-title-bar', gone(st['vitrin-upper']) and gone(st['vitrin-lower']), json.dumps(st))
    op('vitrin-upper', 'unfullscreen')
    st = state()
    checks.check('leaving-fullscreen-restores-title-bars', kept(st['vitrin-upper']) and kept(st['vitrin-lower']), json.dumps(st))

    cin.eval('global.__vt.fullscreenAnimated("vitrin-upper", 3000)')
    during = state()
    time.sleep(3)
    after = state()
    op('vitrin-upper', 'unfullscreen')
    checks.check('animating-window-culls-only-once-settled', kept(during['vitrin-lower']) and gone(after['vitrin-lower']),
                 json.dumps({'during': during['vitrin-lower'], 'after': after['vitrin-lower']}))
    time.sleep(0.8)

    op('vitrin-lower', 'maximize')
    cin.eval('global.__vt.raiseWindow("vitrin-lower")')
    st = state()
    checks.check('covering-window-culls-title-bars-below', gone(st['vitrin-upper']) and st['vitrin-lower']['tracked'] == (st['vitrin-lower']['bar'] > 0),
                 json.dumps(st))
    write_settings(cin, home, {'titlebar-skip-maximized': True})
    st = state()
    skipped = st['vitrin-lower']
    op('vitrin-lower', 'unmaximize')
    st = state()
    checks.check('maximized-windows-can-keep-the-theme-title-bar', skipped['bar'] > 0 and gone(skipped) and kept(st['vitrin-lower']),
                 json.dumps({'maximized': skipped, 'unmaximized': st['vitrin-lower']}))
    write_settings(cin, home, {'titlebar-skip-maximized': False})
    cin.eval('global.__vt.raiseWindow("vitrin-upper")')

    op('vitrin-upper', 'minimize')
    samples = []
    for _ in range(15):
        u = next(t for t in cin.eval('global.__vt.titlebars()') if t['title'] == 'vitrin-upper')
        samples.append((u['visible'], u['tracked']))
        time.sleep(0.05)
    checks.check('minimizing-window-keeps-glass-until-hidden', all(tracked == visible for visible, tracked in samples), str(samples))
    st = state()
    checks.check('minimized-window-has-no-glass', gone(st['vitrin-upper']) and kept(st['vitrin-lower']), json.dumps(st))
    op('vitrin-upper', 'unminimize')
    op('vitrin-upper', 'away')
    st = state()
    checks.check('window-on-another-workspace-has-no-glass', gone(st['vitrin-upper']) and kept(st['vitrin-lower']), json.dumps(st))
    op('vitrin-upper', 'back')
    cin.eval('global.__vt.raiseWindow("vitrin-upper")')
    st = state()

    cin.eval('global.__vt.countPaints()')
    time.sleep(2)
    paints = cin.eval('global.__vt.paints()')
    checks.check('idle-title-bars-do-not-repaint', kept(st['vitrin-upper']) and paints <= 3, f'{paints} frames in 2 s')

    extensions(UUID)
    st = state()
    plain_on = capture()
    copied, after = copy_of_upper()
    glass(False)
    plain_off = capture()
    glass(True)
    checks.check('window-copies-show-the-original-title-bar', dist(copied, plain_off.getpixel(over_wall)) <= 12
                 and dist(after, plain_on.getpixel(over_wall)) <= 8 and dist(plain_on.getpixel(over_wall), plain_off.getpixel(over_wall)) > 20,
                 f'copy {copied}, original bar {plain_off.getpixel(over_wall)}, glass {plain_on.getpixel(over_wall)}, window after the copy {after}')
    checks.check('no-glass-outside-theme-corners', kept(st['vitrin-upper']) and 'corner' not in st['vitrin-upper']['effects']
                 and worst(plain_on, plain_off, corners(st['vitrin-upper'])) <= 12,
                 f'worst corner difference {worst(plain_on, plain_off, corners(st["vitrin-upper"]))}, {json.dumps(st["vitrin-upper"])}')

    extensions(ROUNDED_CORNERS)
    st = state()
    checks.check('disabling-vitrin-keeps-rounded-corners', gone(st['vitrin-upper']) and gone(st['vitrin-lower'])
                 and 'corner' in st['vitrin-upper']['effects'], json.dumps(st))
    extensions(ROUNDED_CORNERS, UUID)
    st = state()
    late = capture()
    glass(False)
    late_off = capture()
    glass(True)
    checks.check('glass-added-after-rounded-corners-is-still-clipped', kept(st['vitrin-upper']) and 'corner' in st['vitrin-upper']['effects']
                 and worst(late, late_off, corners(st['vitrin-upper'])) <= 12,
                 f'worst corner difference {worst(late, late_off, corners(st["vitrin-upper"]))}')
    cin.eval('global.__vt.hideBackgrounds(true)')
    without = state()['vitrin-upper']['backdrop']
    cin.eval('global.__vt.hideBackgrounds(false)')
    again = state()['vitrin-upper']['backdrop']
    checks.check('title-bars-follow-replaced-wallpaper-actors', 'background' not in without and 'background' in again,
                 f'backdrop with the wallpaper actors gone {without}, and back {again}')
    watched = cin.eval('global.__vt.mod().watched.size')
    open_window(cin, env, procs, log, 'vitrin-brief', '#808000')
    cin.wait(f'global.__vt.mod().watched.size === {watched + 1}', 10)
    cin.eval('global.__vt.closeAnimated("vitrin-brief")')
    cin.wait('global.__vt.colorWindow("vitrin-brief") === null', 10)
    time.sleep(1.5)
    left = cin.eval('global.__vt.mod().watched.size')
    checks.check('closed-windows-are-forgotten', left == watched, f'{watched} windows watched before a window opened and closed, {left} after')


def check_tooltips(cin, checks, display, tmp, home, p):
    wall = Image.open(tmp / 'wall.png').convert('RGB')
    calendar = next(a for a in p['applets'] if a['uuid'] == 'calendar@cinnamon.org')
    spot = (calendar['x'] + calendar['width'] // 2, calendar['y'] + calendar['height'] // 2)
    away = (p['monitor']['width'] // 2, p['monitor']['height'] // 2)
    shown = '(() => { const t = global.__vt.tooltips(); return t.length ? t : null; })()'

    def leave():
        cin.eval('global.__vt.move(%d, %d)' % away)
        cin.wait(f'!{shown}', 5)

    def hover(name):
        leave()
        cin.eval('global.__vt.move(%d, %d)' % spot)
        cin.wait(shown, 5)
        time.sleep(0.6)
        return capture_float(display, tmp, wall, name, cin.eval(shown)[0], 40, p['monitor']['height'])

    children = cin.eval('global.__vt.uiChildren()')
    setting(cin, home, 'tooltip-enabled', True)
    glass = hover('1080p-tooltips-glass')
    leave()
    left = cin.eval('global.__vt.uiChildren()')
    setting(cin, home, 'tooltip-enabled', False)
    check_float(checks, 'tooltip', glass, hover('1080p-tooltips-theme'), children, left)
    cin.eval('global.__vt.move(%d, %d)' % away)


def check_notifications(cin, checks, display, tmp, home, env, procs, log):
    wall = Image.open(tmp / 'wall.png').convert('RGB')
    shown = 'global.__vt.banner()'
    enable = lambda on: setting(cin, home, 'notification-enabled', on)

    def show(name):
        cin.eval('global.__vt.notify("vitrin-note")')
        cin.wait(f'(b => b && b.opacity === 255 ? b : null)({shown})', 5)
        time.sleep(0.6)
        return capture_float(display, tmp, wall, name, cin.eval(shown), 60)

    def hide():
        cin.eval('global.__vt.dismiss()')
        cin.wait(f'!{shown}', 5)

    def settings_window(tab=1, surface='notification'):
        write_settings(cin, home, {'surface': surface})
        procs.append(subprocess.Popen(['/usr/share/cinnamon/cinnamon-settings/xlet-settings.py', 'extension', UUID, '-t', str(tab)],
                                      env=env, stdout=log, stderr=log))
        cin.wait('global.__vt.colorWindow("Vitrin") !== null', 30)
        return procs[-1]

    def demo(timeout=10):
        return cin.try_wait(f'(b => b && b.title === "Vitrin" ? b : null)({shown})', timeout)

    children = cin.eval('global.__vt.uiChildren()')
    enable(True)
    glass = show('1080p-notifications-glass')
    hide()
    left = cin.eval('global.__vt.uiChildren()')
    kept = cin.eval('global.__vt.noteClasses()')
    enable(False)
    theme = show('1080p-notifications-theme')
    hide()
    check_float(checks, 'notification', glass, theme, children, left, hidden='vitrin' not in kept,
                note=f'; the hidden notification keeps classes "{kept}"')

    enable(True)
    window = settings_window()
    note = demo()
    write_settings(cin, home, {'radius': 6})
    live = bool(cin.try_wait(f'(b => b && b.title === "Vitrin" && b.radius === 6 && b.glass && b.glass.radius === 6)({shown})', 10))
    write_settings(cin, home, {'radius': settings_value('radius', {})})
    time.sleep(2.5)
    cin.eval('global.__vt.colorWindow("Vitrin").delete(global.get_current_time())')
    window.wait(10)
    after = demo(2), cin.eval('global.__vt.settingsData()')['notification-preview']['value']
    closed = after == (None, 0)
    checks.check('notification-demo-while-tab-open', note and note['glass'] and live and closed,
                 f'demo {json.dumps(note)}; follows a radius change {live}; after closing: demo {json.dumps(after[0])}, flag {after[1]}, file ' + str(json.loads((home / '.config' / 'cinnamon' / 'spices' / UUID / f'{UUID}.json').read_text())['notification-preview']['value']))

    cin.eval('global.__vt.countSounds()')
    cin.eval('global.__vt.notify("vitrin-first")')
    cin.wait(f'(b => b && b.title === "vitrin-first")({shown})', 5)
    window = settings_window()
    time.sleep(2)
    cin.eval('global.__vt.dismiss()')
    queued = demo()
    time.sleep(6)
    stays = demo(1)
    cin.eval('global.__vt.colorWindow("Vitrin").delete(global.get_current_time())')
    window.wait(10)
    sounds = cin.eval('global.__vt.sounds()')
    checks.check('notification-demo-is-silent-and-stays', queued and stays and sounds == 1,
                 f'shown after the notification ahead of it {bool(queued)}, still up 6 s later {bool(stays)}; '
                 f'{sounds} notification sounds, expected 1 for the real notification only')

    flag = "global.__vt.settingsData()['notification-preview'].value"
    window = settings_window()
    first = demo() is not None
    open_window(cin, env, procs, log, 'vitrin-away', '#206020')
    cin.eval('global.__vt.raiseWindow("vitrin-away")')
    away = bool(cin.try_wait(f'(b => !b || b.title !== "Vitrin")({shown})', 5))
    cin.eval('global.__vt.notify("vitrin-real")')
    real = bool(cin.try_wait(f'(b => b && b.title === "vitrin-real")({shown})', 5))
    cin.eval('global.__vt.dismiss()')
    cin.eval('global.__vt.raiseWindow("Vitrin")')
    returned = demo() is not None
    cin.eval('global.__vt.colorWindow("Vitrin").delete(global.get_current_time())')
    window.wait(10)
    cin.eval('global.__vt.colorWindow("vitrin-away").delete(global.get_current_time())')
    checks.check('notification-demo-only-while-the-settings-window-has-focus', first and away and real and returned,
                 f'shown at first {first}; gone with another window focused {away}, and a real notification shows meanwhile {real}; '
                 f'back when the settings window is focused again {returned}')

    window = settings_window(0)
    time.sleep(2)
    other_tab = demo(1)
    window.terminate()
    window.wait(10)
    window = settings_window(1, 'menu')
    time.sleep(2)
    other_tab = other_tab or demo(1)
    window.terminate()
    window.wait(10)
    window = settings_window()
    crashed = demo() is not None
    window.kill()
    window.wait(10)
    gone = demo(3) is None
    cleared = bool(cin.try_wait(f'{flag} === 0', 5))
    write_settings(cin, home, {'notification-preview': window.pid})
    leftover = demo(2)
    gset('org.cinnamon', 'enabled-extensions', '[]')
    cin.wait('global.__vt.mod() === null', 10)
    gset('org.cinnamon', 'enabled-extensions', strv([UUID]))
    cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 10)
    restarted = cin.eval(flag)
    checks.check('notification-demo-needs-the-window', other_tab is None and crashed and gone and cleared and leftover is None and restarted == 0,
                 f'on another tab or surface {json.dumps(other_tab)}; shown before the window was killed {crashed}, gone after {gone}, '
                 f'and its flag cleared {cleared}; a stale flag shows {json.dumps(leftover)} and is {restarted} after Vitrin starts again')
    enable(False)


def check_osd(cin, checks, display, tmp, home):
    wall = Image.open(tmp / 'wall.png').convert('RGB')

    def show(name):
        cin.wait('!global.__vt.osd()', 5)
        cin.eval('global.__vt.showOsd()')
        cin.wait('(o => o && o.opacity === 255)(global.__vt.osd())', 2)
        time.sleep(0.3)
        shot = capture_float(display, tmp, wall, name, cin.eval('global.__vt.osd()'), 60)
        cin.eval('global.__vt.hideOsd()')
        return shot

    children = cin.eval('global.__vt.uiChildren()')
    setting(cin, home, 'osd-enabled', True)
    glass = show('1080p-osd-glass')
    cin.wait('!global.__vt.osd()', 5)
    left = cin.eval('global.__vt.uiChildren()')
    setting(cin, home, 'osd-enabled', False)
    theme = show('1080p-osd-theme')
    cin.wait('!global.__vt.osd()', 5)
    level = [20, 20, 22, 192] if 'vitrin-light' in glass[0]['classes'].split() else [255, 255, 255, 229]
    check_float(checks, 'osd', glass, theme, children, left, extra=glass[0]['level'] == level and theme[0]['level'] != level)


def check_alttab(cin, checks, display, tmp, home, env, procs, log):
    shot = tmp / 'alttab.png'
    wall = Image.open(tmp / 'wall.png').convert('RGB')
    for title, color in (('vitrin-one', '#c03030'), ('vitrin-two', '#3030c0')):
        open_window(cin, env, procs, log, title, color, 'ssd')
    cin.eval('global.__vt.placeWindow("vitrin-one", 100, 100, 400, 300)')
    cin.eval('global.__vt.placeWindow("vitrin-two", 1400, 600, 400, 300)')

    enable = lambda on: setting(cin, home, 'alttab-enabled', on)

    def hold(style, name, ready):
        gset('org.cinnamon', 'alttab-switcher-style', f"'{style}'")
        time.sleep(0.3)
        cin.eval('global.__vt.key("Alt_L", true)')
        time.sleep(0.1)
        cin.eval('global.__vt.key("Tab", true); global.__vt.key("Tab", false)')
        state = cin.try_wait(f'(s => s && s.opacity === 255 && {ready} ? s : null)(global.__vt.alttab())', 5) or cin.eval('global.__vt.alttab()')
        time.sleep(0.5)
        state = cin.eval('global.__vt.alttab()') or state
        image = screenshot(display, shot)
        OUT.mkdir(exist_ok=True)
        image.save(OUT / f'{name}.png')
        cin.eval('global.__vt.key("Alt_L", false)')
        cin.wait('!global.__vt.alttab()', 5)
        return state, image

    def pixel(image, item):
        x, y, w, h = item['box']
        pt = (x + w // 2, y + max(item['padding'] // 2, 1))
        return image.getpixel(pt), wall.getpixel(pt)

    children = cin.eval('global.__vt.uiChildren()')
    enable(True)
    glass, image = hold('icons+thumbnails', '1080p-alttab-glass', 's.lists.length === 2')
    left = cin.eval('global.__vt.uiChildren()')
    preview, _ = hold('icons+preview', '1080p-alttab-preview', 's.backdrop')
    enable(False)
    theme, theme_image = hold('icons+thumbnails', '1080p-alttab-theme', 's.lists.length === 2')
    gset('org.cinnamon', 'alttab-switcher-style', "'icons+preview'")
    radius = settings_value('radius', {})
    highlight = [255, 255, 255, int(0.16 * 255)]
    lists = glass['lists'] if glass else []
    theme_color = theme['lists'][0]['background'][:3] if theme and theme['lists'] else (0, 0, 0)
    pixels = [pixel(image, item) for item in lists]
    ok = len(lists) == 2 and all(
        'vitrin-alttab' in item['classes'].split() and 'vitrin-alttab-glass' in item['classes'].split()
        and item['glass'] and item['glass']['below'] and item['glass']['box'] == item['box'] and item['glass']['effects'] == 3
        and item['glass']['clones'] > 0 and item['radius'] == radius and item['glass']['radius'] == radius and item['padding'] == 13
        and item['background'][3] == 0 and item['border'] == 0 for item in lists)
    ok = ok and lists[0]['item'] and lists[0]['item']['background'] == highlight and lists[0]['item']['radius'] == 12
    ok = ok and all(dist(px, wall_px) < dist(px, theme_color) for px, wall_px in pixels)
    checks.check('alttab-glass', ok, f'{json.dumps(glass)}; list padding pixels and wallpaper {pixels}, theme {theme_color}')
    checks.check('alttab-closes-without-leftovers', left == children, f'{children} actors in the UI group before, {left} after the switcher closed')
    icons = preview['lists'][0] if preview and preview['lists'] else {}
    checks.check('alttab-glass-stays-under-the-list-in-preview-mode', preview and preview['backdrop'] and (icons.get('glass') or {}).get('below'),
                 json.dumps(preview))
    tl = theme['lists'] if theme else []
    checks.check('alttab-disable-restores-theme', len(tl) == 2 and all(not item['glass'] and 'vitrin' not in item['classes'] and item['radius'] != radius
                                                                         and item['background'][3] > 0 for item in tl),
                 json.dumps(theme))
    enable(False)
    for title in ('vitrin-one', 'vitrin-two'):
        cin.eval(f'global.__vt.colorWindow({json.dumps(title)}).delete(global.get_current_time())')


def check_hidden_strip(cin, checks, display, tmp, home, gap):
    if not cin.try_wait('(s => s.hidden && !s.moving)(global.__vt.sceneState())', 5):
        checks.check('hidden-panel-pauses-glass', False, json.dumps(cin.eval('global.__vt.sceneState()')))
        return
    time.sleep(0.5)
    p = cin.eval('global.__vt.panels()')[0]
    m = p['monitor']
    box = (max(p['x'], m['x']), max(p['y'], m['y']), min(p['x'] + p['width'], m['x'] + m['width']),
           min(p['y'] + p['height'], m['y'] + m['height']))
    paused = cin.eval('global.__vt.sceneState()')
    shots = []
    for visible in ('false', 'true'):
        cin.eval(f'global.__vt.forceScene({visible})')
        time.sleep(0.5)
        shots.append(screenshot(display, tmp / 'strip.png').crop(box).tobytes())
    cin.eval('global.__vt.forceScene(false)')
    setting(cin, home, 'gap', 0)
    time.sleep(0.5)
    flush = cin.eval('global.__vt.sceneState()')
    setting(cin, home, 'gap', gap)
    time.sleep(0.5)
    checks.check('hidden-panel-pauses-glass', box[2] > box[0] and box[3] > box[1] and paused['scene'] is False
                 and shots[0] == shots[1] and flush['scene'] is True,
                 f'strip {box}, paused {paused}, strip identical with clones shown: {shots[0] == shots[1]}, gap 0 while hidden {flush}')


def check_popups(cin, checks, sc, display, tmp, p, glass, shot_name, env, procs, log):
    scale = sc['scale']
    gap = settings_value('gap', {}) * scale
    side = settings_value('side-margin', {}) * scale
    radius = settings_value('radius', {})
    for name in POPUPS:
        short = name.replace('@cinnamon.org', '')
        if name == 'preview':
            procs.append(subprocess.Popen([sys.executable, '-c', WINDOW_PY], env=env, stdout=log, stderr=log))
            button = cin.wait('global.__vt.previewButton()', 10)
            time.sleep(1)
            cin.eval('global.__vt.move(%d, %d)' % tuple(button))
            if not cin.try_wait('global.__vt.popup("preview") !== null && global.__vt.popup("preview").isOpen', 5):
                checks.check(f'popup-{short}', False, 'did not open on hover')
                continue
            time.sleep(0.8)
            opened = None
        elif cin.eval(f'global.__vt.popup({json.dumps(name)}) !== null') is not True:
            checks.check(f'popup-{short}', False, 'not found')
            continue
        else:
            opened = cin.eval(f'global.__vt.openPopup({json.dumps(name)})')
            time.sleep(0.8)
        st = cin.eval(f'global.__vt.popupState({json.dumps(name)})')
        if name in ('calendar@cinnamon.org', 'sound@cinnamon.org', 'preview'):
            screenshot(display, tmp / 'popup.png')
            shutil.copy(tmp / 'popup.png', OUT / f'{shot_name}-{short}.png')
        cin.eval(f'global.__vt.closePopup({json.dumps(name)})')
        time.sleep(0.3)
        classes = st['classes'].split()
        m = st['monitor']
        inside = True
        if st['sourceVisible']:
            x, y, w, h = round(st['x']), round(st['y']), round(st['width']), round(st['height'])
            inset = (gap, side) if p['vertical'] else (side, gap)
            inside = x >= m['x'] + inset[0] - 1 and x + w <= m['x'] + m['width'] - inset[0] + 1 \
                and y >= m['y'] + inset[1] - 1 and y + h <= m['y'] + m['height'] - inset[1] + 1
        ok = st['open'] and 'vitrin-menu' in classes and ('vitrin-menu-glass' in classes) == glass \
            and st['effects'] == (3 if glass else 0) and st['radius'] == radius * scale \
            and (opened or st)['translation'] == [0, 0] and not (opened or st)['clipped'] and inside
        big = [i for i in st['icons'] if i['mapped'] and i['width'] > 24 * scale]
        ok = ok and not big and st['rowRadius'] in (None, (radius - math.ceil(radius / 2)) * scale)
        if glass and name == 'calendar@cinnamon.org':
            ok = ok and st['calendar'] is not None and st['calendar'][3] == 0
        if glass and st['slider']:
            ok = ok and st['slider'] in ([0, 0, 0, 38], [255, 255, 255, 63], [255, 255, 255, 64])
        if name == 'preview':
            concentric = (radius - math.ceil(radius / 2)) * scale
            ok = ok and st['thumbs'] and all(t['clip'] and t['round'] and 0 < t['round'] < radius * scale for t in st['thumbs']) \
                and st['itemRadius'] == concentric
        checks.check(f'popup-{short}', ok, f'opened {opened}, {json.dumps(st)}')


@functools.cache
def schema():
    return json.loads((FILES / '6.6' / 'settings-schema.json').read_text())


def settings_value(key, values):
    return values.get(key, schema()[key]['default'])


def check_margin_clicks(cin, checks, p, env, procs, log, edge_buttons, home):
    for title, color in (('vitrin-margin', '#20a040'), ('vitrin-other', '#4040c0')):
        open_window(cin, env, procs, log, title, color)
    time.sleep(1)
    bottom = p['y'] + p['height']
    frame = cin.eval('global.__vt.placeWindow("vitrin-margin", %d, %d, 200, %d)' % (p['x'] + 40, bottom - 250, 250))
    cin.eval('global.__vt.placeWindow("vitrin-other", 900, 100, 400, 300)')
    cin.eval('global.__vt.raiseWindow("vitrin-other")')
    time.sleep(0.5)
    focused = 'global.display.focus_window ? global.display.focus_window.get_title() : null'
    inside = (p['x'] + 120, p['y'] + p['height'] // 2)
    hits, focus = click_at(cin, inside, 0.6), cin.eval(focused)
    hover = '(() => { const P = global.__vt.list()[0]; return [P._mouseOnPanel(), P._mouseEntered]; })()'
    margin_hover = cin.eval(hover)
    applet = p['applets'][0]
    cin.eval('global.__vt.move(%d, %d)' % (applet['x'] + applet['width'] // 2, applet['y'] + applet['height'] // 2))
    time.sleep(0.4)
    bar_hover = cin.eval(hover)
    cin.eval('global.__vt.move(%d, %d)' % inside)
    time.sleep(0.4)
    checks.check('margin-is-not-hover-on-panel', margin_hover == [False, False] and bar_hover[0],
                 f'on panel / entered: in the margin after a click {margin_hover}, on the bar {bar_hover}')
    covers = frame[1] + frame[3] > inside[1]
    checks.check('margin-click-reaches-window-below', covers and focus == 'vitrin-margin' and hits == [],
                 f'window frame {frame}, click at {inside}, focused {focus}, applet hits {hits}')
    cin.eval('''global.__vtSeen = 0; global.__vtSeenId = global.stage.connect('captured-event', (a, e) =>
        (e.type() === imports.gi.Clutter.EventType.BUTTON_PRESS && global.__vtSeen++, imports.gi.Clutter.EVENT_PROPAGATE))''')
    cin.eval('global.__vt.click()')
    time.sleep(0.6)
    seen = cin.eval('(() => { global.stage.disconnect(global.__vtSeenId); return global.__vtSeen; })()')
    checks.check('margin-click-on-focused-window-skips-cinnamon', seen == 0 and cin.eval(focused) == 'vitrin-margin',
                 f'{seen} presses reached Cinnamon, focused {cin.eval(focused)}')
    cin.eval('global.__vt.raiseWindow("vitrin-other")')
    edge = (p['x'] + 120, bottom - 1)
    hits = click_at(cin, edge, 0.6)
    expected = [p['applets'][0]['uuid']] if edge_buttons else []
    checks.check('margin-edge-row-reaches-nearest-applet', hits == expected, f'click at {edge}, hits {hits}, expected {expected}')
    strip = '''(() => { const s = global.__vt.mod().panels.get(global.__vt.list()[0]); const z = s.zones[1];
        return [Math.round(z.get_height()), z.background_color.alpha]; })()'''
    setting(cin, home, 'edge-size', 6)
    flashing = cin.try_wait(f'(s => s[0] === 6 ? s : null)({strip})', 1) or cin.eval(strip)
    time.sleep(2.5)
    settled = cin.eval(strip)
    deep = (p['x'] + 120, bottom - 5)
    hits = click_at(cin, deep, 0.6)
    write_settings(cin, home, {'edge-size': settings_value('edge-size', {})})
    cin.wait(f"global.__vt.mod().config.edgeSize === {settings_value('edge-size', {})}", 10)
    time.sleep(2.5)
    checks.check('edge-size-sets-and-previews-the-strip', flashing == [6, 255] and settled == [6, 0] and hits == expected,
                 f'strip height and red alpha right after the change {flashing}, 2.5 s later {settled}; click at {deep} hits {hits}')
    count = '''(() => { const P = global.__vt.list()[0]; global.__vtCount = { hide: 0, show: 0, base: [P._hidePanel, P._showPanel] };
        P._hidePanel = () => { global.__vtCount.hide++; global.__vtCount.base[0](); };
        P._showPanel = () => { if (P._hidden) global.__vtCount.show++; global.__vtCount.base[1](); }; return true; })()'''
    counted = '''(() => { const P = global.__vt.list()[0]; [P._hidePanel, P._showPanel] = global.__vtCount.base;
        return [global.__vtCount.hide, global.__vtCount.show, P._hidden]; })()'''
    hidden = 'global.__vt.list()[0]._hidden'
    cin.eval('global.__vt.move(%d, %d)' % (p['x'] + p['width'] // 2, p['y'] + p['height'] // 2))
    gset('org.cinnamon', 'panels-autohide', strv([f'{p["id"]}:true']))
    time.sleep(0.8)
    area, m = cin.eval('global.__vt.panels()')[0]['workArea'], p['monitor']
    checks.check('autohide-panel-reserves-no-space', area == [m['x'], m['y'], m['width'], m['height']],
                 f'work area {area} on monitor {m} right after the shown panel was switched to auto-hide')
    cin.eval(count)
    cin.eval('global.__vt.move(%d, %d)' % inside)
    time.sleep(HIDE_DELAY / 1000 * 4)
    hides, shows, parked = cin.eval(counted)
    reveals = {}
    for name, point in (('margin edge', (p['x'] + 120, bottom - 1)), ('bar edge', (p['x'] + p['width'] // 2, bottom - 1))):
        cin.eval('global.__vt.move(%d, %d)' % inside)
        cin.try_wait(hidden, HIDE_DELAY / 1000 * 3)
        cin.eval('global.__vt.move(%d, %d)' % point)
        reveals[name] = bool(cin.try_wait(f'!{hidden}', 3))
    gset('org.cinnamon', 'panels-autohide', strv([f'{p["id"]}:false']))
    cin.wait(f'!{hidden}', 5)
    checks.check('autohide-stays-hidden-beside-the-bar', hides == 1 and shows == 0 and parked and all(reveals.values()),
                 f'with the pointer in a side margin: {hides} hides, {shows} shows, hidden {parked}; reveals from the edge {reveals}')
    for title in ('vitrin-margin', 'vitrin-other'):
        cin.eval(f'global.__vt.colorWindow({json.dumps(title)}).delete(global.get_current_time())')
    time.sleep(0.5)


def edge_corners(p):
    x0, y0 = p['x'], p['y']
    x1, y1 = p['x'] + p['width'] - 1, p['y'] + p['height'] - 1
    return {0: [(x0, y0), (x1, y0)], 1: [(x0, y1), (x1, y1)], 2: [(x0, y0), (x0, y1)], 3: [(x1, y0), (x1, y1)]}[p['position']]


def bar_edges(image, wall, p):
    """Edges of the bar on a near-black wallpaper, where the frosted glass is a little brighter than its surroundings."""
    lum = lambda px: sum(px[:3]) / 3
    outside = lum(wall.getpixel((p['x'], p['y'])))
    mid_x, mid_y = p['x'] + p['width'] // 2, p['y'] + p['height'] // 2
    inside = lum(image.getpixel((mid_x, mid_y)))
    bright = lambda px: lum(px) > (outside + inside) / 2
    column = [y for y in range(p['y'], p['y'] + p['height']) if bright(image.getpixel((mid_x, y)))]
    row = [x for x in range(p['x'], p['x'] + p['width']) if bright(image.getpixel((x, mid_y)))]
    if not column or not row:
        return None
    return {'top': column[0], 'bottom': column[-1], 'left': row[0], 'right': row[-1]}


def bar_samples(p):
    """Points along the middle of the bar that no applet covers."""
    apps = p['applets']
    if p['vertical']:
        lo = max([a['y'] + a['height'] for a in apps if a['y'] < p['y'] + p['height'] / 2], default=p['y'])
        hi = min([a['y'] for a in apps if a['y'] >= p['y'] + p['height'] / 2], default=p['y'] + p['height'])
        mid = p['x'] + p['width'] // 2
        return [(mid, int(lo + (hi - lo) * f)) for f in (0.3, 0.5, 0.7)]
    lo = max([a['x'] + a['width'] for a in apps if a['x'] < p['x'] + p['width'] / 2], default=p['x'])
    hi = min([a['x'] for a in apps if a['x'] >= p['x'] + p['width'] / 2], default=p['x'] + p['width'])
    mid = p['y'] + p['height'] // 2
    return [(int(lo + (hi - lo) * f), mid) for f in (0.3, 0.5, 0.7)]


def boot(sc, tmp, procs):
    """Start Xorg, Cinnamon and the wallpaper, then enable Vitrin with the scenario's settings."""
    w, h = sc['res']
    home = Path(os.environ['HOME'])
    make_wallpaper(tmp / 'wall.png', w, h, sc['wallpaper'])
    ext_dir = home / '.local' / 'share' / 'cinnamon' / 'extensions'
    if not os.environ.get('VITRIN_SYSTEM'):
        ext_dir.mkdir(parents=True)
        (ext_dir / UUID).symlink_to(FILES)
    if sc.get('titlebars'):
        rc = ROOT / 'build' / ROUNDED_CORNERS
        if not rc.exists():
            raise RuntimeError(f'{rc} is missing: run tests/integration/rounded-corners.sh first')
        ext_dir.mkdir(parents=True, exist_ok=True)
        (ext_dir / ROUNDED_CORNERS).symlink_to(rc)

    ids = sorted(sc['panels'])
    gset('org.cinnamon', 'panels-enabled', strv(f'{i}:0:{sc["panels"][i]}' for i in ids))
    gset('org.cinnamon', 'panels-height', strv(f'{i}:{sc["height"]}' for i in ids))
    gset('org.cinnamon', 'panels-autohide', strv(f'{i}:{sc["autohide"]}' for i in ids))
    gset('org.cinnamon', 'panels-hide-delay', strv(f'{i}:{HIDE_DELAY}' for i in ids))
    gset('org.cinnamon', 'panels-show-delay', strv(f'{i}:0' for i in ids))
    gset('org.cinnamon', 'enabled-applets', strv(a for i in ids for a in applets(i, sc['show_desktop'] and i == ids[0],
                                                                                sc.get('popups') and i == ids[0])))
    gset('org.cinnamon', 'enabled-extensions', '[]')
    gset('org.cinnamon', 'hotcorner-layout', strv(['expo:false:0', 'scale:false:0', 'scale:false:0', 'desktop:false:0']))
    gset('org.cinnamon', 'startup-animation', 'false')
    if sc['cinnamon_theme']:
        gset('org.cinnamon.theme', 'name', f"'{sc['cinnamon_theme']}'")
    gset('org.cinnamon.desktop.interface', 'scaling-factor', f'uint32 {sc["scale"]}')

    xorg, display = start_xorg(tmp, w, h)
    procs.append(xorg)
    env = dict(os.environ, DISPLAY=display, GDK_SCALE='1')
    log = open(tmp / 'cinnamon.log', 'w')
    if sc.get('xsettings'):
        procs.append(subprocess.Popen(['/usr/libexec/csd-xsettings'], env=env, stdout=log, stderr=log))
    procs.append(subprocess.Popen(['cinnamon'], env=env, stdout=log, stderr=log))

    cin = Cinnamon()
    cin.wait('imports.ui.appletManager.appletsLoaded === true', 60)
    cin.wait('imports.ui.main.runState === imports.ui.main.RunState.RUNNING', 20)
    procs.append(subprocess.Popen([sys.executable, '-c', WALLPAPER_PY, str(tmp / 'wall.png')], env=env, stdout=log, stderr=log))
    cin.wait('global.bottom_window_group.get_n_children() > 0', 20)
    time.sleep(2)
    cin.eval(JS_HELPERS)
    before = cin.eval('global.__vt.panels()')
    menu_before = cin.eval('global.__vt.menuSnapshot()')

    gset('org.cinnamon', 'enabled-extensions', strv([UUID]))
    cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0')
    settings_file = home / '.config' / 'cinnamon' / 'spices' / UUID / f'{UUID}.json'
    for _ in range(50):
        if settings_file.exists():
            break
        time.sleep(0.1)
    if sc['settings']:
        write_settings(cin, home, sc['settings'])
        key, value = next(iter(sc['settings'].items()))
        prop = key.split('-')[0] + ''.join(part.title() for part in key.split('-')[1:])
        cin.wait(f'JSON.stringify(global.__vt.mod().config["{prop}"]) === {json.dumps(json.dumps(value))}')
    time.sleep(1.5)
    return cin, display, env, log, before, menu_before


def run_scenario(name, tmp):
    sc = scenario(name)
    w, h = sc['res']
    home = Path(os.environ['HOME'])
    checks = Checks()
    procs = []
    try:
        cin, display, env, log, before, menu_before = boot(sc, tmp, procs)

        gap = settings_value('gap', sc['settings'])
        pad = settings_value('inner-padding', sc['settings'])
        glass = settings_value('background', sc['settings']) == 'glass'
        scale = sc['scale']
        after = cin.eval('global.__vt.panels()')
        mon = after[0]['monitor']
        checks.check('resolution', (mon['width'], mon['height']) == (w, h), f'{mon["width"]}x{mon["height"]}')
        checks.check('loaded', len(after) == len(sc['panels']), f'{len(after)} panels')
        if os.environ.get('VITRIN_SYSTEM'):
            where = cin.eval(f"imports.ui.extension.getExtension('{UUID}').dir.get_path()")
            checks.check('loaded-from-package', where.startswith(f'/usr/share/cinnamon/extensions/{UUID}'), where)
        checks.check('no-errors', not cin.eval('global.__vt.errors()'), str(cin.eval('global.__vt.errors()')))

        for b, p in zip(before, after):
            tag = f'panel{p["id"]}'
            checks.check(f'{tag}-thickness', p['thickness'] == b['thickness'] + 2 * (gap + pad) * scale,
                         f'{b["thickness"]} -> {p["thickness"]} (gap {gap}, inner padding {pad}, scale {scale})')
            checks.check(f'{tag}-style-class', 'vitrin' in p['classes'].split() and ('vitrin-glass' in p['classes'].split()) == glass,
                         p['classes'])
            checks.check(f'{tag}-icon-size-unchanged', p['content'] == b['content'], f'{b["content"]} -> {p["content"]}')
            m = p['monitor']
            at_edge = {0: p['y'] == m['y'], 1: p['y'] + p['height'] == m['y'] + m['height'],
                       2: p['x'] == m['x'], 3: p['x'] + p['width'] == m['x'] + m['width']}[p['position']]
            checks.check(f'{tag}-at-edge', at_edge or p['hidden'], f'x={p["x"]} y={p["y"]}')
            if sc['autohide'] == 'false':
                wx, wy, ww, wh = p['workArea']
                reserved = {0: wy - m['y'], 1: m['y'] + m['height'] - wy - wh, 2: wx - m['x'], 3: m['x'] + m['width'] - wx - ww}[p['position']]
                checks.check(f'{tag}-reserves-its-space', reserved == p['thickness'],
                             f'work area {p["workArea"]} on monitor {m} leaves {reserved} px for a panel {p["thickness"]} px thick')
            checks.check(f'{tag}-background', p['bg']['effects'] == (3 if glass and settings_value('blur', sc['settings']) > 0 else 1 if glass else 0)
                         and (p['bg']['clones'] > 0) == glass, json.dumps(p['bg']))

        shot = tmp / 'shot.png'
        image = screenshot(display, shot)
        OUT.mkdir(exist_ok=True)
        shutil.copy(shot, OUT / f'{name}.png')
        wall = Image.open(tmp / 'wall.png').convert('RGB')
        for p in after:
            tag = f'panel{p["id"]}'
            if p['hidden']:
                continue
            corner = edge_corners(p)[0]
            checks.check(f'{tag}-corner-shows-wallpaper', dist(image.getpixel(corner), wall.getpixel(corner)) <= 30,
                         f'{image.getpixel(corner)} vs {wall.getpixel(corner)}')
            samples = bar_samples(p)
            if glass:
                diffs = [dist(image.getpixel(s), wall.getpixel(s)) for s in samples]
                if sc['wallpaper'] == 'color':
                    checks.check(f'{tag}-glass-tints-backdrop', all(2 <= d <= 90 for d in diffs), f'diffs {diffs} at {samples}')
                    cross = int(gap * scale)
                    thickness = p['thickness']
                    offsets = [cross + i for i in range(4)] + [thickness - 1 - cross - i for i in range(4)]
                    rim = [(p['x'] + o, s[1]) if p['vertical'] else (s[0], p['y'] + o) for s in samples for o in offsets]
                    rim_diffs = [dist(image.getpixel(pt), wall.getpixel(pt)) for pt in rim]
                    checks.check(f'{tag}-no-color-lines-on-rim', all(d <= 100 for d in rim_diffs),
                                 f'worst {max(rim_diffs)} at {rim[rim_diffs.index(max(rim_diffs))]}')
                else:
                    checks.check(f'{tag}-glass-follows-backdrop', all(d <= 60 for d in diffs), f'diffs {diffs} at {samples}')
                if sc['wallpaper'] == 'dark' and not p['vertical']:
                    side = settings_value('side-margin', sc['settings'])
                    edges = bar_edges(image, wall, p)
                    expected_edges = {'top': p['y'] + gap * scale, 'bottom': p['y'] + p['height'] - gap * scale - 1,
                                      'left': p['x'] + side * scale, 'right': p['x'] + p['width'] - side * scale - 1}
                    checks.check(f'{tag}-glass-edge-position', edges == expected_edges, f'measured {edges}, expected {expected_edges}')
                if sc['wallpaper'] == 'dark':
                    inner = int(gap * scale) + 1
                    rim = (p['x'] + inner, samples[1][1]) if p['vertical'] else (samples[1][0], p['y'] + inner)
                    checks.check(f'{tag}-no-bright-outline', dist(image.getpixel(rim), wall.getpixel(rim)) <= 40,
                                 f'rim {image.getpixel(rim)} vs wallpaper {wall.getpixel(rim)} at {rim}')
            else:
                color = p['bg']['color']
                diffs = [dist(image.getpixel(s), color) for s in samples]
                checks.check(f'{tag}-theme-color', all(d <= 12 for d in diffs), f'diffs {diffs} to {color}')
                x1 = p['x'] + int(p['bg']['x1'])
                y1 = p['y'] + int(p['bg']['y1'])
                px = image.getpixel((x1, y1))
                checks.check(f'{tag}-rounded-corner', dist(px, wall.getpixel((x1, y1))) < dist(px, color),
                             f'{px} wall {wall.getpixel((x1, y1))} bar {color}')

        edge_buttons = settings_value('edge-buttons', sc['settings'])
        for p in after:
            tag = f'panel{p["id"]}'
            if p['hidden'] or not p['applets']:
                continue
            for corner, applet in zip(edge_corners(p), (p['applets'][0], p['applets'][-1])):
                hits = click_at(cin, corner)
                expected = [applet['uuid']] if edge_buttons else []
                checks.check(f'{tag}-corner-click-{corner[0]}x{corner[1]}', hits == expected, f'hits {hits}, expected {expected}')
            if sc.get('margin_clicks'):
                check_margin_clicks(cin, checks, p, env, procs, log, edge_buttons, home)
            for applet in (p['applets'][0], p['applets'][-1]):
                cin.eval('global.__vt.move(%d, %d)' % (applet['x'] + applet['width'] // 2, applet['y'] + applet['height'] // 2))
                time.sleep(0.4)
                style = cin.eval('global.__vt.hoverStyle(%d, %d)' % (applet['x'] + applet['width'] // 2, applet['y'] + applet['height'] // 2))
                round_menu = applet['uuid'] == 'menu@cinnamon.org' and settings_value('round-menu', sc['settings'])
                radius = 999 if round_menu else settings_value('highlight-radius', sc['settings'])
                ok = style and style['hover'] and style['radius'] == radius * scale
                if glass and applet['uuid'] != 'cornerbar@cinnamon.org':
                    ok = ok and style['background'][:3] == [255, 255, 255] and 30 <= style['background'][3] <= 50
                checks.check(f'{tag}-hover-capsule-{applet["uuid"]}', ok, json.dumps(style))
        cin.eval('global.__vt.move(%d, %d)' % (w // 2, h // 2))

        attention = cin.eval('global.__vt.attentionStyle()')
        filled = attention and attention['gradient'] == 0 and 180 <= attention['background'][3] <= 200
        checks.check('attention-highlight', attention and attention['radius'] == settings_value('highlight-radius', sc['settings']) * scale
                     and (filled if attention['themeColor'] else attention['background'][3] == 0), json.dumps(attention))

        expected_light = EXPECTED_LIGHT.get(sc['wallpaper']) if glass else [False, False]
        if expected_light is not None and sc['panels'][min(sc['panels'])] in ('bottom', 'top'):
            code = f'JSON.stringify(global.__vt.glyphs(global.__vt.list()[0]).light) === {json.dumps(json.dumps(expected_light))}'
            cin.try_wait(code, 5)
            glyphs = cin.eval('global.__vt.glyphs(global.__vt.list()[0])')
            ok = glyphs['light'] == expected_light
            if glyphs['clock']:
                dark = max(glyphs['clock']) < 60
                ok = ok and dark == expected_light[1]
            checks.check('adaptive-glyphs', ok, f'{json.dumps(glyphs)}, expected light {expected_light}')
            if sc['wallpaper'] == 'white':
                cin.eval('global.__vt.addTrayGlyph()')
                time.sleep(1.5)
                icons = cin.eval('global.__vt.glyphs(global.__vt.list()[0])')['icons']
                tray = [i for i in icons if i['name'] == 'dialog-information-symbolic']
                color = [i for i in icons if i['name'] and not re.search(r'(^|\s)xsi-|-symbolic', i['name'])]
                checks.check('untagged-symbolic-icon-adapts', tray and tray[0]['glyph'] and max(tray[0]['fg']) < 60, json.dumps(tray))
                checks.check('color-icons-untouched', color and not any(i['glyph'] for i in color), json.dumps(color))
                checks.check('no-glyph-left-faded', all(i['opacity'] == 255 for i in icons), json.dumps(icons))
                cin.eval('global.__trayGlyph.destroy()')

        if sc.get('timing'):
            first_frame = []
            for _ in range(3):
                cin.eval('global.__vt.armFirstFrame()')
                window = subprocess.Popen([sys.executable, '-c', WINDOW_PY], env=env, stdout=log, stderr=log)
                procs.append(window)
                timing = cin.wait('global.__timing.light ? global.__timing : null', 5)
                first_frame.append(timing['light'] - timing['frame'])
                if first_frame[-1] < 250:
                    break
                window.terminate()
                window.wait()
                cin.wait('global.__vt.list().every(p => !p._hidden && !global.__vt.light(p))', 10)
            else:
                window = subprocess.Popen([sys.executable, '-c', WINDOW_PY], env=env, stdout=log, stderr=log)
                procs.append(window)
            checks.check('switch-after-first-frame', min(first_frame) < 250,
                         f'{first_frame} ms after the window first drew; best of up to 3 attempts, since a CPU-rendered desktop under load can miss once')
            cin.wait('global.__vt.list()[0]._hidden', 5)
            attempts = []
            for _ in range(3):
                cin.eval('global.__vt.showDark()')
                timing = cin.wait('global.__timing.light ? global.__timing : null', 5)
                attempts.append(timing['light'] - timing['show'])
                if attempts[-1] < 100:
                    break
                cin.eval('global.__vt.list()[0]._hidePanel()')
                cin.wait('global.__vt.list()[0]._hidden', 5)
                time.sleep(0.4)
            checks.check('ready-when-sliding-in', min(attempts) < 100,
                         f'{attempts} ms after the panel started to show; best of up to 3 attempts, since a CPU-rendered desktop under load can miss once')
            window.terminate()
            window.wait()
            cin.wait('global.__vt.list().every(p => !p._hidden)', 5)

        if sc['autohide'] == 'intel':
            instant = settings_value('instant-hide', sc['settings'])
            time.sleep(HIDE_DELAY / 1000 + 0.5)
            cin.eval('global.__vt.armDodge()')
            window = subprocess.Popen([sys.executable, '-c', WINDOW_PY], env=env, stdout=log, stderr=log)
            procs.append(window)
            dodge = cin.wait('global.__dodge.t1 ? global.__dodge : null', 10)
            took = dodge['t1'] - dodge['t0']
            if instant:
                checks.check('dodge-instant', took < HIDE_DELAY - 100, f'hid {took} ms after the window appeared')
            else:
                checks.check('dodge-uses-delay', took >= HIDE_DELAY, f'hid {took} ms after the window appeared')
            if glass:
                check_hidden_strip(cin, checks, display, tmp, home, gap)
            window.terminate()
            window.wait()
            cin.wait('global.__vt.list().every(p => !p._hidden)', 5)
            checks.check('dodge-shows-again', True)

        cin.wait('global.__vt.list().every(p => !p.actor.get_transition("x") && !p.actor.get_transition("y"))', 5)
        positions = [(a['x'], a['y']) for p in cin.eval('global.__vt.panels()') for a in p['applets']]
        cin.eval('global.__vt.countSaves()')
        write_settings(cin, home, {'radius': settings_value('radius', sc['settings']) + 8})
        time.sleep(0.8)
        saves = cin.eval('global.__vt.saves()')
        moved = [(a['x'], a['y']) for p in cin.eval('global.__vt.panels()') for a in p['applets']]
        checks.check('radius-keeps-buttons-in-place', moved == positions, f'{positions} -> {moved}')
        checks.check('style-change-saves-settings-once', saves == 1, f'{saves} settings file writes to mirror a new corner radius')

        new_gap = gap + 6
        write_settings(cin, home, {'gap': new_gap})
        expected = [b['thickness'] + 2 * (new_gap + pad) * scale for b in before]
        cin.try_wait(f'JSON.stringify(global.__vt.panels().map(p => p.thickness)) === {json.dumps(json.dumps(expected))}', 10)
        actual = [p['thickness'] for p in cin.eval('global.__vt.panels()')]
        checks.check('live-gap-change', actual == expected, f'thickness {actual}, expected {expected}')

        p = cin.eval('global.__vt.panels()')[0]
        applet = p['applets'][-1]
        center = (applet['x'] + applet['width'] // 2, applet['y'] + applet['height'] // 2)
        cin.eval('global.__vt.move(%d, %d)' % center)
        time.sleep(0.4)
        write_settings(cin, home, {'highlight-radius': 13})
        time.sleep(0.6)
        style = cin.eval('global.__vt.hoverStyle(%d, %d)' % center)
        checks.check('live-highlight-radius-change', style and style['radius'] == 13 * scale, json.dumps(style))
        cin.eval('global.__vt.move(%d, %d)' % (w // 2, h // 2))

        if glass and sc['wallpaper'] == 'color':
            lum = lambda px: 0.2126 * px[0] + 0.7152 * px[1] + 0.0722 * px[2]
            p = cin.eval('global.__vt.panels()')[0]
            levels = {}
            for frost in (0.5, -0.5):
                write_settings(cin, home, {'frost': frost})
                time.sleep(0.8)
                image = screenshot(display, shot)
                levels[frost] = [round(lum(image.getpixel(pt)) - lum(wall.getpixel(pt))) for pt in bar_samples(p)]
            checks.check('frost-whitens-and-darkens', all(d > 20 for d in levels[0.5]) and all(d < -20 for d in levels[-0.5]),
                         f'bar minus wallpaper luminance: {levels}')
            write_settings(cin, home, {'frost': settings_value('frost', sc['settings'])})

        other = 'theme' if glass else 'glass'
        write_settings(cin, home, {'background': other})
        cin.wait(f'global.__vt.panels().every(p => p.bg && (p.bg.effects > 0) === {json.dumps(other == "glass")})', 10)
        checks.check('switch-background', True, other)
        write_settings(cin, home, {**BASELINE, **{k: settings_value(k, sc['settings']) for k in ('radius', 'gap', 'highlight-radius', 'background')}})
        cin.wait(f'global.__vt.panels().every(p => p.bg && (p.bg.effects > 0) === {json.dumps(glass)})', 10)
        cin.try_wait(f'JSON.stringify(global.__vt.panels().map(p => p.thickness)) === {json.dumps(json.dumps([b["thickness"] + 2 * (gap + pad) * scale for b in before]))}', 10)
        cin.wait(f'global.__vt.mod().config.frost === {BASELINE["frost"]}', 10)
        if sc.get('stacking'):
            check_stacking(cin, checks, display, tmp, cin.eval('global.__vt.panels()')[0], env, procs, log)
        if sc.get('fullscreen'):
            check_fullscreen(cin, checks, home, env, procs, log)
        if sc.get('presets'):
            check_presets(cin, checks, home, display, env)
        if sc.get('titlebars'):
            check_titlebars(cin, checks, display, tmp, home, env, procs, log)
        if sc.get('tooltips'):
            check_tooltips(cin, checks, display, tmp, home, cin.eval('global.__vt.panels()')[0])
        if sc.get('notifications'):
            check_notifications(cin, checks, display, tmp, home, env, procs, log)
        if sc.get('osd'):
            check_osd(cin, checks, display, tmp, home)
        if sc.get('alttab'):
            check_alttab(cin, checks, display, tmp, home, env, procs, log)
        if sc.get('matrix'):
            check_matrix(cin, checks, home, env, procs, log)

        if sc.get('menu'):
            saved = cin.eval('global.__vt.settingsData()')
            check_menu(cin, checks, sc, display, tmp, cin.eval('global.__vt.panels()')[0], saved['background']['value'] == 'glass', f'{name}-menu')
            setting(cin, home, 'background', 'theme')
            cin.eval('global.__vt.openMenu()')
            time.sleep(0.8)
            icons = cin.eval('global.__vt.menuState()')['icons']
            cin.eval('global.__vt.closeMenu()')
            tagged = [i['name'] for i in icons if i['tagged']]
            checks.check('theme-menu-icons-untouched', icons and not tagged, f'{len(icons)} symbolic icons, tagged: {tagged[:6]}')
            setting(cin, home, 'background', saved['background']['value'])
            time.sleep(0.5)
        if sc.get('popups'):
            saved = cin.eval('global.__vt.settingsData()')
            check_popups(cin, checks, sc, display, tmp, cin.eval('global.__vt.panels()')[0], saved['background']['value'] == 'glass',
                         name, env, procs, log)
        if sc.get('menu_independent'):
            setting(cin, home, 'menu-style', 'own')
            time.sleep(0.5)
            saved = cin.eval('global.__vt.settingsData()')
            styled = cin.eval('global.__vt.mod().Lib.TARGETS.menu')
            uncopied = [k for k in styled if saved[f'menu-{k}']['value'] != saved[k]['value']]
            checks.check('menu-uncouple-copies-panel-style', styled and not uncopied, f'not copied: {uncopied}')
            write_settings(cin, home, {'menu-radius': 8, 'menu-background': 'theme'})
            time.sleep(1)
            cin.eval('global.__vt.openMenu()')
            time.sleep(0.8)
            state = cin.eval('global.__vt.menuState()')
            cin.eval('global.__vt.closeMenu()')
            panel_radius = cin.eval('global.__vt.panelGlassRadius()')
            checks.check('menu-independent-style', state['radius'] == 8 * scale and 'vitrin-menu-glass' not in state['classes'].split()
                         and state['effects'] == 0 and panel_radius == settings_value('radius', {}) * scale,
                         f'{json.dumps(state)}, panel glass radius {panel_radius}')
            write_settings(cin, home, {'menu-style': 'inherit'})
            time.sleep(1)
            cin.eval('global.__vt.openMenu()')
            time.sleep(0.8)
            state = cin.eval('global.__vt.menuState()')
            cin.eval('global.__vt.closeMenu()')
            checks.check('menu-follows-again', state['radius'] == settings_value('radius', {}) * scale and state['effects'] == 3,
                         json.dumps(state))

        if sc.get('lifecycle') and sc.get('popups'):
            untouched = lambda st: st and 'vitrin' not in st['classes'] and not st['effects'] and not st['own']
            setting(cin, home, 'menu-enabled', False)
            states = {}
            for which in ('home', 'calendar@cinnamon.org'):
                if which == 'home':
                    cin.eval('global.__vt.openMenu()')
                    time.sleep(0.6)
                    st = cin.eval('global.__vt.menuState()')
                    states[which] = {'classes': st['classes'], 'effects': st['effects'], 'own': []}
                    cin.eval('global.__vt.closeMenu()')
                else:
                    cin.eval(f'global.__vt.openPopup({json.dumps(which)})')
                    time.sleep(0.6)
                    states[which] = cin.eval(f'global.__vt.popupState({json.dumps(which)})')
                    cin.eval(f'global.__vt.closePopup({json.dumps(which)})')
            tracked = cin.eval('global.__vt.mod().menus.size')
            checks.check('menus-switch-off-leaves-popups-alone', cin.eval('global.__vt.protoRestored()') and tracked == 0
                         and all(untouched(st) for st in states.values()), json.dumps({'tracked': tracked, **states})[:600])
            setting(cin, home, 'menu-enabled', True)
            cin.eval('global.__vt.openPopup("calendar@cinnamon.org")')
            time.sleep(0.6)
            st = cin.eval('global.__vt.popupState("calendar@cinnamon.org")')
            cin.eval('global.__vt.closePopup("calendar@cinnamon.org")')
            checks.check('menus-switch-on-styles-again', st and 'vitrin-menu' in st['classes'] and not cin.eval('global.__vt.protoRestored()'),
                         json.dumps(st and {k: st[k] for k in ('classes', 'effects')}))

            write_settings(cin, home, {'panel-enabled': False})
            cin.wait('global.__vt.mod().config.panelEnabled === false && global.__vt.mod().panels.size === 0', 10)
            time.sleep(0.5)
            plain = cin.eval('global.__vt.panels()')
            keys = ('thickness', 'content', 'style', 'classes', 'children', 'x', 'y', 'width', 'height')
            changed = [{k: (b[k], r[k]) for k in keys if b[k] != r[k]} for b, r in zip(before, plain)]
            checks.check('panel-switch-off-leaves-panels-alone', not any(changed), json.dumps(changed))
            write_settings(cin, home, {'panel-enabled': True})
            cin.wait('global.__vt.mod().config.panelEnabled === true && global.__vt.mod().panels.size > 0', 10)
            time.sleep(0.5)
            styled = cin.eval('global.__vt.panels()')
            checks.check('panel-switch-on-styles-again', all('vitrin' in p['classes'].split() for p in styled),
                         json.dumps([p['classes'] for p in styled]))

        if sc.get('lifecycle'):
            radius = settings_value('highlight-radius', {}) * scale
            hot = cin.eval('global.__vt.hotplug()')
            time.sleep(1)
            checks.check('monitor-hotplug', hot['recreated'] and hot['attached'] and hot['effects'] == 3 and hot['oldBgDestroyed']
                         and hot['tracked'] == 1 and not hot['staleTracked'], json.dumps(hot))
            p = cin.eval('global.__vt.panels()')[0]
            applet = p['applets'][-1]
            center = (applet['x'] + applet['width'] // 2, applet['y'] + applet['height'] // 2)
            cin.eval('global.__vt.purge()')
            time.sleep(0.5)
            cin.eval('global.__vt.move(%d, %d)' % center)
            time.sleep(0.5)
            style = cin.eval('global.__vt.hoverStyle(%d, %d)' % center)
            sheets = cin.eval('global.__vt.runtimeSheets()')
            checks.check('styles-survive-video-memory-purge', style and style['radius'] == radius and len(sheets) == 1,
                         f'{json.dumps(style)}, runtime stylesheets {sheets}')
            cin.eval('global.__vt.move(%d, %d)' % (w // 2, h // 2))

        if sc.get('lifecycle'):
            cin.eval('global.__vt.wrapOpen()')
            cin.eval('global.__vt.wrapPanel()')
        gset('org.cinnamon', 'enabled-extensions', '[]')
        cin.wait('global.__vt.mod() === null || global.__vt.mod().panels.size === 0', 10)
        time.sleep(1)
        if sc.get('lifecycle'):
            wrapped = cin.eval('global.__vt.wrappedOpenAfterDisable()')
            checks.check('disable-keeps-later-menu-patch', wrapped['kept'] and wrapped['calls'] == 1 and wrapped['open']
                         and 'vitrin' not in wrapped['classes'], json.dumps(wrapped))
            wrapped = cin.eval('global.__vt.wrappedPanelAfterDisable()')
            checks.check('disable-keeps-later-panel-override', wrapped['kept'] and wrapped['calls'] == 1 and not wrapped['error'],
                         json.dumps(wrapped))
            checks.check('disable-twice-is-harmless', not wrapped['again'], f'a second disable() threw: {wrapped["again"]}')
        restored = cin.eval('global.__vt.panels()')
        menu_after = cin.eval('global.__vt.menuSnapshot()')
        checks.check('menu-disable-restores', menu_after == menu_before and cin.eval('global.__vt.protoRestored()'),
                     f'{menu_before} -> {menu_after}')
        if sc.get('popups'):
            left = {n: cin.eval(f'global.__vt.popupState({json.dumps(n)})') for n in POPUPS}
            dirty = {n: st for n, st in left.items() if st and (st['own'] or 'vitrin' in st['classes'] or any(t['round'] is not None for t in st['thumbs'])
                                                                or any(i['glyph'] or i['pinned'] != -1 for i in st['icons']))}
            checks.check('popups-disable-restores', not dirty, json.dumps(dirty)[:600])
        for b, r in zip(before, restored):
            same = {k: (b[k], r[k]) for k in ('thickness', 'content', 'style', 'classes', 'children', 'x', 'y', 'width', 'height') if b[k] != r[k]}
            checks.check(f'panel{r["id"]}-disable-restores', not same, json.dumps(same))
        checks.check('no-errors-at-end', not cin.eval('global.__vt.errors()'), str(cin.eval('global.__vt.errors()')))

        if sc.get('lifecycle') or sc.get('titlebars'):
            gset('org.cinnamon', 'enabled-extensions', strv([UUID, ROUNDED_CORNERS] if sc.get('titlebars') else [UUID]))
            cin.wait('global.__vt.mod() !== null && global.__vt.mod().panels.size > 0', 10)
            time.sleep(1)
            cinnamon = next(proc for proc in procs if proc.args == ['cinnamon'])
            cin.eval('global.__vtBeforeRestart = true')
            cin.restart()
            end = time.time() + 30
            while time.time() < end and cinnamon.poll() is None:
                try:
                    if cin.eval('global.__vtBeforeRestart === undefined && imports.ui.main.runState === imports.ui.main.RunState.RUNNING'):
                        break
                except Exception:
                    pass
                time.sleep(0.2)
            loaded = False
            if cinnamon.poll() is None:
                cin.eval(JS_HELPERS)
                ready = 'global.__vt.mod() !== null && global.__vt.mod().panels.size > 0'
                if sc.get('titlebars'):
                    ready += ' && global.__vt.mod().titlebars.size === 2'
                loaded = bool(cin.try_wait(ready, 15))
            checks.check('survives-cinnamon-restart', cinnamon.poll() is None and loaded,
                         f'cinnamon exit code {cinnamon.returncode}, Vitrin loaded again: {loaded}')
    except Exception as e:
        where = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__][-1]
        checks.check('harness', False, f'{type(e).__name__}: {e} (run.py line {where.lineno}: {where.line})')
    finally:
        for proc in reversed(procs):
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
    log_path = tmp / 'cinnamon.log'
    if log_path.exists():
        lines = log_path.read_text(errors='replace').splitlines()
        ours = [line.strip() for line in lines if f'extensions/{UUID}/' in line]
        checks.check('no-js-errors-in-log', not ours, ' | '.join(ours[:6]))
        from_extension = re.compile(rf'extensions/{UUID}/|fileUtils\.js line \d+ > Function')
        disposed = [' | '.join(lines[i:i + 3]) for i, line in enumerate(lines)
                    if 'already disposed' in line and any(from_extension.search(next_line) for next_line in lines[i + 1:i + 4])]
        checks.check('no-disposed-object-access', not disposed, ' || '.join(disposed[:3])[:600])
    return checks.results


def inner(name, tmp):
    results = run_scenario(name, Path(tmp))
    (Path(tmp) / 'result.json').write_text(json.dumps(results))


def session(tmp, argv):
    """Run a Python script in a throwaway home directory and D-Bus session."""
    (tmp / 'home').mkdir()
    (tmp / 'run').mkdir(mode=0o700)
    env = {
        'PATH': os.environ['PATH'],
        'LANG': os.environ.get('LANG', 'C.UTF-8'),
        'HOME': str(tmp / 'home'),
        'XDG_CONFIG_HOME': str(tmp / 'home' / '.config'),
        'XDG_DATA_HOME': str(tmp / 'home' / '.local' / 'share'),
        'XDG_CACHE_HOME': str(tmp / 'home' / '.cache'),
        'XDG_RUNTIME_DIR': str(tmp / 'run'),
        'XDG_SESSION_TYPE': 'x11',
        'CINNAMON_2D': '1',
        'VITRIN_OUT': str(OUT),
        'VITRIN_SRC': str(FILES),
        'VITRIN_SYSTEM': os.environ.get('VITRIN_SYSTEM', ''),
    }
    subprocess.run(['dbus-run-session', '--', sys.executable, *argv], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def outer(names, keep):
    failed = 0
    for name in names:
        tmp = Path(tempfile.mkdtemp(prefix=f'vitrin-{name}-'))
        start = time.time()
        session(tmp, [__file__, '--inner', name, str(tmp)])
        result_file = tmp / 'result.json'
        results = json.loads(result_file.read_text()) if result_file.exists() else [
            {'check': 'harness', 'ok': False, 'detail': 'scenario crashed'}]
        bad = [r for r in results if not r['ok']]
        failed += bool(bad)
        print(f'{"FAIL" if bad else "PASS"}  {name}  ({len(results) - len(bad)}/{len(results)} checks, {time.time() - start:.0f}s)')
        for r in bad:
            print(f'      {r["check"]}: {r["detail"]}')
        if bad and (tmp / 'cinnamon.log').exists():
            OUT.mkdir(exist_ok=True)
            shutil.copy(tmp / 'cinnamon.log', OUT / f'{name}.log')
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(names) - failed}/{len(names)} scenarios passed. Screenshots in {OUT}')
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('names', nargs='*', help='scenarios to run (default: all)')
    parser.add_argument('--list', action='store_true', help='list scenarios')
    parser.add_argument('--keep', action='store_true', help='keep temporary session directories')
    parser.add_argument('--inner', nargs=2, metavar=('NAME', 'DIR'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.list:
        print('\n'.join(SCENARIOS))
        return 0
    if args.inner:
        inner(*args.inner)
        return 0
    unknown = [n for n in args.names if n not in SCENARIOS]
    if unknown:
        parser.error(f'unknown scenarios: {", ".join(unknown)}')
    return outer(args.names or list(SCENARIOS), args.keep)


if __name__ == '__main__':
    sys.exit(main())
