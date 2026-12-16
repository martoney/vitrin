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
const REBUILD_KEYS = ['background', 'menu-background', 'menu-style', 'edge-buttons', 'instant-hide'];
const LIVE_KEYS = ['gap', 'side-margin', 'inner-padding', 'round-menu', ...Lib.STYLE_KEYS,
                   ...Object.entries(Lib.TARGETS).flatMap(([target, keys]) => keys.map(key => `${target}-${key}`))]
    .filter(key => !REBUILD_KEYS.includes(key));
const TITLEBAR_TYPES = [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG, Meta.WindowType.UTILITY];
const ANIMATED = ['x', 'y', 'opacity', 'scale-x', 'scale-y', 'translation-x', 'translation-y'];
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

let meta, settings, pending, highlights, menuPatch, BlurEffect, GlassEffect, RoundEffect, TitlebarEffect, TitlebarLayer;
let tickTimer = 0, soonTimer = 0, titlebarTimer = 0, flashTimer = 0, releaseId = 0, epoch = 0, writing = false, rewrite = false, dragging = false;
let titlebarHeight = 0, closed = false, preview = null, styles = {}, attention = null, presetSeen = '';
const config = {};
const signals = [], titlebarSignals = [], bannerIds = [], uiIds = [];
const panels = new Map();
const menus = new Map();
const titlebars = new Map();
const floats = new Map();
const popups = new Map();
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
    bind('titlebar-enabled', syncTitlebars);
    bind('titlebar-style', refresh);
    bind('panel-enabled', rebuild);
    bind('titlebar-skip-maximized', queueTitlebars);
    for (const kind of Lib.FLOATS) {
        bind(`${kind}-enabled`, syncFloats);
        bind(`${kind}-style`, refresh);
    }
    bind('notification-preview', syncPreview);
    settings.bind('preset', 'preset');
    bind('edge-size', () => {
        refresh();
        flashEdges();
    });
    closed = false;
    const on = (obj, name, fn) => link(signals, obj, name, fn);
    const repopulate = (group, actor) => {
        const actors = backdropActors();
        surfaces().forEach(s => populate(s.scene, actors));
        soon();
        queueTitlebars();
        if (actor instanceof Meta.WindowActor) {
            const id = actor.connect('first-frame', () => {
                actor.disconnect(id);
                if (signals.length)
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
        unlink(signals);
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
    on(settings, 'settings-changed', syncStyles);
    try {
        migrateStyles();
        syncAll();
        refresh();
        presetSeen = config.preset;
        syncStyles();
        if (config.notificationPreview && !previewWindow())
            settings.setValue('notification-preview', 0);
        syncPreview();
    } catch (e) {
        disable();
        throw e;
    }
}

function migrateStyles() {
    let changed = false;
    for (const target of Object.keys(Lib.TARGETS)) {
        const follow = settings.settingsData[`${target}-follow`];
        if (follow.value !== false)
            continue;
        settings.settingsData[`${target}-style`].value = 'own';
        config[Lib.camel(`${target}-style`)] = 'own';
        follow.value = true;
        changed = true;
    }
    if (changed)
        settings._saveToFile();
}

function syncAll() {
    syncMenus();
    syncTitlebars();
    syncFloats();
}

function repaint() {
    panels.forEach((s, panel) => claimInput(panel, s));
    floats.forEach(styleFloat);
    soon();
}

function syncPreset() {
    const presets = settings.settingsData.preset.presets;
    const picked = config.preset !== presetSeen && presets[config.preset];
    if (picked) {
        for (const [key, value] of Object.entries(picked))
            settings.settingsData[key].value = value;
        presetSeen = config.preset;
        return { changed: true, restyle: true };
    }
    const name = config.preset === 'manual' && presetSeen !== 'manual' ? 'manual'
        : Lib.matchPreset(Object.fromEntries(Object.keys(presets.morion).map(key => [key, settings.getValue(key)])), presets);
    presetSeen = name;
    if (name === config.preset)
        return { changed: false, restyle: false };
    settings.settingsData.preset.value = name;
    return { changed: true, restyle: false };
}

function syncStyles() {
    const preset = syncPreset();
    if (preset.restyle)
        styles = {};
    if (mirrorStyles() || preset.changed)
        settings._saveToFile();
    if (preset.restyle)
        refresh();
}

function mirrorStyles() {
    const limit = titlebarHeight ? Lib.lensLimit(titlebarHeight, global.ui_scale) : Infinity;
    let changed = false;
    for (const [target, keys] of Object.entries(Lib.TARGETS)) {
        if (config[Lib.camel(`${target}-style`)] !== 'inherit')
            continue;
        for (const key of keys) {
            const value = target === 'titlebar' && key === 'lens-width' ? Math.min(settings.getValue(key), limit) : settings.getValue(key);
            const data = settings.settingsData[`${target}-${key}`];
            if (data.value === value)
                continue;
            data.value = value;
            changed = true;
        }
    }
    return changed;
}

function disable() {
    if (!settings)
        return;
    epoch++;
    rewrite = false;
    unlink(signals);
    stopTicks();
    unpatchMenus();
    dropAll(menus, detachMenu);
    stopTitlebars();
    dropPreview();
    syncFloats([]);
    if (flashTimer)
        GLib.source_remove(flashTimer);
    flashTimer = 0;
    unloadHighlights();
    deleteStylesheet();
    endRelease();
    dropAll(panels, detach);
    settings.finalize();
    settings = attention = null;
}

function rebuild() {
    const open = [...menus.keys()].filter(menu => menu.isOpen);
    dropAll(menus, detachMenu);
    dropAll(panels, detach);
    syncAll();
    refresh();
    if (menuPatch)
        open.forEach(menu => buildMenuGlass(attachMenu(menu)));
}

function styleOf(kind) {
    return styles[kind] ??= Lib.styleFor(config, kind);
}

function surfaces() {
    return [...panels.values(), ...[...menus.values()].filter(ms => ms.menu.actor.visible), ...floats.values()]
        .filter(s => s.scene && !s.detached);
}

function link(ids, obj, name, fn) {
    ids.push([obj, obj.connect(name, fn)]);
}

function unlink(ids) {
    ids.splice(0).forEach(([obj, id]) => obj.is_finalized?.() || obj.disconnect(id));
}

function dropAll(map, drop) {
    map.forEach(drop);
    map.clear();
}

function toggleClass(actor, name, on) {
    on ? actor.add_style_class_name(name) : actor.remove_style_class_name(name);
}

function tagSurface(actor, kind, glass, light) {
    actor.add_style_class_name(`vitrin-${kind}`);
    if (highlights)
        actor.add_style_class_name(highlights.scope);
    toggleClass(actor, `vitrin-${kind}-glass`, glass);
    toggleClass(actor, 'vitrin-light', light);
}

function untagSurface(actor, kind) {
    [`vitrin-${kind}`, `vitrin-${kind}-glass`, 'vitrin-light'].forEach(name => actor.remove_style_class_name(name));
    if (highlights)
        actor.remove_style_class_name(highlights.scope);
}

function paddingOf(panel) {
    return Lib.barPadding(panel.is_vertical, config.gap, config.sideMargin, config.innerPadding);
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
    const floatOptions = Lib.FLOATS.map(kind => {
        const look = styleOf(kind);
        return { kind, glass: look.background === 'glass', radius: look.radius, shadow: look.shadow, highlightColor: look.highlightColor,
                 glyphShadow: look.glyphShadow };
    });
    const key = JSON.stringify([panelOptions, menuOptions, floatOptions]);
    if (highlights && highlights.theme === theme && highlights.key === key)
        return;
    if (writing) {
        rewrite = true;
        return;
    }
    const scope = `vitrin-${GLib.uuid_string_random().slice(0, 8)}`;
    const path = stylesheetPath();
    const css = Lib.highlightCss(scope, panelOptions) + Lib.menuCss(scope, menuOptions)
        + floatOptions.map(options => Lib.floatCss(options.kind, scope, options)).join('');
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
                    floats.forEach(f => f.actor.add_style_class_name(scope));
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
    floats.forEach(f => f.actor.remove_style_class_name(highlights.scope));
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
        const p = paddingOf(panel);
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
    floats.forEach(styleFloat);
    restartTicks();
    soon();
    syncTitlebars();
}

function modern(panel) {
    return panel instanceof St.Widget;
}

function insets(panel) {
    return Object.fromEntries(Object.entries(paddingOf(panel)).map(([side, value]) => [side, value * global.ui_scale]));
}

function insetBoxes(panel) {
    const p = paddingOf(panel);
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
    toggleClass(box, 'vitrin-light', light);
    if (!fade || panel._hidden)
        return;
    for (const item of glyphs(box)) {
        item.opacity = FADE_FROM;
        item.ease({ opacity: 255, duration: FADE, mode: Clutter.AnimationMode.EASE_OUT_QUAD });
    }
}

function createGlass(s, actors) {
    s.bg = new St.Widget({ clip_to_allocation: true });
    s.scene = new Clutter.Actor();
    s.scene.set_flags(Clutter.ActorFlags.NO_LAYOUT);
    s.bg.add_child(s.scene);
    populate(s.scene, actors);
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
        link(s.ids, panel.actor, 'notify::x', follow);
        link(s.ids, panel.actor, 'notify::y', follow);
        link(s.ids, panel.actor, 'transitions-completed', () => {
            syncScene(panel, s);
            soon();
        });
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
        link(s.ids, panel.actor, 'notify::allocation', () => allocate(panel, s));
    } else {
        link(s.ids, panel.actor, 'allocate', (actor, box, flags) => allocate(panel, s, flags));
    }
    link(s.ids, panel.actor, 'captured-event', (actor, event) => captured(panel, s, event));
    link(s.ids, panel.actor, 'transitions-completed', () => claimInput(panel, s));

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
    unlink(s.ids);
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
    dropAll(menus, detachMenu);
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
    const on = (obj, name, fn) => link(ms.ids, obj, name, fn);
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
    unlink(ms.ids);
    dropGlass(ms);
    ms.follow = null;
    stopSlide(ms);
    restore(ms);
    untagSurface(menu.actor, 'menu');
    previews(ms).forEach(bin => {
        bin.remove_effect_by_name('vitrin-round');
        bin.clip_to_allocation = false;
    });
    untag(menu.actor);
}

function styleMenu(ms) {
    if (!ms.dead)
        tagSurface(ms.menu.actor, 'menu', ms.glass, ms.glass && styleOf('menu').adaptGlyphs && ms.light);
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

function syncFloats(kinds = Lib.FLOATS.filter(kind => Lib.shown(config, kind))) {
    const on = kind => kinds.includes(kind);
    for (const f of [...floats.values()])
        if (!on(f.kind))
            detachFloat(f);
    if (!on('alttab'))
        dropAll(popups, unlink);
    const bin = Main.messageTray._notificationBin;
    if (!on('notification'))
        unlink(bannerIds);
    else if (!bannerIds.length)
        link(bannerIds, bin, 'notify::child', () => holdBanner(bin));
    if (on('notification'))
        holdBanner(bin);
    if (!['tooltip', 'osd', 'alttab'].some(on))
        return unlink(uiIds);
    if (!uiIds.length)
        link(uiIds, Main.uiGroup, 'actor-added', (group, actor) => adopt(actor));
    Main.uiGroup.get_children().forEach(adopt);
}

function adopt(actor) {
    if (config.tooltipEnabled && actor instanceof St.Label && actor.get_name() === 'Tooltip')
        attachFloat('tooltip', actor);
    else if (config.osdEnabled && actor instanceof OsdWindow.OsdWindow)
        attachFloat('osd', actor._hbox, actor);
    else if (config.alttabEnabled && actor.get_name() === 'altTabPopup' && !popups.has(actor))
        watchSwitcher(actor);
}

function watchSwitcher(popup) {
    const ids = [];
    const adoptList = actor => actor.has_style_class_name?.('switcher-list') && attachFloat('alttab', actor);
    link(ids, popup, 'actor-added', (container, actor) => {
        adoptList(actor);
        floats.forEach(f => f.holder.get_parent() === popup && restackFloat(f));
    });
    link(ids, popup, 'destroy', () => popups.delete(popup));
    popups.set(popup, ids);
    popup.get_children().forEach(adoptList);
}

function holdBanner(bin) {
    const table = bin.child?.get_child?.() ?? null;
    for (const f of [...floats.values()])
        if (f.kind === 'notification' && f.actor !== table)
            detachFloat(f);
    if (table?.get_name() === 'notification')
        attachFloat('notification', table, bin);
}

function attachFloat(kind, actor, holder = actor) {
    if (floats.has(actor))
        return;
    const f = { kind, actor, holder, ids: [], light: false, later: 0 };
    const forget = () => {
        f.detached = true;
        unlink(f.ids);
        dropFloatGlass(f);
        floats.delete(actor);
    };
    link(f.ids, holder, 'show', () => shownFloat(f));
    link(f.ids, holder, 'hide', () => dropFloatGlass(f));
    for (const item of new Set([actor, holder])) {
        link(f.ids, item, 'notify::allocation', () => layoutFloat(f));
        link(f.ids, item, 'destroy', forget);
    }
    floats.set(actor, f);
    holder.visible ? shownFloat(f) : styleFloat(f);
}

function restackFloat(f) {
    if (f.restack || !f.bg)
        return;
    f.restack = Meta.later_add(Meta.LaterType.BEFORE_REDRAW, () => {
        f.restack = 0;
        if (f.bg)
            f.holder.get_parent().set_child_below_sibling(f.bg, f.holder);
        return GLib.SOURCE_REMOVE;
    });
}

function detachFloat(f) {
    f.detached = true;
    floats.delete(f.actor);
    unlink(f.ids);
    dropFloatGlass(f);
    untag(f.actor, false);
    untagSurface(f.actor, f.kind);
}

function styleFloat(f) {
    const style = styleOf(f.kind), glass = style.background === 'glass';
    tagSurface(f.actor, f.kind, glass, glass && style.adaptGlyphs && f.light);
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
            if (f.detached || !f.bg)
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

function titlebarsOn() {
    return !closed && Lib.shown(config, 'titlebar', styleOf('titlebar'));
}

function syncTitlebars() {
    if (!titlebarsOn())
        return stopTitlebars();
    if (!titlebarSignals.length) {
        const on = (obj, name, fn) => link(titlebarSignals, obj, name, fn);
        on(global.display, 'window-created', queueTitlebars);
        on(global.display, 'restacked', queueTitlebars);
        on(global.workspace_manager, 'active-workspace-changed', queueTitlebars);
        on(Main.layoutManager, 'monitors-changed', queueTitlebars);
    }
    queueTitlebars();
}

function stopTitlebars() {
    unlink(titlebarSignals);
    dropAll(watched, unlink);
    if (titlebarTimer)
        GLib.source_remove(titlebarTimer);
    titlebarTimer = 0;
    dropAll(titlebars, detachTitlebar);
    titlebarHeight = 0;
}

function watchWindow(win, actor) {
    if (watched.has(win) || actor.is_destroyed())
        return;
    const ids = [];
    for (const name of ['notify::visible', 'transitions-completed'])
        link(ids, actor, name, queueTitlebars);
    for (const name of ['position-changed', 'size-changed', 'notify::fullscreen', 'notify::maximized-horizontally', 'notify::maximized-vertically'])
        link(ids, win, name, queueTitlebars);
    link(ids, win, 'unmanaged', () => {
        unlink(ids);
        watched.delete(win);
        queueTitlebars();
    });
    watched.set(win, ids);
}

function queueTitlebars() {
    if (!titlebarsOn() || titlebarTimer)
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
    const t = { actor, surface, win: actor.meta_window, layer: new TitlebarLayer(), ids: [] };
    t.box = new St.Widget({ clip_to_allocation: true });
    createGlass(t, []);
    t.copy = new Clutter.Actor({ content: surface.get_content() });
    t.composite = new TitlebarEffect();
    t.box.add_child(t.bg);
    t.box.add_child(t.copy);
    t.box.add_effect(t.composite);
    t.layer.add_child(t.box);
    surface.add_child(t.layer);
    t.follow = () => t.scene.set_position(-(actor.x + t.box.x), -(actor.y + t.box.y));
    link(t.ids, actor, 'notify::x', t.follow);
    link(t.ids, actor, 'notify::y', t.follow);
    link(t.ids, actor, 'destroy', () => {
        t.dead = true;
        titlebars.delete(t.win);
    });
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
    t.bg.set_size(width, height);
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
    unlink(t.ids);
    if (!t.dead)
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
