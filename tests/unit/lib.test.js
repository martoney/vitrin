const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const file = path.join(__dirname, '../../src/6.6/lib.js');
vm.runInThisContext(fs.readFileSync(file, 'utf8'), { filename: file });
const Lib = globalThis;
const selectors = css => css.split('{').slice(0, -1).flatMap(block => block.split('}').pop().split(',')).map(selector => selector.trim());

test('barPadding puts the gap across the panel and the side margin along it', () => {
    assert.deepEqual(Lib.barPadding(false, 10, 20, 0), { top: 10, right: 20, bottom: 10, left: 20 });
    assert.deepEqual(Lib.barPadding(true, 10, 20, 0), { top: 20, right: 10, bottom: 20, left: 10 });
    assert.deepEqual(Lib.barPadding(false, 0, 0, 0), { top: 0, right: 0, bottom: 0, left: 0 });
});

test('barPadding adds the inner padding on every side', () => {
    assert.deepEqual(Lib.barPadding(false, 10, 20, 4), { top: 14, right: 24, bottom: 14, left: 24 });
});

test('extraThickness adds the gap and inner padding on both sides, scaled', () => {
    assert.equal(Lib.extraThickness(10, 0, 1), 20);
    assert.equal(Lib.extraThickness(10, 0, 2), 40);
    assert.equal(Lib.extraThickness(10, 4, 2), 56);
    assert.equal(Lib.extraThickness(0, 0, 2), 0);
});

test('barBox insets by the gap across and the side margin along the panel', () => {
    assert.deepEqual(Lib.barBox(false, 1920, 60, 10, 30, 1), { x1: 30, y1: 10, x2: 1890, y2: 50 });
    assert.deepEqual(Lib.barBox(true, 60, 1080, 10, 30, 2), { x1: 20, y1: 60, x2: 40, y2: 1020 });
});

test('clampToContent pulls points in the margins one pixel inside the content edge', () => {
    const box = { x: 0, y: 1020, width: 1920, height: 60 };
    const pad = { top: 10, right: 26, bottom: 10, left: 26 };
    assert.deepEqual(Lib.clampToContent(0, 1079, box, pad), [27, 1068]);
    assert.deepEqual(Lib.clampToContent(1919, 1079, box, pad), [1892, 1068]);
    assert.deepEqual(Lib.clampToContent(500, 1050, box, pad), [500, 1050]);
    assert.deepEqual(Lib.clampToContent(500, 1020, box, pad), [500, 1031]);
});

test('dodge hides immediately when a window causes the hide', () => {
    const d = Lib.dodge({ mouse: false, leftAt: 0 }, { shouldShow: false, mouseEntered: false, now: 10000, hideDelay: 500 });
    assert.equal(d.hideNow, true);
});

test('dodge keeps the hide delay right after the pointer leaves the panel', () => {
    const left = Lib.dodge({ mouse: true, leftAt: 0 }, { shouldShow: false, mouseEntered: false, now: 10000, hideDelay: 500 });
    assert.equal(left.hideNow, false);
    assert.equal(left.leftAt, 10000);
    const recheck = Lib.dodge(left, { shouldShow: false, mouseEntered: false, now: 10250, hideDelay: 500 });
    assert.equal(recheck.hideNow, false);
    const later = Lib.dodge(recheck, { shouldShow: false, mouseEntered: false, now: 10600, hideDelay: 500 });
    assert.equal(later.hideNow, true);
});

test('dodge never hides when the panel should show', () => {
    const d = Lib.dodge({ mouse: false, leftAt: 0 }, { shouldShow: true, mouseEntered: true, now: 10000, hideDelay: 0 });
    assert.equal(d.hideNow, false);
    assert.equal(d.mouse, true);
});

test('dodge with no hide delay hides as soon as the pointer is gone', () => {
    const d = Lib.dodge({ mouse: true, leftAt: 0 }, { shouldShow: false, mouseEntered: false, now: 10000, hideDelay: 0 });
    assert.equal(d.hideNow, true);
});

const OPTIONS = { radius: 10, color: 'rgba(255,255,255,0.16)', roundMenu: true, attention: 'rgba(240, 74, 80, 0.75)' };

test('highlightCss scopes every rule to the given panel class', () => {
    const css = Lib.highlightCss('vitrin-abc', OPTIONS);
    assert.match(css, /#panel\.vitrin-abc \.applet-box:hover,/);
    assert.match(css, /#panel\.vitrin-abc \.applet-cornerbar-box:hover,/);
    assert.match(css, /#panel\.vitrin-abc\.vitrin-glass \.grouped-window-list-item-box:focus,/);
    assert.match(css, /border-radius: 10px;/);
    assert.match(css, /background-color: rgba\(255,255,255,0\.16\);/);
    for (const selector of selectors(css))
        assert.match(selector.trim(), /^#panel\.vitrin-abc[ .]/);
    assert.equal(css.split('{').length, css.split('}').length);
});

test('highlightCss makes the menu button round only when asked', () => {
    const capsule = /\.applet-box\.menu-cinnamon-org-applet:hover,\n[^{]*\{\n    border-radius: 999px;/;
    assert.match(Lib.highlightCss('s', OPTIONS), capsule);
    assert.doesNotMatch(Lib.highlightCss('s', { ...OPTIONS, roundMenu: false }), capsule);
});

test('highlightCss shapes attention highlights like the rest and makes them translucent', () => {
    const css = Lib.highlightCss('s', OPTIONS);
    assert.match(css, /\.grouped-window-list-item-demands-attention,\n#panel\.s \.window-list-item-demands-attention \{\n    border-radius: 10px;/);
    assert.match(css, /background-gradient-direction: none;\n    background-color: rgba\(240, 74, 80, 0\.75\);/);
    assert.doesNotMatch(Lib.highlightCss('s', { ...OPTIONS, attention: null }), /background-gradient-direction/);
});

test('highlightCss hides the Show Desktop bar until hovered', () => {
    assert.match(Lib.highlightCss('s', OPTIONS), /#panel\.s \.applet-cornerbar,\n[^{]*\{\n    background-color: transparent;/);
});

test('luminance weighs green highest and spans 0..1', () => {
    assert.equal(Lib.luminance({ red: 0, green: 0, blue: 0 }), 0);
    assert.ok(Math.abs(Lib.luminance({ red: 255, green: 255, blue: 255 }) - 1) < 1e-9);
    assert.ok(Lib.luminance({ red: 0, green: 255, blue: 0 }) > Lib.luminance({ red: 255, green: 0, blue: 255 }));
});

test('isLight switches with hysteresis', () => {
    assert.equal(Lib.isLight(false, 0.55), false);
    assert.equal(Lib.isLight(false, 0.65), true);
    assert.equal(Lib.isLight(true, 0.55), true);
    assert.equal(Lib.isLight(true, 0.45), false);
});

test('sampleBands lies inside the bar, in the inner padding, on both sides', () => {
    assert.deepEqual(Lib.sampleBands(false, { x: 0, y: 2738, width: 5120, height: 142 }, 10, 3, 2), [2763, 2854]);
    assert.deepEqual(Lib.sampleBands(true, { x: 0, y: 0, width: 60, height: 1080 }, 10, 0, 1), [10, 49]);
});

test('samplePoints spreads samples along the region on every band', () => {
    const points = Lib.samplePoints(false, { x: 100, y: 0, width: 600, height: 40 }, [5, 35], 3);
    assert.deepEqual(points, [[200, 5], [200, 35], [400, 5], [400, 35], [600, 5], [600, 35]]);
    assert.deepEqual(Lib.samplePoints(true, { x: 0, y: 0, width: 40, height: 100 }, [3], 2), [[3, 25], [3, 75]]);
});

test('highlightCss turns glyphs dark in light regions of glass panels, with shadows', () => {
    const css = Lib.highlightCss('s', { ...OPTIONS, shadow: 0.4 });
    assert.match(css, /#panel\.s\.vitrin-glass \.vitrin-light StLabel,\n#panel\.s\.vitrin-glass \.vitrin-light \.vitrin-glyph \{\n    color: rgba\(20, 20, 22, 0\.9\);\n    text-shadow: 0 1px 3px rgba\(255, 255, 255, 0\.4\);/);
    assert.match(css, /#panel\.s\.vitrin-glass StLabel,\n#panel\.s\.vitrin-glass \.vitrin-glyph \{\n    text-shadow: 0 1px 3px rgba\(0, 0, 0, 0\.4\);\n    icon-shadow: 0 1px 3px rgba\(0, 0, 0, 0\.4\);/);
    assert.match(Lib.highlightCss('s', { ...OPTIONS, shadow: 0 }), /text-shadow: none;/);
});

test('isGlyphIcon takes symbolic icons and leaves color icons alone', () => {
    assert.equal(Lib.isGlyphIcon('system-status-icon', 'xsi-printer'), true);
    assert.equal(Lib.isGlyphIcon(null, 'blueman-tray-symbolic'), true);
    assert.equal(Lib.isGlyphIcon(null, '. GThemedIcon xsi-battery-level-70-charging-symbolic xsi-battery'), true);
    assert.equal(Lib.isGlyphIcon(null, 'firefox'), false);
    assert.equal(Lib.isGlyphIcon('applet-icon', '/usr/share/pixmaps/app.png'), false);
    assert.equal(Lib.isGlyphIcon(null, null), false);
});

test('outside drops the points a rectangle covers', () => {
    const rect = { x: 0, y: 1057, width: 1920, height: 66 };
    const points = [[100, 1025], [100, 1068], [2000, 1068], [100, 1056], [100, 1057]];
    assert.deepEqual(Lib.outside(points, rect), [[100, 1025], [2000, 1068], [100, 1056]]);
    assert.deepEqual(Lib.outside(points, { x: 0, y: 5000, width: 1, height: 1 }), points);
});

test('glassUniforms maps a style to shader uniforms', () => {
    const style = { radius: 12, lensWidth: 11, refraction: 0.9, fringe: 1.2, vibrancy: 1.15, frost: 0.04, highlight: 0.5, shadow: 0.28 };
    const u = Lib.glassUniforms(3840, 130, { x: 40, y: 20 }, style, 2);
    assert.equal(u.inset_x, 40);
    assert.equal(u.inset_y, 20);
    assert.equal(u.radius, 24);
    assert.equal(u.scale, 2);
    assert.equal(u.lens, 0.9);
    assert.equal(u.rim, 0.5);
    for (const value of Object.values(u))
        assert.equal(typeof value, 'number');
});

const CONFIG = {
    background: 'glass', radius: 25, blur: 0.5, refraction: 1.5, lensWidth: 40, fringe: 0.3, highlight: 0.4, frost: 0.04,
    vibrancy: 1.15, shadow: 0.2, adaptGlyphs: true, glyphShadow: 0.4, highlightRadius: 10, highlightColor: 'rgba(255,255,255,0.16)',
    menuStyle: 'inherit', menuBackground: 'theme', menuRadius: 8, menuBlur: 4, menuRefraction: 0.5, menuLensWidth: 10, menuFringe: 0,
    menuHighlight: 0.1, menuFrost: 0.2, menuVibrancy: 1, menuShadow: 0.6, menuAdaptGlyphs: false, menuGlyphShadow: 0,
    menuHighlightRadius: 4, menuHighlightColor: 'rgba(0,0,0,0.2)',
};

test('styleFor gives the panel its own keys', () => {
    const style = Lib.styleFor(CONFIG, 'panel');
    assert.equal(style.radius, 25);
    assert.equal(style.background, 'glass');
    assert.equal(style.lensWidth, 40);
    assert.equal(Object.keys(style).length, Lib.STYLE_KEYS.length);
});

test('styleFor makes the menu follow the panel by default', () => {
    assert.deepEqual(Lib.styleFor(CONFIG, 'menu'), Lib.styleFor(CONFIG, 'panel'));
});

test('styleFor uses the menu keys, its background included, once the menu has a custom style', () => {
    const style = Lib.styleFor({ ...CONFIG, menuStyle: 'own' }, 'menu');
    assert.equal(style.background, 'theme');
    assert.equal(style.radius, 8);
    assert.equal(style.lensWidth, 10);
    assert.equal(style.adaptGlyphs, false);
    assert.equal(style.highlightColor, 'rgba(0,0,0,0.2)');
    assert.equal(Lib.styleFor({ ...CONFIG, menuStyle: 'own' }, 'panel').radius, 25);
});

const SURFACES = ['menu', 'titlebar', 'tooltip', 'notification', 'osd', 'alttab'];
const SURFACE_STATES = [[false, 'inherit'], [false, 'own'], [true, 'inherit'], [true, 'own']];

function ownValues(kind, background) {
    return Object.fromEntries(Lib.TARGETS[kind].map(key => {
        const value = CONFIG[Lib.camel(key)];
        const own = key === 'background' ? background : key === 'highlight-color' ? `${kind} highlight`
            : typeof value === 'boolean' ? !value : value + 1 + SURFACES.indexOf(kind);
        return [Lib.camel(`${kind}-${key}`), own];
    }));
}

test('every combination of surfaces on or off and inheriting or custom, over both global and custom backgrounds, styles each surface on its own', () => {
    const combinations = SURFACE_STATES.length ** SURFACES.length;
    const keys = Lib.STYLE_KEYS.map(key => [key, Lib.camel(key)]);
    let checked = 0;
    for (const global of ['glass', 'theme']) {
        for (const custom of ['glass', 'theme']) {
            const own = Object.fromEntries(SURFACES.map(kind => [kind, ownValues(kind, custom)]));
            for (const panel of [true, false]) {
                for (let n = 0; n < combinations; n++) {
                    const states = SURFACES.map((kind, i) => SURFACE_STATES[Math.floor(n / SURFACE_STATES.length ** i) % SURFACE_STATES.length]);
                    const config = { ...CONFIG, background: global, panelEnabled: panel };
                    SURFACES.forEach((kind, i) => Object.assign(config, own[kind], { [`${kind}Enabled`]: states[i][0], [`${kind}Style`]: states[i][1] }));
                    const panelStyle = Lib.styleFor(config, 'panel');
                    if (Lib.shown(config, 'panel', panelStyle) !== panel || panelStyle.background !== global)
                        assert.fail(`panel is wrong with ${JSON.stringify(states)} over ${global}`);
                    SURFACES.forEach((kind, i) => {
                        const [enabled, style] = states[i];
                        const custom_ = style === 'own';
                        const got = Lib.styleFor(config, kind);
                        for (const [key, name] of keys) {
                            const mine = Lib.camel(`${kind}-${key}`);
                            const want = custom_ && mine in own[kind] ? own[kind][mine] : key === 'background' ? global : CONFIG[name];
                            if (got[name] !== want)
                                assert.fail(`${kind} ${key} is ${got[name]}, expected ${want}, with ${JSON.stringify(states)} over ${global}`);
                        }
                        const glass = (custom_ ? custom : global) === 'glass';
                        if (Lib.shown(config, kind, got) !== (enabled && (kind !== 'titlebar' || glass)))
                            assert.fail(`${kind} shown is wrong with ${JSON.stringify(states)} over ${global}, custom ${custom}`);
                        checked++;
                    });
                }
            }
        }
    }
    assert.equal(checked, 8 * combinations * SURFACES.length);
});

test('camel converts setting keys to property names', () => {
    assert.equal(Lib.camel('highlight-radius'), 'highlightRadius');
    assert.equal(Lib.camel('menu-lens-width'), 'menuLensWidth');
    assert.equal(Lib.camel('gap'), 'gap');
});

test('menuPadding keeps square content inside a rounded corner', () => {
    for (const radius of [0, 6, 12, 25, 64]) {
        const pad = Lib.menuPadding(radius);
        assert.ok(pad >= radius * (1 - Math.SQRT1_2), `radius ${radius} pad ${pad}`);
    }
    assert.equal(Lib.menuPadding(0), 0);
    assert.equal(Lib.menuPadding(25), 13);
});

test('menuCss scopes every rule to the menu and only styles the glass in glass mode', () => {
    const options = { glass: true, radius: 25, shadow: 0.2, highlightColor: 'rgba(255,255,255,0.16)', glyphShadow: 0.4 };
    const css = Lib.menuCss('vitrin-abc', options);
    for (const selector of selectors(css))
        assert.match(selector.trim(), /^\.vitrin-menu\.vitrin-abc[ .]|^\.vitrin-menu\.vitrin-abc$/);
    assert.match(css, /^\.vitrin-menu\.vitrin-abc \{\n    border-radius: 25px;\n    box-shadow: 0 2px 12px rgba\(0, 0, 0, 0\.2\);/m);
    assert.match(css, /\.popup-menu-content \{\n    padding: 13px;/);
    assert.match(css, /\.vitrin-menu\.vitrin-abc\.vitrin-menu-glass \{\n    background-color: transparent;/);
    assert.match(css, /\.vitrin-menu-glass\.vitrin-light StLabel/);
    assert.match(css, /\.vitrin-menu-glass StScrollBar StButton#vhandle,\n[^{]*#hhandle \{\n    background-color: rgba\(255, 255, 255, 0\.35\);\n    border-radius: 999px;/);
    assert.match(css, /\.vitrin-menu-glass StScrollBar StButton#vhandle:hover,/);
    assert.match(css, /\.vitrin-menu-glass\.vitrin-light StScrollBar StButton#vhandle \{|\.vitrin-light StScrollBar StButton#vhandle,/);
    assert.match(css, /StBin#trough \{\n    background-color: transparent;/);
    const theme = Lib.menuCss('vitrin-abc', { ...options, glass: false });
    assert.match(theme, /border-radius: 25px/);
    assert.doesNotMatch(theme, /vitrin-menu-glass|background-color/);
    assert.equal(css.split('{').length, css.split('}').length);
});

test('isGlyphIcon treats XApp symbolic icons as glyphs', () => {
    assert.equal(Lib.isGlyphIcon(null, 'xsi-applications-accessories'), true);
    assert.equal(Lib.isGlyphIcon(null, '. GThemedIcon xsi-battery-level-70-charging xsi-battery'), true);
    assert.equal(Lib.isGlyphIcon(null, 'taxsi-app'), false);
});

const MONITOR = { x: 0, y: 0, width: 1920, height: 1080 };
const PANEL = { width: 1920, height: 66 };

test('slideEdge finds the bar edge facing the menu for every panel position', () => {
    assert.equal(Lib.slideEdge(1, MONITOR, PANEL, 10), 1024);
    assert.equal(Lib.slideEdge(0, MONITOR, PANEL, 10), 56);
    assert.equal(Lib.slideEdge(2, MONITOR, { width: 68, height: 1080 }, 10), 58);
    assert.equal(Lib.slideEdge(3, MONITOR, { width: 68, height: 1080 }, 10), 1862);
});

test('slideStart hides the whole menu behind the bar edge, from the panel side', () => {
    const rect = { x: 10, y: 400, width: 600, height: 614 };
    assert.equal(Lib.slideStart(1, rect, 1024), 624);
    assert.equal(Lib.slideStart(0, { ...rect, y: 66 }, 56), -624);
    assert.equal(Lib.slideStart(2, { ...rect, x: 68 }, 58), -610);
    assert.equal(Lib.slideStart(3, { ...rect, x: 1242 }, 1862), 620);
});

test('slideClip shows only the part of the menu that has left the bar', () => {
    const rect = { x: 10, y: 400, width: 600, height: 614 };
    assert.deepEqual(Lib.slideClip(1, rect, 1024, 624), [0, 0, 600, 0]);
    assert.deepEqual(Lib.slideClip(1, rect, 1024, 324), [0, 0, 600, 300]);
    assert.deepEqual(Lib.slideClip(1, rect, 1024, 0), [0, 0, 600, 614]);
    const top = { ...rect, y: 66 };
    assert.deepEqual(Lib.slideClip(0, top, 56, -624), [0, 614, 600, 0]);
    assert.deepEqual(Lib.slideClip(0, top, 56, -324), [0, 314, 600, 300]);
    assert.deepEqual(Lib.slideClip(0, top, 56, 0), [0, 0, 600, 614]);
    const left = { ...rect, x: 68 };
    assert.deepEqual(Lib.slideClip(2, left, 58, -610), [600, 0, 0, 614]);
    assert.deepEqual(Lib.slideClip(2, left, 58, 0), [0, 0, 600, 614]);
    const right = { ...rect, x: 1242 };
    assert.deepEqual(Lib.slideClip(3, right, 1862, 620), [0, 0, 0, 614]);
    assert.deepEqual(Lib.slideClip(3, right, 1862, 0), [0, 0, 600, 614]);
});

test('menuCss turns lock and log-out into glass but keeps the power button', () => {
    const css = Lib.menuCss('s', { glass: true, radius: 25, shadow: 0.2, highlightColor: 'rgba(255,255,255,0.16)', glyphShadow: 0.4 });
    assert.match(css, /\.appmenu-system-button-lock,\n[^{]*\.appmenu-system-button-logout \{\n    background-color: rgba\(255,255,255,0\.16\);/);
    assert.doesNotMatch(css, /\.appmenu-system-button-shutdown \{\n    background-color/);
    assert.match(css, /\.vitrin-light \.appmenu-system-button-shutdown \.vitrin-glyph \{\n    color: white;/);
});

test('menuCss skins sliders, calendar arrows and window previews for every pop-up', () => {
    const options = { glass: true, radius: 25, shadow: 0.2, highlightColor: 'rgba(255,255,255,0.16)', glyphShadow: 0.4,
                      assets: '/ext' };
    const css = Lib.menuCss('s', options);
    for (const selector of selectors(css))
        assert.match(selector.trim(), /^\.vitrin-menu\.s[ .]|^\.vitrin-menu\.s$/);
    assert.match(css, /\.vitrin-menu-glass \.popup-slider-menu-item,\n[^{]*\{\n    -slider-background-color: rgba\(255, 255, 255, 0\.25\);/);
    assert.match(css, /\.vitrin-light \.popup-slider-menu-item,\n[^{]*\{\n    -slider-background-color: rgba\(0, 0, 0, 0\.15\);/);
    assert.match(css, /\.vitrin-light \.calendar-change-month-back:hover,[^{]*\{\n    background-image: url\("\/ext\/arrow-left-dark\.svg"\);/);
    assert.match(css, /\.vitrin-light \.calendar-change-month-forward:rtl,[^{]*\{\n    background-image: url\("\/ext\/arrow-left-dark\.svg"\);/);
    assert.match(css, /\.vitrin-menu\.s \.grouped-window-list-thumbnail-menu \.item-box \{\n    border-radius: 12px;/);
    assert.match(css, /\.vitrin-menu-glass \.calendar,\n/);
    assert.match(css, /\.popup-menu-item:active,[^{]*\{\n    border-radius: 12px;/);
    assert.doesNotMatch(Lib.menuCss('s', { ...options, assets: null }), /arrow-left-dark/);
});

test('clampRect keeps a rectangle inside an inset area', () => {
    const area = { x: 0, y: 0, width: 1920, height: 1020 };
    assert.deepEqual(Lib.clampRect(0, 400, 600, 600, area, { x: 10, y: 10 }), [10, 400]);
    assert.deepEqual(Lib.clampRect(1500, 400, 600, 600, area, { x: 10, y: 10 }), [1310, 400]);
    assert.deepEqual(Lib.clampRect(300, -50, 600, 600, area, { x: 10, y: 10 }), [300, 10]);
    assert.deepEqual(Lib.clampRect(300, 400.6, 600, 600, area, { x: 10, y: 10 }), [300, 401]);
    assert.deepEqual(Lib.clampRect(0, 0, 3000, 3000, area, { x: 10, y: 10 }), [10, 10]);
});

const win = (id, x, y, width, height, extra = {}) =>
    ({ id, frame: { x, y, width, height }, title: 37, shown: true, settled: true, decorated: true, fullscreen: false, ...extra });
const plan = (windows, margin = 0) => Object.fromEntries(Lib.titlebarPlan(windows, margin).map(p => [p.id, p.backdrop]));

test('covered needs every pixel of the rectangle under the others', () => {
    const r = { x: 0, y: 0, width: 100, height: 40 };
    assert.equal(Lib.covered(r, []), false);
    assert.equal(Lib.covered(r, [{ x: 0, y: 0, width: 100, height: 40 }]), true);
    assert.equal(Lib.covered(r, [{ x: -10, y: -10, width: 200, height: 100 }]), true);
    assert.equal(Lib.covered(r, [{ x: 0, y: 0, width: 50, height: 40 }, { x: 50, y: 0, width: 50, height: 40 }]), true);
    assert.equal(Lib.covered(r, [{ x: 0, y: 0, width: 50, height: 40 }, { x: 51, y: 0, width: 50, height: 40 }]), false);
    assert.equal(Lib.covered(r, [{ x: 0, y: 0, width: 100, height: 39 }]), false);
    assert.equal(Lib.covered(r, [{ x: 20, y: 10, width: 10, height: 10 }]), false);
});

test('titlebarPlan gives every visible title bar glass that shows the windows below it', () => {
    const p = plan([win('a', 0, 0, 800, 600), win('b', 400, 300, 800, 600)]);
    assert.deepEqual(Object.keys(p), ['a', 'b']);
    assert.deepEqual(p.a, []);
    assert.deepEqual(p.b, ['a']);
});

test('titlebarPlan only puts lower windows near the title bar in its backdrop', () => {
    const windows = [win('far', 1500, 800, 300, 200), win('near', 0, 0, 500, 500), win('top', 100, 400, 600, 400)];
    assert.deepEqual(plan(windows).top, ['near']);
    assert.deepEqual(plan(windows, 0).top, ['near']);
    assert.deepEqual(plan([win('edge', 0, 0, 100, 395), windows[2]], 4).top, []);
    assert.deepEqual(plan([win('edge', 0, 0, 100, 397), windows[2]], 4).top, ['edge']);
});

test('titlebarPlan skips fullscreen windows, apps that draw their own title bar and bars of zero height', () => {
    const p = plan([win('fs', 0, 0, 1920, 1080, { fullscreen: true }), win('csd', 100, 100, 400, 300, { decorated: false }),
                    win('bare', 600, 100, 400, 300, { title: 0 })]);
    assert.deepEqual(p, {});
});

test('titlebarPlan culls every title bar under a fullscreen window on its monitor', () => {
    const windows = [win('a', 100, 100, 800, 600), win('b', 300, 200, 800, 600), win('fs', 0, 0, 1920, 1080, { fullscreen: true })];
    assert.deepEqual(plan(windows), {});
    assert.deepEqual(plan(windows.slice(0, 2)), { a: [], b: ['a'] });
});

test('titlebarPlan keeps title bars on another monitor when one monitor is fullscreen', () => {
    const p = plan([win('left', 100, 100, 800, 600), win('right', 2020, 100, 800, 600), win('fs', 1920, 0, 1920, 1080, { fullscreen: true })]);
    assert.deepEqual(p, { left: [] });
});

test('titlebarPlan culls a title bar hidden by a maximized window or by several windows together', () => {
    assert.deepEqual(plan([win('a', 100, 100, 800, 600), win('max', 0, 0, 1920, 1040, { title: 0 })]), {});
    const pair = [win('a', 100, 100, 800, 600), win('l', 0, 0, 500, 300), win('r', 500, 0, 600, 300)];
    assert.deepEqual(Object.keys(plan(pair)), ['l', 'r']);
    pair[2].frame.x = 501;
    assert.deepEqual(Object.keys(plan(pair)), ['a', 'l', 'r']);
});

test('titlebarPlan keeps a partly covered title bar and ignores hidden windows', () => {
    const p = plan([win('a', 100, 100, 800, 600), win('b', 0, 0, 500, 400)]);
    assert.deepEqual(Object.keys(p), ['a', 'b']);
    const hidden = plan([win('a', 100, 100, 800, 600), win('min', 0, 0, 1920, 1080, { shown: false }), win('c', 700, 80, 300, 300)]);
    assert.deepEqual(hidden, { a: [], c: ['a'] });
    assert.deepEqual(plan([win('a', 100, 100, 800, 600, { shown: false })]), {});
});

test('styleFor gives title bars the panel style until they are uncoupled', () => {
    const config = { ...CONFIG, titlebarStyle: 'inherit', titlebarBlur: 9, titlebarFrost: 0.6, titlebarLensWidth: 3, titlebarVibrancy: 0.8,
                     titlebarGlyphShadow: 0.9 };
    assert.deepEqual(Lib.styleFor(config, 'titlebar'), Lib.styleFor(config, 'panel'));
    const own = Lib.styleFor({ ...config, titlebarStyle: 'own' }, 'titlebar');
    assert.equal(own.blur, 9);
    assert.equal(own.frost, 0.6);
    assert.equal(own.lensWidth, 3);
    assert.equal(own.radius, 25);
    assert.equal(own.vibrancy, 0.8);
    assert.equal(own.glyphShadow, 0.9);
    assert.equal(own.shadow, 0.2);
});

test('styleFor gives every float the global style until it is uncoupled, with its own highlight color only for Alt-Tab', () => {
    for (const kind of Lib.FLOATS) {
        const config = { ...CONFIG, [`${kind}Style`]: 'inherit', [`${kind}Background`]: 'theme', [`${kind}Radius`]: 6, [`${kind}LensWidth`]: 12,
                         [`${kind}AdaptGlyphs`]: false, [`${kind}Frost`]: -0.3, [`${kind}HighlightColor`]: 'red' };
        assert.deepEqual(Lib.styleFor(config, kind), Lib.styleFor(config, 'panel'), kind);
        const own = Lib.styleFor({ ...config, [`${kind}Style`]: 'own' }, kind);
        assert.deepEqual([own.background, own.radius, own.lensWidth, own.adaptGlyphs, own.frost], ['theme', 6, 12, false, -0.3], kind);
        assert.equal(own.highlightColor, kind === 'alttab' ? 'red' : 'rgba(255,255,255,0.16)', kind);
        assert.equal(own.highlightRadius, 10, kind);
    }
});

const FLOAT_CSS = {
    tooltip: {
        selector: /^#Tooltip\.vitrin-tooltip\.vitrin-abc(\.vitrin-tooltip-glass(\.vitrin-light)?)?$/,
        glass: [/\.vitrin-tooltip-glass \{\n    background-color: transparent;[^}]*text-shadow: 0 1px 3px rgba\(0, 0, 0, 0\.4\);/,
                /\.vitrin-tooltip-glass\.vitrin-light \{\n    color: rgba\(20, 20, 22, 0\.9\);/],
    },
    notification: {
        selector: /^#notification\.vitrin-notification\.vitrin-abc(\.vitrin-notification-glass(\.vitrin-light)?( StLabel| \.vitrin-glyph)?)?$/,
        glass: [/\.vitrin-notification-glass \{\n    background-color: transparent;[^}]*border: none;/,
                /\.vitrin-light StLabel,\n[^{]*\.vitrin-light \.vitrin-glyph \{\n    color: rgba\(20, 20, 22, 0\.9\);/],
    },
    osd: {
        selector: /^\.media-keys-osd\.vitrin-osd\.vitrin-abc(\.vitrin-osd-glass(\.vitrin-light)?( StLabel| \.vitrin-glyph| \.level)?)?$/,
        glass: [/\.vitrin-osd-glass \{\n    background-color: transparent;[^}]*border: none;/,
                /\.vitrin-osd-glass \.level \{\n    -barlevel-background-color: rgba\(255, 255, 255, 0\.25\);/,
                /\.vitrin-light \.level \{\n    -barlevel-background-color: rgba\(0, 0, 0, 0\.15\);/],
    },
    alttab: {
        selector: /^\.switcher-list\.vitrin-alttab\.vitrin-abc(\.vitrin-alttab-glass(\.vitrin-light)?)?( \.item-box(:outlined|:selected)?| StLabel| \.vitrin-glyph)?$/,
        always: [/\.vitrin-abc \{\n    border-radius: 25px;\n    box-shadow: [^;]+;\n    padding: 13px;/, /\.vitrin-abc \.item-box \{\n    border-radius: 12px;/],
        glass: [/\.item-box:selected \{\n    background-color: rgba\(255,255,255,0\.16\);/],
    },
};

test('floatCss scopes every rule to its surface and only styles the glass in glass mode', () => {
    const options = { glass: true, radius: 25, shadow: 0.2, highlightColor: 'rgba(255,255,255,0.16)', glyphShadow: 0.4 };
    assert.deepEqual(Object.keys(FLOAT_CSS), Lib.FLOATS);
    for (const [kind, { selector, always = [], glass }] of Object.entries(FLOAT_CSS)) {
        const css = Lib.floatCss(kind, 'vitrin-abc', options), theme = Lib.floatCss(kind, 'vitrin-abc', { ...options, glass: false });
        selectors(css).forEach(found => assert.match(found, selector));
        glass.forEach(pattern => assert.match(css, pattern));
        for (const text of [css, theme]) {
            assert.match(text, /^[^{]+ \{\n    border-radius: 25px;\n    box-shadow: 0 2px 12px rgba\(0, 0, 0, 0\.2\);/, kind);
            always.forEach(pattern => assert.match(text, pattern));
            assert.equal(text.split('{').length, text.split('}').length, kind);
        }
        assert.doesNotMatch(theme, /-glass|background-color|border: none|barlevel/, kind);
    }
});

test('each surface setting matches its global setting in everything but its texts', () => {
    const schema = JSON.parse(fs.readFileSync(path.join(__dirname, '../../src/6.6/settings-schema.json'), 'utf8'));
    const shape = ({ description, tooltip, dependency, ...rest }) => rest;
    for (const [target, keys] of Object.entries(Lib.TARGETS))
        for (const key of keys)
            assert.deepEqual(shape(schema[`${target}-${key}`]), shape(schema[key]), `${target}-${key}`);
});

const SCHEMA = JSON.parse(fs.readFileSync(path.join(__dirname, '../../src/6.6/settings-schema.json'), 'utf8'));
const PRESETS = SCHEMA.preset.presets;

test('the settings window has three tabs, and the Surfaces tab shows one surface at a time, its glass only for its own Molten Quartz', () => {
    const layout = SCHEMA.layout;
    assert.deepEqual(layout.pages.map(page => layout[page].title), ['Style', 'Surfaces', 'Behavior']);
    const sections = layout['page-surfaces'].sections.map(name => layout[name]);
    assert.equal(sections[0].title, 'Apply style to');
    assert.deepEqual(sections[0].keys, Object.values(SCHEMA.surface.options).map(kind => `${kind}-enabled`));
    assert.deepEqual(sections[1].keys, ['surface']);
    for (const kind of Object.values(SCHEMA.surface.options)) {
        const shown = sections.filter(section => section.dependency === `surface=${kind}`).flatMap(section => section.keys);
        assert.ok(shown.length, kind);
        if (kind === 'panel')
            continue;
        assert.equal(shown[0], `${kind}-style`);
        assert.equal(SCHEMA[`${kind}-style`].description, 'Style');
        assert.deepEqual(SCHEMA[`${kind}-style`].options, { Inherit: 'inherit', Custom: 'own' });
        assert.deepEqual(shown.filter(key => key.startsWith(`${kind}-`) && key !== `${kind}-style` && !SCHEMA[key].file).sort(),
                         Lib.TARGETS[kind].map(key => `${kind}-${key}`).sort(), kind);
        const own = ['background', 'radius'];
        for (const key of Lib.TARGETS[kind])
            assert.equal(SCHEMA[`${kind}-${key}`].dependency, own.includes(key) ? `${kind}-style=own` : `${kind}-background=glass`,
                         `${kind}-${key}`);
    }
    const all = layout.pages.flatMap(page => layout[page].sections.flatMap(name => layout[name].keys));
    assert.equal(new Set(all).size, all.length);
    assert.ok(!('restore-defaults' in SCHEMA));
});

test('every global style setting a surface can use can also be customized for it', () => {
    const unused = { menu: ['highlight-radius'], titlebar: ['radius', 'adapt-glyphs', 'shadow', 'highlight-radius', 'highlight-color'] };
    for (const kind of Lib.FLOATS)
        unused[kind] = ['highlight-radius', ...(kind === 'alttab' ? [] : ['highlight-color'])];
    for (const [target, keys] of Object.entries(Lib.TARGETS))
        assert.deepEqual([...keys].sort(), Lib.STYLE_KEYS.filter(key => !unused[target].includes(key)).sort(), target);
});

test('the old follow settings stay hidden in the schema, so a newer Vitrin can still read them once to set the style', () => {
    const shown = new Set(SCHEMA.layout.pages.flatMap(page => SCHEMA.layout[page].sections.flatMap(name => SCHEMA.layout[name].keys)));
    for (const target of Object.keys(Lib.TARGETS)) {
        assert.deepEqual(SCHEMA[`${target}-follow`], { type: 'generic', default: true }, target);
        assert.ok(!shown.has(`${target}-follow`), target);
    }
});

test('no drop-down uses the value custom, which the settings window removes from every list', () => {
    for (const [key, item] of Object.entries(SCHEMA))
        assert.ok(!Object.values(item.options ?? {}).includes('custom'), key);
    const values = Object.values(SCHEMA.preset.options);
    assert.deepEqual(values, [...Object.keys(PRESETS), 'manual']);
    assert.ok(SCHEMA.preset.default in PRESETS);
});

test('the default preset, Morion, is the schema defaults, so the default can never drift from it', () => {
    assert.equal(SCHEMA.preset.default, 'morion');
    for (const [key, value] of Object.entries(PRESETS.morion))
        assert.deepEqual(value, SCHEMA[key].default, key);
});

test('every preset sets the same keys, each within its slider range and on its step', () => {
    const keys = Object.keys(PRESETS.morion);
    for (const [name, values] of Object.entries(PRESETS)) {
        assert.deepEqual(Object.keys(values), keys, name);
        for (const [key, value] of Object.entries(values)) {
            const { type, min, max, step, options } = SCHEMA[key];
            assert.equal(typeof value, typeof SCHEMA[key].default, `${name} ${key}`);
            if (min !== undefined) {
                assert.ok(value >= min && value <= max, `${name} ${key} ${value} outside ${min}..${max}`);
                const steps = (value - min) / step;
                assert.ok(Math.abs(steps - Math.round(steps)) < 1e-6, `${name} ${key} ${value} is off the ${step} step`);
            }
            if (type === 'combobox')
                assert.ok(Object.values(options).includes(value), `${name} ${key}`);
        }
    }
});

test('presets keep the values they were tuned to', () => {
    assert.deepEqual([PRESETS.morion.refraction, PRESETS.morion.fringe], [1.7, 0.05]);
    assert.equal(PRESETS.diamond.frost, 0.15);
    assert.deepEqual([PRESETS.onyx['highlight-color'], PRESETS['fire-opal']['highlight-color']], ['rgba(196,170,255,0.24)', 'rgba(150,232,240,0.26)']);
    assert.equal(PRESETS.diamond.refraction + PRESETS.diamond.blur + PRESETS.diamond.fringe, 0);
    assert.equal(PRESETS['fire-opal'].frost, 0);
    assert.ok(PRESETS['fire-opal'].refraction > 2 && PRESETS['fire-opal'].fringe > 0.8);
});

test('matchPreset names the preset whose values are all there, and calls anything else manual', () => {
    for (const [name, values] of Object.entries(PRESETS))
        assert.equal(Lib.matchPreset(values, PRESETS), name);
    const onyx = PRESETS.onyx;
    for (const key of Object.keys(onyx)) {
        const changed = { ...onyx, [key]: typeof onyx[key] === 'number' ? onyx[key] + 0.05 : typeof onyx[key] === 'boolean' ? !onyx[key] : 'theme' };
        assert.equal(Lib.matchPreset(changed, PRESETS), 'manual', key);
    }
    assert.equal(Lib.matchPreset({}, PRESETS), 'manual');
});

test('matchPreset ignores slider rounding noise and the way a color is written', () => {
    const noisy = { ...PRESETS.howlite, frost: PRESETS.howlite.frost + 1e-12, blur: PRESETS.howlite.blur + 1e-12, 'highlight-color': 'rgba(255, 196, 170, 0.3)' };
    assert.equal(Lib.matchPreset(noisy, PRESETS), 'howlite');
    for (const color of ['rgb(255,255,255)', 'rgba(255,255,255,0.17)', 'rgba(254,255,255,0.16)'])
        assert.equal(Lib.matchPreset({ ...PRESETS.diamond, 'highlight-color': color }, PRESETS), 'manual', color);
});

test('lensLimit is three quarters of the title bar in logical pixels, rounded up', () => {
    assert.equal(Lib.lensLimit(37, 1), 28);
    assert.equal(Lib.lensLimit(74, 2), 28);
    assert.equal(Lib.lensLimit(64, 2), 24);
    assert.equal(Lib.lensLimit(24, 1), 18);
    assert.equal(Lib.lensLimit(1, 2), 1);
});

test('titlebarPlan lets a window that is still animating hide nothing below it', () => {
    const below = win('a', 100, 100, 800, 600);
    assert.deepEqual(plan([below, win('fs', 0, 0, 1920, 1080, { fullscreen: true, settled: false })]), { a: [] });
    assert.deepEqual(plan([below, win('max', 0, 0, 1920, 1040, { title: 0, settled: false })]), { a: [] });
    assert.deepEqual(plan([below, win('fs', 0, 0, 1920, 1080, { fullscreen: true, settled: true })]), {});
});

test('inputZones keeps the bar across the panel and only an edge strip beside it', () => {
    const bar = Lib.barBox(false, 1920, 60, 10, 500, 1);
    assert.deepEqual(Lib.inputZones(1, 1920, 60, bar, 1), [
        { x: 500, y: 0, width: 920, height: 60 },
        { x: 0, y: 59, width: 1920, height: 1 },
    ]);
    assert.deepEqual(Lib.inputZones(0, 1920, 60, bar, 2)[1], { x: 0, y: 0, width: 1920, height: 2 });
    assert.deepEqual(Lib.inputZones(1, 1920, 60, bar, 0), [{ x: 500, y: 0, width: 920, height: 60 }]);
});

test('inputZones turns with vertical panels', () => {
    const bar = Lib.barBox(true, 60, 1080, 10, 300, 1);
    assert.deepEqual(Lib.inputZones(2, 60, 1080, bar, 1), [
        { x: 0, y: 300, width: 60, height: 480 },
        { x: 0, y: 0, width: 1, height: 1080 },
    ]);
    assert.deepEqual(Lib.inputZones(3, 60, 1080, bar, 1)[1], { x: 59, y: 0, width: 1, height: 1080 });
});

test('inputZones covers the whole panel when there are no side margins', () => {
    const bar = Lib.barBox(false, 1920, 60, 10, 0, 1);
    assert.deepEqual(Lib.inputZones(1, 1920, 60, bar, 1)[0], { x: 0, y: 0, width: 1920, height: 60 });
});
