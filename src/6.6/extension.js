const { Cinnamon, Clutter, Gio, GLib, GObject, Meta, St } = imports.gi;
const Main = imports.ui.main;
const Settings = imports.ui.settings;
const PanelModule = imports.ui.panel;
const PopupMenu = imports.ui.popupMenu;
const AppletManager = imports.ui.appletManager;
const MessageTray = imports.ui.messageTray;
const OsdWindow = imports.ui.osdWindow;
const Gettext = imports.gettext;
const Me = imports.ui.extension.getCurrentExtension?.();
const load = name => Me ? Me.imports[name] : require(`./${name}.js`);
const Lib = load('lib');
const Shaders = load('shaders');
const _ = text => Gettext.dgettext('vitrin', text);

const FORWARDED = [Clutter.EventType.BUTTON_PRESS, Clutter.EventType.SCROLL];
const EDGE_PREVIEW = new Clutter.Color({ red: 255, green: 0, blue: 0, alpha: 255 });
const EDGE_CLEAR = new Clutter.Color({ red: 0, green: 0, blue: 0, alpha: 0 });
const EDGE_PREVIEW_TIME = 2000;
const MARGIN_EVENTS = [...FORWARDED, Clutter.EventType.BUTTON_RELEASE];
const POSITION_CLASS = ['panel-top', 'panel-bottom', 'panel-left', 'panel-right'];
const MENU_APPLET = 'menu@cinnamon.org';
const MENU_KEYS = Lib.MENU_STYLE_KEYS.map(key => `menu-${key}`);
const TITLEBAR_KEYS = Lib.TITLEBAR_STYLE_KEYS.map(key => `titlebar-${key}`);
const TOOLTIP_KEYS = Lib.TOOLTIP_STYLE_KEYS.map(key => `tooltip-${key}`);
const NOTIFICATION_KEYS = Lib.NOTIFICATION_STYLE_KEYS.map(key => `notification-${key}`);
const OSD_KEYS = Lib.OSD_STYLE_KEYS.map(key => `osd-${key}`);
const ALTTAB_KEYS = Lib.ALTTAB_STYLE_KEYS.map(key => `alttab-${key}`);
const REBUILD_KEYS = ['background', 'menu-background', 'edge-buttons', 'instant-hide'];
const LIVE_KEYS = ['gap', 'side-margin', 'inner-padding', 'round-menu', ...Lib.STYLE_KEYS, ...MENU_KEYS, ...TITLEBAR_KEYS, ...TOOLTIP_KEYS,
                   ...NOTIFICATION_KEYS, ...OSD_KEYS, ...ALTTAB_KEYS]
    .filter(key => !REBUILD_KEYS.includes(key));
const TITLEBAR_TYPES = [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG, Meta.WindowType.UTILITY];
const ANIMATED = ['x', 'y', 'opacity', 'scale-x', 'scale-y', 'translation-x', 'translation-y'];
const MENU_CLASSES = ['vitrin-menu', 'vitrin-menu-glass', 'vitrin-light'];
const ALLOCATE_FLAGS = Clutter.AllocationFlags?.ALLOCATION_NONE;
const ATTENTION_ALPHA = 0.75;
const SAMPLES_PER_REGION = 6;
const MENU_SAMPLES = 4;
const IDLE_INTERVAL = 1000;
const DRAG_INTERVAL = 150;
const FADE = 70;
const FADE_FROM = 150;
const SLIDE_TIME = 200;
const MEASURE_TIMEOUT = 500000;

let meta, settings, signals, pending, highlights, menuPatch, BlurEffect, GlassEffect, RoundEffect, TitlebarEffect, TitlebarLayer;
let tickTimer = 0, soonTimer = 0, titlebarTimer = 0, flashTimer = 0, releaseId = 0, epoch = 0, writing = false, rewrite = false, dragging = false;
let titlebarSignals = [], titlebarHeight = 0, closed = false, tooltipAdded = 0;
let bannerIds = [], banner = null, preview = null, osdAdded = 0, popupAdded = 0, styles = {}, attention = null;
const config = {};
const panels = new Map();
const menus = new Map();
const titlebars = new Map();
const tooltips = new Map();
const osds = new Map();
const switchers = new Map();
const watched = new Map();

function init(metadata) {
    meta = metadata;
    if (!meta.path.startsWith('/usr/'))
        Gettext.bindtextdomain(meta.uuid, `${GLib.get_home_dir()}/.local/share/locale`);
    BlurEffect = shaderEffect('blur');
    GlassEffect = shaderEffect('glass');
    RoundEffect = shaderEffect('round');
    TitlebarEffect = shaderEffect('titlebar');
    TitlebarLayer = GObject.registerClass({
        GTypeName: `Vitrin_layer_${GLib.uuid_string_random().replace(/-/g, '')}`,
    }, class extends Clutter.Actor {
        vfunc_paint(context) {
            if (!this.is_in_clone_paint())
                super.vfunc_paint(context);
        }
    });
}

function shaderEffect(name) {
    const source = Shaders[name];
    const locations = {};
    return GObject.registerClass({
        GTypeName: `Vitrin_${name}_${GLib.uuid_string_random().replace(/-/g, '')}`,
    }, class extends Cinnamon.GLSLEffect {
        vfunc_build_pipeline() {
            this.add_glsl_snippet(Cinnamon.SnippetHook.FRAGMENT, source, 'effect_main();', true);
        }

        vfunc_paint_target(...args) {
            const [, texWidth, texHeight] = this.get_target_size();
            const uniforms = this.uniforms ??= {};
            const sent = this.sent ??= {};
            uniforms.tex_width = texWidth;
            uniforms.tex_height = texHeight;
            for (const key in uniforms) {
                if (sent[key] === uniforms[key])
                    continue;
                sent[key] = uniforms[key];
                this.set_uniform_float(locations[key] ??= this.get_uniform_location(key), 1, [uniforms[key]]);
            }
            super.vfunc_paint_target(...args);
        }
    });
}

function enable() {
    settings = new Settings.ExtensionSettings(config, meta.uuid);
    styles = {};
    const bind = (key, changed) => settings.bind(key, Lib.camel(key), () => {
        styles = {};
        changed();
    });
    LIVE_KEYS.forEach(key => bind(key, refresh));
    REBUILD_KEYS.forEach(key => bind(key, rebuild));
    bind('menu-enabled', syncMenus);
    bind('menu-follow', rebuild);
    bind('titlebar-enabled', syncTitlebars);
    bind('titlebar-follow', refresh);
    bind('panel-enabled', rebuild);
    bind('titlebar-skip-maximized', queueTitlebars);
    bind('tooltip-enabled', syncTooltips);
    bind('tooltip-follow', refresh);
    bind('notification-enabled', syncNotifications);
    bind('notification-follow', refresh);
    bind('notification-preview', syncPreview);
    bind('osd-enabled', syncOsds);
    bind('osd-follow', refresh);
    bind('alttab-enabled', syncSwitchers);
    bind('alttab-follow', refresh);
    bind('edge-size', () => {
        refresh();
        flashEdges();
    });
    signals = [];
    closed = false;
    const on = (obj, name, fn) => signals.push([obj, obj.connect(name, fn)]);
    const repopulate = (group, actor) => {
        const actors = backdropActors();
        surfaces().forEach(s => populate(s.scene, actors));
        soon();
        queueTitlebars();
        if (actor instanceof Meta.WindowActor) {
            const id = actor.connect('first-frame', () => {
                actor.disconnect(id);
                if (settings)
                    soon();
            });
        }
    };
    const drag = active => {
        dragging = active;
        restartTicks();
        soon();
    };
    on(global.display, 'closing', () => {
        closed = true;
        signals.forEach(([obj, id]) => obj.disconnect(id));
        signals = [];
        stopTicks();
        stopTitlebars();
    });
    on(global.display, 'grab-op-begin', () => drag(true));
    on(global.display, 'grab-op-end', () => drag(false));
    on(global.display, 'restacked', () => repopulate());
    on(global.display, 'notify::focus-window', syncPreview);
    on(global.display, 'in-fullscreen-changed', repaint);
    on(Main.overview, 'showing', repaint);
    on(Main.overview, 'hidden', repaint);
    on(global.display, 'gl-video-memory-purged', loadHighlights);
    on(global.workspace_manager, 'active-workspace-changed', soon);
    on(global.settings, 'changed::panels-enabled', refresh);
    on(Main.layoutManager, 'monitors-changed', refresh);
    on(Main.themeManager, 'theme-set', loadHighlights);
    const groups = new Set([global.window_group, global.bottom_window_group, ...backgroundActors().map(actor => actor?.get_parent())]);
    for (const group of [...groups].filter(Boolean)) {
        on(group, 'actor-added', repopulate);
        on(group, 'actor-removed', () => repopulate());
    }
    on(settings, 'settings-changed', mirrorStyles);
    try {
        syncAll();
        refresh();
        mirrorStyles();
        if (config.notificationPreview && !previewWindow())
            settings.setValue('notification-preview', 0);
        syncPreview();
    } catch (e) {
        disable();
        throw e;
    }
    return { _uuid: meta.uuid, restoreDefaults };
}

function restoreDefaults() {
    for (const data of Object.values(settings.settingsData))
        if (data?.default !== undefined)
            data.value = data.default;
    styles = {};
    settings._saveToFile();
    rebuild();
    mirrorStyles();
}

function syncAll() {
    syncMenus();
    syncTitlebars();
    syncTooltips();
    syncNotifications();
    syncOsds();
    syncSwitchers();
}

function repaint() {
    panels.forEach((s, panel) => claimInput(panel, s));
    floats().forEach(styleFloat);
    soon();
}

function mirrorStyles() {
    const limit = titlebarHeight ? Lib.lensLimit(titlebarHeight, global.ui_scale) : Infinity;
    let changed = false;
    for (const [prefix, follow, keys] of [['menu', config.menuFollow, Lib.MENU_STYLE_KEYS], ['titlebar', config.titlebarFollow, Lib.TITLEBAR_STYLE_KEYS],
                                          ['tooltip', config.tooltipFollow, Lib.TOOLTIP_STYLE_KEYS],
                                          ['notification', config.notificationFollow, Lib.NOTIFICATION_STYLE_KEYS],
                                          ['osd', config.osdFollow, Lib.OSD_STYLE_KEYS],
                                          ['alttab', config.alttabFollow, Lib.ALTTAB_STYLE_KEYS]]) {
        if (!follow)
            continue;
        for (const key of keys) {
            const value = prefix === 'titlebar' && key === 'lens-width' ? Math.min(settings.getValue(key), limit) : settings.getValue(key);
            const data = settings.settingsData[`${prefix}-${key}`];
            if (data.value === value)
                continue;
            data.value = value;
            changed = true;
        }
    }
    if (changed)
        settings._saveToFile();
}

function disable() {
    if (!settings)
        return;
    epoch++;
    rewrite = false;
    signals.forEach(([obj, id]) => obj.disconnect(id));
    signals = [];
    stopTicks();
    unpatchMenus();
    menus.forEach(detachMenu);
    menus.clear();
    stopTitlebars();
    stopTooltips();
    dropPreview();
    stopNotifications();
    stopOsds();
    stopSwitchers();
    if (flashTimer)
        GLib.source_remove(flashTimer);
    flashTimer = 0;
    unloadHighlights();
    deleteStylesheet();
    endRelease();
    panels.forEach(detach);
    panels.clear();
    settings.finalize();
    settings = attention = null;
}

function rebuild() {
    const open = [...menus.keys()].filter(menu => menu.isOpen);
    menus.forEach(detachMenu);
    menus.clear();
    panels.forEach(detach);
    panels.clear();
    syncAll();
    refresh();
    if (menuPatch)
        open.forEach(menu => buildMenuGlass(attachMenu(menu)));
}

function styleOf(kind) {
    return styles[kind] ??= Lib.styleFor(config, kind);
}

function surfaces() {
    return [...panels.values(), ...[...menus.values()].filter(ms => ms.menu.actor.visible), ...floats()]
        .filter(s => s.scene && !s.detached);
}

function attentionColor() {
    const theme = St.ThemeContext.get_for_stage(global.stage).get_theme();
    if (attention?.theme === theme)
        return attention.color;
    const probe = new St.Widget({ style_class: 'grouped-window-list-item-demands-attention', visible: false });
    Main.uiGroup.add_child(probe);
    const node = probe.get_theme_node();
    const [type, start] = node.get_background_gradient();
    const color = type === St.GradientType.NONE ? node.get_background_color() : start;
    probe.destroy();
    attention = { theme, color: color.alpha ? `rgba(${color.red}, ${color.green}, ${color.blue}, ${ATTENTION_ALPHA})` : null };
    return attention.color;
}

function loadHighlights() {
    const theme = St.ThemeContext.get_for_stage(global.stage).get_theme();
    const panelLook = styleOf('panel'), menuLook = styleOf('menu');
    const panelOptions = {
        radius: panelLook.highlightRadius,
        color: panelLook.highlightColor,
        roundMenu: config.roundMenu,
        attention: attentionColor(),
        shadow: panelLook.glyphShadow,
    };
    const menuOptions = {
        glass: menuLook.background === 'glass',
        radius: menuLook.radius,
        shadow: menuLook.shadow,
        highlightColor: menuLook.highlightColor,
        glyphShadow: menuLook.glyphShadow,
        assets: meta.path,
    };
    const floatOptions = kind => {
        const look = styleOf(kind);
        return { glass: look.background === 'glass', radius: look.radius, shadow: look.shadow, glyphShadow: look.glyphShadow };
    };
    const tooltipOptions = floatOptions('tooltip'), notificationOptions = floatOptions('notification'), osdOptions = floatOptions('osd');
    const alttabLook = styleOf('alttab');
    const alttabOptions = { ...floatOptions('alttab'), highlightColor: alttabLook.highlightColor };
    const key = JSON.stringify([panelOptions, menuOptions, tooltipOptions, notificationOptions, osdOptions, alttabOptions]);
    if (highlights && highlights.theme === theme && highlights.key === key)
        return;
    if (writing) {
        rewrite = true;
        return;
    }
    const scope = `vitrin-${GLib.uuid_string_random().slice(0, 8)}`;
    const path = stylesheetPath();
    const css = Lib.highlightCss(scope, panelOptions) + Lib.menuCss(scope, menuOptions) + Lib.tooltipCss(scope, tooltipOptions)
        + Lib.notificationCss(scope, notificationOptions) + Lib.osdCss(scope, osdOptions)
        + Lib.alttabCss(scope, alttabOptions);
    const started = epoch;
    writing = true;
    Gio.File.new_for_path(path).replace_contents_bytes_async(new GLib.Bytes(new TextEncoder().encode(css)), null, false,
        Gio.FileCreateFlags.NONE, null, (file, result) => {
            writing = false;
            let written = true;
            try {
                file.replace_contents_finish(result);
            } catch (e) {
                written = false;
                global.logError(`${meta.uuid}: could not write ${path}: ${e.message}`);
            }
            if (started !== epoch) {
                if (!rewrite)
                    return deleteStylesheet();
                rewrite = false;
                return loadHighlights();
            }
            if (written) {
                unloadHighlights();
                if (theme.load_stylesheet(path) === false) {
                    global.logError(`${meta.uuid}: could not load ${path}`);
                } else {
                    highlights = { theme, path, key, scope };
                    panels.forEach((s, panel) => panel._destroyed || panel.actor.add_style_class_name(scope));
                    menus.forEach(ms => ms.dead || ms.menu.actor.add_style_class_name(scope));
                    floats().forEach(f => f.actor.add_style_class_name(scope));
                }
            }
            if (rewrite) {
                rewrite = false;
                loadHighlights();
            }
        });
}

function stylesheetPath() {
    return `${GLib.get_user_runtime_dir()}/${meta.uuid}.css`;
}

function unloadHighlights() {
    if (!highlights)
        return;
    panels.forEach((s, panel) => panel._destroyed || panel.actor.remove_style_class_name(highlights.scope));
    menus.forEach(ms => ms.dead || ms.menu.actor.remove_style_class_name(highlights.scope));
    floats().forEach(f => f.actor.remove_style_class_name(highlights.scope));
    highlights.theme.unload_stylesheet(highlights.path);
    highlights = null;
}

function deleteStylesheet() {
    if (writing)
        return;
    Gio.File.new_for_path(stylesheetPath()).delete_async(GLib.PRIORITY_DEFAULT, null, (file, result) => {
        try {
            file.delete_finish(result);
        } catch (e) {}
    });
}

function refresh() {
    loadHighlights();
    const style = styleOf('panel');
    for (const [panel, s] of panels) {
        if (panel._destroyed || !config.panelEnabled) {
            detach(s, panel);
            panels.delete(panel);
        }
    }
    for (const panel of Main.panelManager.panels) {
        if (!panel || panel._destroyed || !config.panelEnabled)
            continue;
        const s = panels.get(panel) || attach(panel);
        claimInput(panel, s);
        const p = Lib.barPadding(panel.is_vertical, config.gap, config.sideMargin, config.innerPadding);
        if (!s.effects) {
            s.bg.style_class = POSITION_CLASS[panel.panelPosition];
            s.bg.style = `border-radius: ${style.radius}px; box-shadow: 0 1px 6px rgba(0,0,0,${style.shadow});`;
        }
        const padding = modern(panel) ? '' : `padding: ${p.top}px ${p.right}px ${p.bottom}px ${p.left}px; `;
        panel.actor.set_style(`${padding}background-color: transparent; background-image: none; ` +
                              'background-gradient-direction: none; border-image: none; box-shadow: none; border: none;');
        if (modern(panel))
            insetBoxes(panel);
        panel._moveResizePanel();
        if (s.scene && !panel.actor.get_transition('x') && !panel.actor.get_transition('y'))
            syncScene(panel, s);
        s.bg.queue_relayout();
        if (modern(panel))
            allocate(panel, s);
        if (!adapting(s))
            regions(panel).forEach(box => setLight(panel, box, false, false));
    }
    menus.forEach(ms => {
        styleMenu(ms);
        ms.menu._boxWrapper.queue_relayout();
    });
    floats().forEach(styleFloat);
    restartTicks();
    soon();
    queueTitlebars();
}

function modern(panel) {
    return panel instanceof St.Widget;
}

function insets(panel) {
    const p = Lib.barPadding(panel.is_vertical, config.gap, config.sideMargin, config.innerPadding);
    return Object.fromEntries(Object.entries(p).map(([side, value]) => [side, value * global.ui_scale]));
}

function insetBoxes(panel) {
    const p = Lib.barPadding(panel.is_vertical, config.gap, config.sideMargin, config.innerPadding);
    const rtl = !panel.is_vertical && panel.get_direction() === St.TextDirection.RTL;
    const [first, , last] = rtl ? [...regions(panel)].reverse() : regions(panel);
    const along = panel.is_vertical ? ['top', 'bottom'] : ['left', 'right'];
    for (const box of regions(panel)) {
        const m = { ...p, [along[0]]: box === first ? p[along[0]] : 0, [along[1]]: box === last ? p[along[1]] : 0 };
        box.set_style(`margin: ${m.top}px ${m.right}px ${m.bottom}px ${m.left}px;`);
    }
}

function placeChild(actor, box, flags) {
    if (flags === undefined)
        actor.allocate(box);
    else
        actor.allocate(box, flags);
}

function adapting(s) {
    return styleOf('panel').adaptGlyphs && !!s.effects;
}

function regions(panel) {
    return [panel._leftBox, panel._centerBox, panel._rightBox];
}

function restartTicks() {
    stopTicks();
    const glass = [...panels.values()].filter(s => s.effects);
    if (!glass.length)
        return;
    const fast = dragging && glass.some(adapting);
    tickTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, fast ? DRAG_INTERVAL : IDLE_INTERVAL, () => {
        measureAll();
        return GLib.SOURCE_CONTINUE;
    });
}

function stopTicks() {
    for (const id of [tickTimer, soonTimer])
        if (id)
            GLib.source_remove(id);
    tickTimer = soonTimer = 0;
}

function soon() {
    if (soonTimer)
        return;
    soonTimer = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
        soonTimer = 0;
        measureAll();
        return GLib.SOURCE_REMOVE;
    });
}

function iconName(icon) {
    try {
        return icon.icon_name || (icon.gicon ? icon.gicon.to_string() : '');
    } catch (e) {
        return '';
    }
}

function glyphs(actor, out = []) {
    if (actor instanceof St.Label) {
        out.push(actor);
    } else if (actor instanceof St.Icon) {
        const glyph = Lib.isGlyphIcon(actor.get_style_class_name(), iconName(actor));
        if (glyph !== actor.has_style_class_name('vitrin-glyph'))
            glyph ? tagIcon(actor) : untagIcon(actor);
        if (glyph)
            out.push(actor);
    }
    for (const child of actor.get_children())
        glyphs(child, out);
    return out;
}

function iconSize(icon) {
    return icon.get_theme_node().get_length('icon-size');
}

function tagIcon(icon) {
    const size = icon.icon_size < 0 && icon.get_stage() ? iconSize(icon) : 0;
    icon.add_style_class_name('vitrin-glyph');
    if (size && iconSize(icon) !== size) {
        icon.icon_size = Math.round(size / St.ThemeContext.get_for_stage(global.stage).scale_factor);
        icon._vitrinPinned = true;
    }
}

function untagIcon(icon) {
    icon.remove_style_class_name('vitrin-glyph');
    if (icon._vitrinPinned) {
        icon.icon_size = -1;
        delete icon._vitrinPinned;
    }
}

function tagged(actor, out = []) {
    if (actor instanceof St.Label || actor instanceof St.Icon && actor.has_style_class_name('vitrin-glyph'))
        out.push(actor);
    for (const child of actor.get_children())
        tagged(child, out);
    return out;
}

function untag(actor, faded = true) {
    for (const item of tagged(actor)) {
        if (faded) {
            item.remove_transition('opacity');
            item.opacity = 255;
        }
        if (item instanceof St.Icon)
            untagIcon(item);
    }
}

function override(s, target, name, body) {
    const own = Object.prototype.hasOwnProperty.call(target, name), original = target[name];
    const base = (...args) => original.apply(target, args);
    const patched = (...args) => s.detached ? base(...args) : body(base, ...args);
    target[name] = patched;
    (s.undo ??= []).push(() => {
        if (target[name] !== patched)
            return;
        if (own)
            target[name] = original;
        else
            delete target[name];
    });
    return base;
}

function restore(s) {
    s.undo?.forEach(undo => undo());
    s.undo = null;
}

function measureAll() {
    panels.forEach((s, panel) => {
        if (panel._destroyed || !s.effects || Main.uiGroup.get_skip_paint(panel.actor))
            return;
        regions(panel).forEach(box => glyphs(box));
        if (busy(s) || !adapting(s) || panel._hidden || !panel.actor.visible)
            return;
        if (panel.actor.get_transition('x') || panel.actor.get_transition('y'))
            return;
        measure(panel, s);
    });
}

function shownOffset(panel) {
    const m = panel.monitor, a = panel.actor;
    const target = [
        [a.x, m.y],
        [a.x, m.y + m.height - a.get_height()],
        [m.x, a.y],
        [m.x + m.width - a.get_width(), a.y],
    ][panel.panelPosition];
    return [target[0] - a.x, target[1] - a.y];
}

function busy(s) {
    return s.measuring && GLib.get_monotonic_time() - s.measuring < MEASURE_TIMEOUT;
}

function pick(points, done) {
    const lums = new Array(points.length);
    let left = points.length;
    if (!left)
        return;
    const screenshot = new Cinnamon.Screenshot();
    points.forEach(([x, y], i) => screenshot.pick_color(x, y, (shot, ok, color) => {
        lums[i] = Lib.luminance(color);
        if (!--left)
            done(lums);
    }));
}

function average(values) {
    return values.reduce((a, b) => a + b, 0) / values.length;
}

function measure(panel, s, [dx, dy] = [0, 0], fade = true) {
    const [ax, ay] = panel.actor.get_transformed_position();
    const x = ax + dx, y = ay + dy;
    const scale = global.ui_scale;
    const bands = Lib.sampleBands(panel.is_vertical, { x, y, width: panel.actor.get_width(), height: panel.actor.get_height() },
        config.gap, config.innerPadding, scale);
    const here = { x: ax, y: ay, width: panel.actor.get_width(), height: panel.actor.get_height() };
    const jobs = regions(panel).filter(box => box.width > 0 && box.height > 0).map(box => {
        const [bx, by] = box.get_transformed_position();
        const region = { x: bx + dx, y: by + dy, width: box.width, height: box.height };
        const points = Lib.samplePoints(panel.is_vertical, region, bands, SAMPLES_PER_REGION);
        return { box, points: dx || dy ? Lib.outside(points, here) : points };
    }).filter(job => job.points.length);
    if (!jobs.length)
        return;
    s.measuring = GLib.get_monotonic_time();
    const generation = s.generation = (s.generation ?? 0) + 1;
    pick(jobs.flatMap(job => job.points), lums => {
        if (generation !== s.generation)
            return;
        s.measuring = 0;
        if (s.detached || panel._destroyed || !adapting(s))
            return;
        let offset = 0;
        for (const { box, points } of jobs) {
            const lum = average(lums.slice(offset, offset += points.length));
            setLight(panel, box, Lib.isLight(box.has_style_class_name('vitrin-light'), lum), fade);
        }
    });
}

function setLight(panel, box, light, fade) {
    if (box.has_style_class_name('vitrin-light') === light)
        return;
    light ? box.add_style_class_name('vitrin-light') : box.remove_style_class_name('vitrin-light');
    if (!fade || panel._hidden)
        return;
    for (const item of glyphs(box)) {
        item.opacity = FADE_FROM;
        item.ease({ opacity: 255, duration: FADE, mode: Clutter.AnimationMode.EASE_OUT_QUAD });
    }
}

function createGlass(s) {
    s.bg = new St.Widget({ clip_to_allocation: true });
    s.scene = new Clutter.Actor();
    s.scene.set_flags(Clutter.ActorFlags.NO_LAYOUT);
    s.bg.add_child(s.scene);
    populate(s.scene);
    s.effects = [new GlassEffect(), new BlurEffect(), new BlurEffect()];
    s.effects.forEach(effect => s.bg.add_effect(effect));
}

function syncScene(panel, s) {
    s.scene.visible = !(panel._hidden && config.gap > 0);
}

function setGlass(s, width, height, inset, style) {
    const [glass, blurY, blurX] = s.effects;
    const scale = global.ui_scale;
    const step = style.blur * scale / 4;
    blurX.uniforms = { dx: step, dy: 0 };
    blurY.uniforms = { dx: 0, dy: step };
    blurX.enabled = blurY.enabled = step > 0;
    glass.uniforms = Lib.glassUniforms(width, height, inset, style, scale);
}

function attach(panel) {
    const s = { ids: [], orig: panel.actor.get_style(), mouse: false, leftAt: 0 };
    const glass = styleOf('panel').background === 'glass';
    if (glass) {
        createGlass(s);
        const follow = () => {
            s.scene.set_position(-panel.actor.x, -panel.actor.y);
            if (!panel.actor.get_transition('x') && !panel.actor.get_transition('y'))
                syncScene(panel, s);
            if (adapting(s))
                soon();
        };
        s.ids.push(panel.actor.connect('notify::x', follow), panel.actor.connect('notify::y', follow),
                   panel.actor.connect('transitions-completed', () => {
                       syncScene(panel, s);
                       soon();
                   }));
        follow();
    } else {
        s.bg = new St.Widget();
    }
    panel.actor.insert_child_at_index(s.bg, 0);
    s.zones = [new Clutter.Actor(), new Clutter.Actor()];
    s.zones.forEach(zone => panel.actor.add_child(zone));
    panel.actor.add_style_class_name('vitrin');
    if (highlights)
        panel.actor.add_style_class_name(highlights.scope);
    if (glass)
        panel.actor.add_style_class_name('vitrin-glass');
    if (modern(panel)) {
        s.boxStyles = regions(panel).map(box => box.get_style());
        s.ids.push(panel.connect('notify::allocation', () => allocate(panel, s)));
    } else {
        s.ids.push(panel.actor.connect('allocate', (actor, box, flags) => allocate(panel, s, flags)));
    }
    s.ids.push(panel.actor.connect('captured-event', (actor, event) => captured(panel, s, event)),
               panel.actor.connect('transitions-completed', () => claimInput(panel, s)));

    const plain = override(s, panel, '_getScaledPanelHeight',
        base => base() + Lib.extraThickness(config.gap, config.innerPadding, global.ui_scale));
    const size = modern(panel) ? 'heightForZones' : 'height';
    override(s, panel, '_setPanelHeight', () => {
        const height = plain();
        if (height === panel[size])
            return;
        panel[size] = height;
        panel._onPanelZoneSizesChanged();
        panel.emit('size-changed', height);
    });
    if (config.instantHide) {
        override(s, panel, '_queueShowHidePanel', base => {
            const d = Lib.dodge(s, {
                shouldShow: panel._shouldShow,
                mouseEntered: panel._mouseEntered,
                now: Date.now(),
                hideDelay: panel._getProperty('panels-hide-delay', 'i'),
            });
            s.mouse = d.mouse;
            s.leftAt = d.leftAt;
            if (!d.hideNow)
                return base();
            if (panel._showHideTimer) {
                GLib.source_remove(panel._showHideTimer);
                panel._showHideTimer = 0;
            }
            panel._hidePanel();
        });
    }
    override(s, panel, '_showPanel', base => {
        s.scene?.show();
        if (panel._hidden && adapting(s))
            measure(panel, s, shownOffset(panel), false);
        base();
        claimInput(panel, s);
    });
    override(s, panel, '_hidePanel', base => {
        base();
        claimInput(panel, s);
    });
    override(s, panel, '_mouseOnPanel', base => {
        if (!s.narrow)
            return base();
        panel.actor.sync_hover();
        const [x, y] = global.get_pointer();
        return s.zones.some(zone => inside(zone, x, y));
    });

    panels.set(panel, s);
    claimInput(panel, s);
    return s;
}

function flashEdges() {
    if (flashTimer)
        GLib.source_remove(flashTimer);
    panels.forEach((s, panel) => {
        s.zones[1].set_background_color(EDGE_PREVIEW);
        panel.peekPanel();
    });
    flashTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, EDGE_PREVIEW_TIME, () => {
        flashTimer = 0;
        panels.forEach(s => s.zones[1].set_background_color(EDGE_CLEAR));
        return GLib.SOURCE_REMOVE;
    });
}

function claimInput(panel, s) {
    if (panel._destroyed)
        return;
    const moving = panel.actor.get_transition('x') || panel.actor.get_transition('y');
    const narrow = !s.detached && !(panel._hidden && !moving) && !Main.uiGroup.get_skip_paint(panel.actor);
    if (s.narrow === narrow)
        return;
    s.narrow = narrow;
    Main.layoutManager._chrome.modifyActorParams(panel.actor, { affectsInputRegion: !narrow });
    s.zones.forEach(zone => narrow ? Main.layoutManager.trackChrome(zone, { affectsInputRegion: true, affectsStruts: false })
        : Main.layoutManager.untrackChrome(zone));
}

function detach(s, panel) {
    s.detached = true;
    if (!panel.actor.is_finalized())
        s.ids.forEach(id => panel.actor.disconnect(id));
    restore(s);
    if (panel._destroyed) {
        s.bg.destroy();
        s.zones.forEach(zone => zone.destroy());
        return;
    }
    claimInput(panel, s);
    s.zones.forEach(zone => zone.destroy());
    for (const box of regions(panel)) {
        untag(box);
        setLight(panel, box, false, false);
    }
    s.bg.destroy();
    panel.actor.remove_style_class_name('vitrin');
    panel.actor.remove_style_class_name('vitrin-glass');
    if (highlights)
        panel.actor.remove_style_class_name(highlights.scope);
    panel.actor.set_style(s.orig);
    if (s.boxStyles)
        regions(panel).forEach((box, i) => box.set_style(s.boxStyles[i]));
    panel._moveResizePanel();
}

function allocate(panel, s, flags) {
    const b = panel.actor.get_allocation_box();
    const width = b.get_width(), height = b.get_height(), scale = global.ui_scale;
    const box = Lib.barBox(panel.is_vertical, width, height, config.gap, config.sideMargin, scale);
    const edge = config.edgeButtons ? Math.max(1, Math.round(config.edgeSize * scale)) : 0;
    const zones = Lib.inputZones(panel.panelPosition, width, height, box, edge);
    s.zones.forEach((zone, i) => {
        const r = zones[i] ?? { x: 0, y: 0, width: 0, height: 0 };
        placeChild(zone, new Clutter.ActorBox({ x1: r.x, y1: r.y, x2: r.x + r.width, y2: r.y + r.height }), flags);
    });
    if (s.effects) {
        setGlass(s, width, height, { x: box.x1, y: box.y1 }, styleOf('panel'));
        placeChild(s.bg, new Clutter.ActorBox({ x1: 0, y1: 0, x2: width, y2: height }), flags);
    } else {
        placeChild(s.bg, new Clutter.ActorBox(box), flags);
    }
}

function panelOf(menu) {
    const found = menu.getPanel();
    return [...panels.keys()].find(panel => (panel === found || panel.actor === found) && !panel._destroyed && !panels.get(panel).detached);
}

function isHome(menu) {
    return (AppletManager.getRunningInstancesForUuid(MENU_APPLET) ?? []).some(applet => applet.menu === menu);
}

function syncMenus() {
    if (config.menuEnabled === !!menuPatch)
        return;
    if (config.menuEnabled) {
        patchMenus();
        return;
    }
    unpatchMenus();
    menus.forEach(detachMenu);
    menus.clear();
}

function patchMenus() {
    const proto = PopupMenu.PopupMenu.prototype;
    const patch = { live: true, base: proto.open };
    patch.open = function (animate) {
        return patch.live ? openMenu(this, animate, patch.base) : patch.base.call(this, animate);
    };
    proto.open = patch.open;
    menuPatch = patch;
}

function unpatchMenus() {
    if (!menuPatch)
        return;
    menuPatch.live = false;
    const proto = PopupMenu.PopupMenu.prototype;
    if (proto.open === menuPatch.open)
        proto.open = menuPatch.base;
    menuPatch = null;
}

function openMenu(menu, animate, open) {
    if (menu.isOpen || menu.actor.is_finalized())
        return open.call(menu, animate);
    const ms = menus.get(menu) ?? attachMenu(menu);
    buildMenuGlass(ms);
    if (!slideAxis(ms))
        return open.call(menu, animate);
    open.call(menu, false);
    if (menu.isOpen)
        slideIn(ms);
}

function attachMenu(menu) {
    const ms = { menu, ids: [], light: false, home: isHome(menu), glass: styleOf('menu').background === 'glass',
                 previews: menu.customStyleClass === 'grouped-window-list-thumbnail-menu' };
    menus.set(menu, ms);
    const on = (obj, name, fn) => ms.ids.push([obj, obj.connect(name, fn)]);
    on(menu.actor, 'destroy', () => {
        ms.dead = true;
        menus.delete(menu);
    });
    if (ms.glass) {
        ms.follow = () => ms.scene?.set_position(-menu.actor.x - menu.actor.translation_x, -menu.actor.y - menu.actor.translation_y);
        on(menu.actor, 'notify::x', ms.follow);
        on(menu.actor, 'notify::y', ms.follow);
        on(menu.actor, 'hide', () => dropGlass(ms));
    }
    on(menu._boxWrapper, 'allocate', (actor, box, flags) => allocateMenu(ms, box, flags));
    on(menu, 'open-state-changed', (m, open) => open ? openedMenu(ms) : stopSlide(ms));
    for (const axis of ['translation-x', 'translation-y'])
        on(menu.actor, `notify::${axis}`, () => ms.slideUpdate?.());
    override(ms, menu, '_updateStyleClassName', (base, ...args) => {
        base(...args);
        styleMenu(ms);
    });
    override(ms, menu, '_calculatePosition', (base, ...args) => placeMenu(ms, base(...args)));
    styleMenu(ms);
    return ms;
}

function buildMenuGlass(ms) {
    if (!ms.glass || ms.bg)
        return;
    createGlass(ms);
    ms.menu._boxWrapper.insert_child_at_index(ms.bg, 0);
    ms.follow();
}

function dropGlass(ms) {
    ms.bg?.destroy();
    ms.bg = ms.scene = ms.effects = null;
}

function slideAxis(ms) {
    const panel = ms.home && panelOf(ms.menu);
    return panel ? (panel.is_vertical ? 'translation_x' : 'translation_y') : null;
}

function slideIn(ms) {
    const axis = slideAxis(ms);
    const actor = ms.menu.actor;
    const panel = panelOf(ms.menu);
    const monitor = Main.layoutManager.findMonitorForActor(ms.menu.sourceActor);
    const rect = { x: actor.x, y: actor.y, width: actor.width, height: actor.height };
    const edge = Lib.slideEdge(panel.panelPosition, monitor, { width: panel.actor.get_width(), height: panel.actor.get_height() },
        config.gap * global.ui_scale);
    actor.remove_transition(axis.replace('_', '-'));
    ms.slideUpdate = () => {
        actor.set_clip(...Lib.slideClip(panel.panelPosition, rect, edge, actor[axis]));
        ms.follow?.();
    };
    actor[axis] = Lib.slideStart(panel.panelPosition, rect, edge);
    actor.ease({
        [axis]: 0,
        duration: SLIDE_TIME,
        mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        onStopped: finished => finished && stopSlide(ms),
    });
}

function stopSlide(ms) {
    const actor = ms.menu.actor;
    ms.slideUpdate = null;
    for (const axis of ['translation-x', 'translation-y'])
        actor.remove_transition(axis);
    actor.translation_x = actor.translation_y = 0;
    actor.remove_clip();
    ms.follow?.();
}

function detachMenu(ms) {
    ms.detached = true;
    if (ms.dead)
        return;
    const menu = ms.menu;
    ms.ids.forEach(([obj, id]) => obj.disconnect(id));
    dropGlass(ms);
    ms.follow = null;
    stopSlide(ms);
    restore(ms);
    MENU_CLASSES.forEach(name => menu.actor.remove_style_class_name(name));
    if (highlights)
        menu.actor.remove_style_class_name(highlights.scope);
    previews(ms).forEach(bin => {
        bin.remove_effect_by_name('vitrin-round');
        bin.clip_to_allocation = false;
    });
    untag(menu.actor);
}

function styleMenu(ms) {
    if (ms.dead)
        return;
    const actor = ms.menu.actor;
    const glass = ms.glass;
    actor.add_style_class_name('vitrin-menu');
    if (highlights)
        actor.add_style_class_name(highlights.scope);
    glass ? actor.add_style_class_name('vitrin-menu-glass') : actor.remove_style_class_name('vitrin-menu-glass');
    const light = glass && styleOf('menu').adaptGlyphs && ms.light;
    light ? actor.add_style_class_name('vitrin-light') : actor.remove_style_class_name('vitrin-light');
}

function allocateMenu(ms, box, flags) {
    if (ms.effects) {
        const node = ms.menu.actor.get_theme_node();
        const inset = side => node.get_padding(side) + node.get_border_width(side);
        const [left, top, right, bottom] = [St.Side.LEFT, St.Side.TOP, St.Side.RIGHT, St.Side.BOTTOM].map(inset);
        const width = box.get_width() + left + right, height = box.get_height() + top + bottom;
        setGlass(ms, width, height, { x: 0, y: 0 }, { ...styleOf('menu'), shadow: 0 });
        placeChild(ms.bg, new Clutter.ActorBox({ x1: -left, y1: -top, x2: box.get_width() + right, y2: box.get_height() + bottom }), flags);
    }
    if (ms.previews)
        roundPreviews(ms);
}

function previews(ms) {
    const found = [];
    const walk = actor => actor.has_style_class_name?.('thumbnail') ? found.push(actor) : actor.get_children().forEach(walk);
    if (ms.previews)
        walk(ms.menu.box);
    return found;
}

function roundPreviews(ms) {
    const [mx, my] = ms.menu.actor.get_transformed_position();
    const outer = styleOf('menu').radius * global.ui_scale;
    for (const bin of previews(ms)) {
        const clone = bin.get_child();
        if (!clone)
            continue;
        let effect = bin.get_effect('vitrin-round');
        if (!effect) {
            effect = new RoundEffect({ name: 'vitrin-round' });
            bin.clip_to_allocation = true;
            bin.add_effect(effect);
        }
        const [cx, cy] = clone.get_transformed_position();
        const box = clone.get_allocation_box();
        effect.uniforms = {
            width: bin.width, height: bin.height, x: box.x1, y: box.y1, w: box.get_width(), h: box.get_height(),
            radius: Math.max(outer - Math.min(cx - mx, cy - my), outer / 4),
        };
    }
}

function placeMenu(ms, [x, y]) {
    const panel = panelOf(ms.menu);
    if (!panel)
        return [x, y];
    const monitor = Main.layoutManager.findMonitorForActor(ms.menu.sourceActor);
    const [, , width, height] = ms.menu.actor.get_preferred_size();
    const scale = global.ui_scale;
    const gap = config.gap * scale, side = config.sideMargin * scale;
    const inset = panel.is_vertical ? { x: gap, y: side } : { x: side, y: gap };
    return Lib.clampRect(x, y, width, height, monitor, inset);
}

function openedMenu(ms) {
    if (!ms.glass)
        return styleMenu(ms);
    glyphs(ms.menu.actor);
    if (!styleOf('menu').adaptGlyphs)
        return styleMenu(ms);
    const actor = ms.menu.actor;
    const [, , width, height] = actor.get_preferred_size();
    const points = [];
    for (let i = 0; i < MENU_SAMPLES; i++)
        for (let j = 0; j < MENU_SAMPLES; j++)
            points.push([Math.floor(actor.x + (i + 0.5) * width / MENU_SAMPLES), Math.floor(actor.y + (j + 0.5) * height / MENU_SAMPLES)]);
    pick(points, lums => {
        if (ms.detached || ms.dead)
            return;
        ms.light = Lib.isLight(ms.light, average(lums));
        styleMenu(ms);
    });
}

function syncTooltips() {
    if (!config.tooltipEnabled)
        return stopTooltips();
    if (tooltipAdded)
        return;
    tooltipAdded = Main.uiGroup.connect('actor-added', (group, actor) => attachTooltip(actor));
    Main.uiGroup.get_children().forEach(attachTooltip);
}

function stopTooltips() {
    if (tooltipAdded)
        Main.uiGroup.disconnect(tooltipAdded);
    tooltipAdded = 0;
    tooltips.forEach(detachFloat);
    tooltips.clear();
}

function attachTooltip(label) {
    if (!(label instanceof St.Label) || label.get_name() !== 'Tooltip' || tooltips.has(label))
        return;
    const f = { kind: 'tooltip', actor: label, holder: label, light: false, later: 0 };
    f.ids = [
        [label, label.connect('show', () => shownFloat(f))],
        [label, label.connect('hide', () => dropFloatGlass(f))],
        [label, label.connect('notify::allocation', () => layoutFloat(f))],
        [label, label.connect('destroy', () => {
            f.dead = true;
            dropFloatGlass(f);
            tooltips.delete(label);
        })],
    ];
    tooltips.set(label, f);
    label.visible ? shownFloat(f) : styleFloat(f);
}

function syncNotifications() {
    if (!config.notificationEnabled)
        return stopNotifications();
    if (bannerIds.length)
        return;
    const bin = Main.messageTray._notificationBin;
    bannerIds = [
        [bin, bin.connect('notify::child', () => holdBanner(bin))],
        [bin, bin.connect('show', () => banner && shownFloat(banner))],
        [bin, bin.connect('hide', () => banner && dropFloatGlass(banner))],
        [bin, bin.connect('notify::allocation', () => banner && layoutFloat(banner))],
    ];
    holdBanner(bin);
}

function stopNotifications() {
    bannerIds.forEach(([obj, id]) => obj.disconnect(id));
    bannerIds = [];
    if (banner)
        detachFloat(banner);
    banner = null;
}

function holdBanner(bin) {
    const table = bin.child?.get_child?.() ?? null;
    if (banner && banner.actor === table)
        return;
    if (banner)
        detachFloat(banner);
    banner = null;
    if (!table || table.get_name() !== 'notification')
        return;
    const f = banner = { kind: 'notification', actor: table, holder: bin, light: false, later: 0 };
    f.ids = [
        [table, table.connect('notify::allocation', () => layoutFloat(f))],
        [table, table.connect('destroy', () => {
            f.dead = true;
            dropFloatGlass(f);
            if (banner === f)
                banner = null;
        })],
    ];
    bin.visible ? shownFloat(f) : styleFloat(f);
}

function floats() {
    return [...tooltips.values(), ...osds.values(), ...[...switchers.values()].flatMap(s => [...s.lists.values()]), ...banner ? [banner] : []];
}

function syncSwitchers() {
    if (!config.alttabEnabled)
        return stopSwitchers();
    if (popupAdded)
        return;
    popupAdded = Main.uiGroup.connect('actor-added', (group, actor) => attachSwitcher(actor));
    Main.uiGroup.get_children().forEach(attachSwitcher);
}

function stopSwitchers() {
    if (popupAdded)
        Main.uiGroup.disconnect(popupAdded);
    popupAdded = 0;
    switchers.forEach(detachSwitcher);
    switchers.clear();
}

function attachSwitcher(popup) {
    if (popup.get_name() !== 'altTabPopup' || switchers.has(popup))
        return;
    const s = { lists: new Map() };
    s.ids = [
        popup.connect('actor-added', (container, actor) => {
            attachList(s, actor);
            s.lists.forEach(restackFloat);
        }),
        popup.connect('destroy', () => {
            s.dead = true;
            s.lists.forEach(f => f.dead = true);
            switchers.delete(popup);
        }),
    ];
    s.popup = popup;
    switchers.set(popup, s);
    popup.get_children().forEach(actor => attachList(s, actor));
}

function detachSwitcher(s) {
    if (!s.dead)
        s.ids.forEach(id => s.popup.disconnect(id));
    s.lists.forEach(detachFloat);
}

function attachList(s, list) {
    if (!list.has_style_class_name?.('switcher-list') || s.lists.has(list))
        return;
    const f = { kind: 'alttab', actor: list, holder: list, light: false, later: 0 };
    f.ids = [
        [list, list.connect('show', () => shownFloat(f))],
        [list, list.connect('hide', () => dropFloatGlass(f))],
        [list, list.connect('notify::allocation', () => layoutFloat(f))],
        [list, list.connect('destroy', () => {
            f.dead = true;
            dropFloatGlass(f);
            s.lists.delete(list);
        })],
    ];
    s.lists.set(list, f);
    list.visible ? shownFloat(f) : styleFloat(f);
}

function restackFloat(f) {
    if (f.restack || !f.bg)
        return;
    f.restack = Meta.later_add(Meta.LaterType.BEFORE_REDRAW, () => {
        f.restack = 0;
        if (f.bg && !f.dead)
            f.holder.get_parent().set_child_below_sibling(f.bg, f.holder);
        return GLib.SOURCE_REMOVE;
    });
}

function syncOsds() {
    if (!config.osdEnabled)
        return stopOsds();
    if (osdAdded)
        return;
    osdAdded = Main.uiGroup.connect('actor-added', (group, actor) => attachOsd(actor));
    Main.uiGroup.get_children().forEach(attachOsd);
}

function stopOsds() {
    if (osdAdded)
        Main.uiGroup.disconnect(osdAdded);
    osdAdded = 0;
    osds.forEach(detachFloat);
    osds.clear();
}

function attachOsd(win) {
    if (!(win instanceof OsdWindow.OsdWindow) || osds.has(win))
        return;
    const box = win._hbox;
    const f = { kind: 'osd', actor: box, holder: win, light: false, later: 0 };
    f.ids = [
        [win, win.connect('show', () => shownFloat(f))],
        [win, win.connect('hide', () => dropFloatGlass(f))],
        [win, win.connect('notify::allocation', () => layoutFloat(f))],
        [box, box.connect('notify::allocation', () => layoutFloat(f))],
        [win, win.connect('destroy', () => {
            f.dead = true;
            dropFloatGlass(f);
            osds.delete(win);
        })],
    ];
    osds.set(win, f);
    win.visible ? shownFloat(f) : styleFloat(f);
}

function detachFloat(f) {
    f.detached = true;
    if (f.dead)
        return;
    f.ids.forEach(([obj, id]) => obj.disconnect(id));
    dropFloatGlass(f);
    untag(f.actor, false);
    [`vitrin-${f.kind}`, `vitrin-${f.kind}-glass`, 'vitrin-light'].forEach(name => f.actor.remove_style_class_name(name));
    if (highlights)
        f.actor.remove_style_class_name(highlights.scope);
}

function styleFloat(f) {
    const actor = f.actor, style = styleOf(f.kind), glass = style.background === 'glass';
    actor.add_style_class_name(`vitrin-${f.kind}`);
    if (highlights)
        actor.add_style_class_name(highlights.scope);
    glass ? actor.add_style_class_name(`vitrin-${f.kind}-glass`) : actor.remove_style_class_name(`vitrin-${f.kind}-glass`);
    glass && style.adaptGlyphs && f.light ? actor.add_style_class_name('vitrin-light') : actor.remove_style_class_name('vitrin-light');
    if (!glass || !f.holder.visible || Main.uiGroup.get_skip_paint(f.holder))
        return dropFloatGlass(f);
    if (!f.bg) {
        createGlass(f);
        const bg = f.bg;
        bg.connect('destroy', () => {
            if (f.bg === bg)
                f.bg = f.scene = f.effects = null;
        });
        f.holder.bind_property('opacity', bg, 'opacity', GObject.BindingFlags.SYNC_CREATE);
        f.holder.get_parent().insert_child_below(bg, f.holder);
    }
    layoutFloat(f);
}

function offsetIn(actor, holder) {
    let x = 0, y = 0;
    for (let item = actor; item !== holder; item = item.get_parent()) {
        const box = item.get_allocation_box();
        x += box.x1;
        y += box.y1;
    }
    return [x, y];
}

function layoutFloat(f) {
    if (!f.bg)
        return;
    const style = styleOf(f.kind), outer = f.holder.get_allocation_box(), inner = f.actor.get_allocation_box();
    const [dx, dy] = offsetIn(f.actor, f.holder);
    const x = outer.x1 + dx, y = outer.y1 + dy, width = inner.get_width(), height = inner.get_height();
    const [px, py] = f.holder.get_parent().get_transformed_position();
    f.bg.set_position(x, y);
    f.bg.set_size(width, height);
    f.scene.set_position(-px - x, -py - y);
    setGlass(f, width, height, { x: 0, y: 0 }, { ...style, lensWidth: Math.min(style.lensWidth, Lib.lensLimit(height, global.ui_scale)), shadow: 0 });
    placeChild(f.bg, new Clutter.ActorBox({ x1: x, y1: y, x2: x + width, y2: y + height }), ALLOCATE_FLAGS);
}

function shownFloat(f) {
    styleFloat(f);
    if (!f.bg)
        return;
    glyphs(f.actor);
    if (f.later)
        return;
    f.later = Meta.later_add(Meta.LaterType.BEFORE_REDRAW, () => {
        f.later = 0;
        if (!f.bg)
            return GLib.SOURCE_REMOVE;
        f.holder.get_parent().set_child_below_sibling(f.bg, f.holder);
        if (!styleOf(f.kind).adaptGlyphs)
            return GLib.SOURCE_REMOVE;
        const node = f.actor.get_theme_node(), [dx, dy] = offsetIn(f.actor, f.holder);
        const [px, py] = f.holder.get_parent().get_transformed_position();
        const rect = { x: px + f.holder.x + dx, y: py + f.holder.y + dy, width: f.actor.width, height: f.actor.height };
        const bands = [Math.floor(rect.y + node.get_padding(St.Side.TOP) / 2),
                       Math.floor(rect.y + rect.height - 1 - node.get_padding(St.Side.BOTTOM) / 2)];
        pick(Lib.samplePoints(false, rect, bands, MENU_SAMPLES), lums => {
            if (f.detached || f.dead || !f.bg)
                return;
            f.light = Lib.isLight(f.light, average(lums));
            styleFloat(f);
        });
        return GLib.SOURCE_REMOVE;
    });
}

function dropFloatGlass(f) {
    for (const id of [f.later, f.restack])
        if (id)
            Meta.later_remove(id);
    f.later = f.restack = 0;
    dropGlass(f);
}

function previewWindow() {
    const pid = config.notificationPreview;
    return global.get_window_actors().some(actor => !actor.is_destroyed() && actor.meta_window.get_pid() === pid);
}

function syncPreview() {
    const pid = config.notificationPreview;
    const show = !!pid && global.display.focus_window?.get_pid() === pid;
    if (show === !!preview)
        return;
    if (!show) {
        dropPreview();
        if (pid && !previewWindow())
            settings.setValue('notification-preview', 0);
        return;
    }
    const source = new MessageTray.SystemNotificationSource();
    Main.messageTray.add(source);
    const notification = new MessageTray.Notification(source, meta.name, _('Notifications look like this with the current settings.'),
        { silent: true });
    notification.setTransient(true);
    const bin = Main.messageTray._notificationBin;
    preview = { source, bin,
                shown: bin.connect('show', () => bin.child === notification.actor && notification.setUrgency(MessageTray.Urgency.CRITICAL)) };
    source.notify(notification);
}

function dropPreview() {
    if (!preview)
        return;
    preview.bin.disconnect(preview.shown);
    preview.source.destroy();
    preview = null;
}

function syncTitlebars() {
    if (!config.titlebarEnabled || closed)
        return stopTitlebars();
    if (!titlebarSignals.length) {
        const on = (obj, name, fn) => titlebarSignals.push([obj, obj.connect(name, fn)]);
        on(global.display, 'window-created', queueTitlebars);
        on(global.display, 'restacked', queueTitlebars);
        on(global.workspace_manager, 'active-workspace-changed', queueTitlebars);
        on(Main.layoutManager, 'monitors-changed', queueTitlebars);
    }
    queueTitlebars();
}

function stopTitlebars() {
    titlebarSignals.forEach(([obj, id]) => obj.disconnect(id));
    titlebarSignals = [];
    watched.forEach(unwatch);
    watched.clear();
    if (titlebarTimer)
        GLib.source_remove(titlebarTimer);
    titlebarTimer = 0;
    titlebars.forEach(detachTitlebar);
    titlebars.clear();
    titlebarHeight = 0;
}

function unwatch(ids) {
    ids.forEach(([obj, id]) => obj.is_finalized?.() || obj.disconnect(id));
}

function watchWindow(win, actor) {
    if (watched.has(win) || actor.is_destroyed())
        return;
    const ids = [[actor, actor.connect('notify::visible', queueTitlebars)], [actor, actor.connect('transitions-completed', queueTitlebars)]];
    for (const name of ['position-changed', 'size-changed', 'notify::fullscreen', 'notify::maximized-horizontally', 'notify::maximized-vertically'])
        ids.push([win, win.connect(name, queueTitlebars)]);
    ids.push([win, win.connect('unmanaged', () => {
        unwatch(watched.get(win) ?? []);
        watched.delete(win);
        queueTitlebars();
    })]);
    watched.set(win, ids);
}

function queueTitlebars() {
    if (!config.titlebarEnabled || closed || titlebarTimer)
        return;
    titlebarTimer = GLib.idle_add(GLib.PRIORITY_HIGH_IDLE, () => {
        titlebarTimer = 0;
        updateTitlebars();
        return GLib.SOURCE_REMOVE;
    });
}

function updateTitlebars() {
    const windows = global.get_window_actors().map(actor => {
        const win = actor.meta_window;
        const frame = win.get_frame_rect();
        const maximized = win.get_maximized() === Meta.MaximizeFlags.BOTH;
        watchWindow(win, actor);
        return {
            id: win, actor, frame, maximized,
            title: win.frame_rect_to_client_rect(frame).y - frame.y,
            shown: actor.visible,
            settled: settled(actor),
            decorated: win.decorated && !win.is_client_decorated() && TITLEBAR_TYPES.includes(win.get_window_type())
                && !(config.titlebarSkipMaximized && maximized),
            fullscreen: win.is_fullscreen(),
        };
    });
    const style = styleOf('titlebar');
    const margin = Math.ceil((style.blur * 3 + style.lensWidth) * global.ui_scale);
    const plan = new Map(Lib.titlebarPlan(windows, margin).map(entry => [entry.id, entry]));
    for (const [win, t] of titlebars) {
        if (!plan.has(win) || t.surface !== surfaceOf(t.actor)) {
            detachTitlebar(t);
            titlebars.delete(win);
        }
    }
    const normal = windows.find(w => w.decorated && w.title > 0 && !w.maximized && w.id.get_window_type() === Meta.WindowType.NORMAL);
    if (normal && normal.title !== titlebarHeight) {
        titlebarHeight = normal.title;
        limitTitlebarLens();
    }
    const actors = new Map(windows.map(w => [w.id, w.actor]));
    const backgrounds = backgroundActors();
    for (const [win, entry] of plan) {
        const t = titlebars.get(win) ?? attachTitlebar(actors.get(win));
        if (t)
            layoutTitlebar(t, entry, [...backgrounds, ...entry.backdrop.map(lower => actors.get(lower))], style);
    }
}

function limitTitlebarLens() {
    const data = settings.settingsData['titlebar-lens-width'];
    if (!titlebarHeight || !data)
        return;
    const max = Lib.lensLimit(titlebarHeight, global.ui_scale);
    const changed = data.max !== max;
    data.max = max;
    styles = {};
    if (settings.getValue('titlebar-lens-width') > max)
        return settings.setValue('titlebar-lens-width', max);
    if (changed)
        settings._saveToFile();
}

function settled(actor) {
    return actor.opacity === 255 && actor.scale_x === 1 && actor.scale_y === 1
        && !ANIMATED.some(property => actor.get_transition(property));
}

function surfaceOf(actor) {
    return actor.get_children().find(child => child.get_content?.() instanceof Meta.ShapedTexture) ?? null;
}

function attachTitlebar(actor) {
    const surface = surfaceOf(actor);
    if (!surface)
        return null;
    const t = { actor, surface, win: actor.meta_window, layer: new TitlebarLayer() };
    t.box = new St.Widget({ clip_to_allocation: true });
    t.glass = new St.Widget({ clip_to_allocation: true });
    t.scene = new Clutter.Actor();
    t.scene.set_flags(Clutter.ActorFlags.NO_LAYOUT);
    t.glass.add_child(t.scene);
    t.effects = [new GlassEffect(), new BlurEffect(), new BlurEffect()];
    t.effects.forEach(effect => t.glass.add_effect(effect));
    t.copy = new Clutter.Actor({ content: surface.get_content() });
    t.composite = new TitlebarEffect();
    t.box.add_child(t.glass);
    t.box.add_child(t.copy);
    t.box.add_effect(t.composite);
    t.layer.add_child(t.box);
    surface.add_child(t.layer);
    t.follow = () => t.scene.set_position(-(actor.x + t.box.x), -(actor.y + t.box.y));
    t.ids = ['notify::x', 'notify::y'].map(name => actor.connect(name, t.follow));
    t.ids.push(actor.connect('destroy', () => {
        t.dead = true;
        titlebars.delete(t.win);
    }));
    titlebars.set(t.win, t);
    return t;
}

function layoutTitlebar(t, entry, backdrop, style) {
    const buffer = t.win.get_buffer_rect();
    const x = entry.bar.x - buffer.x, y = entry.bar.y - buffer.y, { width, height } = entry.bar;
    const key = [x, y, width, height, t.surface.width, t.surface.height, global.ui_scale].join();
    if (key === t.key && style === t.style && backdrop.length === t.backdrop.length && backdrop.every((actor, i) => actor === t.backdrop[i]))
        return t.follow();
    t.key = key;
    t.style = style;
    t.backdrop = backdrop;
    t.box.set_position(x, y);
    t.box.set_size(width, 2 * height);
    t.glass.set_size(width, height);
    t.copy.set_position(-x, height - y);
    t.copy.set_size(t.surface.width, t.surface.height);
    t.copy.set_clip(x, y, width, height);
    const lensWidth = Math.min(style.lensWidth, Lib.lensLimit(height, global.ui_scale));
    setGlass(t, width, height, { x: -1, y: -1 }, { ...style, lensWidth, radius: 0, shadow: 0 });
    t.composite.uniforms = { width, height: 2 * height, bar: height, halo: style.glyphShadow, spread: 1.5 * global.ui_scale };
    t.follow();
    populate(t.scene, backdrop);
}

function detachTitlebar(t) {
    if (t.dead)
        return;
    t.ids.forEach(id => t.actor.disconnect(id));
    t.layer.destroy();
}

function backgroundActors() {
    return global.get_background_actors?.() ?? [global.background_actor];
}

function backdropActors() {
    const backgrounds = backgroundActors();
    const backdrop = actor => backgrounds.includes(actor) || actor instanceof Meta.WindowActor;
    return (global.window_group?.get_children() ?? []).flatMap(actor => backdrop(actor) ? [actor] : actor.get_children())
        .filter(backdrop);
}

function populate(scene, actors = backdropActors()) {
    const clones = new Map();
    for (const clone of scene.get_children()) {
        if (actors.includes(clone.source) && !clones.has(clone.source))
            clones.set(clone.source, clone);
        else
            clone.destroy();
    }
    actors.forEach((actor, i) => {
        let clone = clones.get(actor);
        if (!clone) {
            clone = new Clutter.Clone({ source: actor });
            clone.add_constraint(new Clutter.BindConstraint({ source: actor, coordinate: Clutter.BindCoordinate.POSITION }));
            actor.bind_property('visible', clone, 'visible', GObject.BindingFlags.SYNC_CREATE);
            scene.insert_child_at_index(clone, i);
        } else if (scene.get_child_at_index(i) !== clone) {
            scene.set_child_at_index(clone, i);
        }
    });
}

function captured(panel, s, event) {
    const type = event.type();
    if (s.narrow && MARGIN_EVENTS.includes(type)) {
        const [x, y] = event.get_coords();
        if (!s.zones.some(zone => inside(zone, x, y))) {
            if (type === Clutter.EventType.BUTTON_PRESS) {
                windowAt(x, y)?.activate(event.get_time());
                panel._leavePanel();
            }
            return Clutter.EVENT_STOP;
        }
    }
    return config.edgeButtons ? forward(panel, event) : Clutter.EVENT_PROPAGATE;
}

function inside(actor, x, y) {
    const [ax, ay] = actor.get_transformed_position().map(Math.round);
    const [width, height] = actor.get_transformed_size().map(Math.round);
    return x >= ax && x < ax + width && y >= ay && y < ay + height;
}

function windowAt(x, y) {
    return global.get_window_actors().reverse().map(actor => actor.visible && actor.meta_window)
        .find(win => win && Lib.intersects(win.get_frame_rect(), { x, y, width: 1, height: 1 })) ?? null;
}

function forward(panel, event) {
    const actor = panel.actor;
    const type = event.type();
    if (event.get_source() !== actor || !FORWARDED.includes(type))
        return Clutter.EVENT_PROPAGATE;
    const [x, y] = actor.get_transformed_position();
    const [cx, cy] = Lib.clampToContent(...event.get_coords(), { x, y, width: actor.get_width(), height: actor.get_height() }, insets(panel));
    const target = global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, cx, cy);
    if (!target || target === actor || !actor.contains(target))
        return Clutter.EVENT_PROPAGATE;
    if (type === Clutter.EventType.BUTTON_PRESS) {
        pending = { actor, target, button: event.get_button() };
        releaseId ||= global.stage.connect('captured-event', (stage, e) => release(e));
    }
    dispatch(actor, target, event);
    return Clutter.EVENT_STOP;
}

function release(event) {
    if (!pending || event.type() !== Clutter.EventType.BUTTON_RELEASE || event.get_button() !== pending.button)
        return Clutter.EVENT_PROPAGATE;
    const { actor, target } = pending;
    endRelease();
    dispatch(actor, target, event);
    return Clutter.EVENT_STOP;
}

function endRelease() {
    pending = null;
    if (releaseId)
        global.stage.disconnect(releaseId);
    releaseId = 0;
}

function dispatch(actor, target, event) {
    for (; target && target !== actor; target = target.get_parent())
        if (target.event(event, false))
            return;
}
