function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
}

function barPadding(vertical, gap, side, inset) {
    const across = gap + inset, along = side + inset;
    return vertical
        ? { top: along, right: across, bottom: along, left: across }
        : { top: across, right: along, bottom: across, left: along };
}

function extraThickness(gap, inset, scale) {
    return 2 * (gap + inset) * scale;
}

function barBox(vertical, width, height, gap, side, scale) {
    const across = gap * scale, along = side * scale;
    const [ix, iy] = vertical ? [across, along] : [along, across];
    return { x1: ix, y1: iy, x2: width - ix, y2: height - iy };
}

function inputZones(position, width, height, bar, edge) {
    const zones = [position >= 2 ? { x: 0, y: bar.y1, width, height: bar.y2 - bar.y1 } : { x: bar.x1, y: 0, width: bar.x2 - bar.x1, height }];
    if (edge > 0)
        zones.push([
            { x: 0, y: 0, width, height: edge },
            { x: 0, y: height - edge, width, height: edge },
            { x: 0, y: 0, width: edge, height },
            { x: width - edge, y: 0, width: edge, height },
        ][position]);
    return zones;
}

function clampToContent(x, y, box, pad) {
    return [
        clamp(x, box.x + pad.left + 1, box.x + box.width - pad.right - 2),
        clamp(y, box.y + pad.top + 1, box.y + box.height - pad.bottom - 2),
    ];
}

function dodge(state, { shouldShow, mouseEntered, now, hideDelay }) {
    const leftAt = state.mouse && !mouseEntered ? now : state.leftAt;
    return { mouse: mouseEntered, leftAt, hideNow: !shouldShow && now - leftAt >= hideDelay };
}

function luminance(c) {
    return (0.2126 * c.red + 0.7152 * c.green + 0.0722 * c.blue) / 255;
}

function isLight(wasLight, lum) {
    return wasLight ? lum > 0.5 : lum > 0.6;
}

function sampleBands(vertical, panel, gap, inset, scale) {
    const depth = Math.max(Math.round(inset * scale) - 1, 0);
    const start = vertical ? panel.x : panel.y;
    const size = vertical ? panel.width : panel.height;
    return [Math.floor(start + gap * scale + depth), Math.floor(start + size - gap * scale - 1 - depth)];
}

function samplePoints(vertical, region, bands, count) {
    const start = vertical ? region.y : region.x;
    const size = vertical ? region.height : region.width;
    const points = [];
    for (let i = 0; i < count; i++) {
        const along = Math.floor(start + (i + 0.5) * size / count);
        for (const band of bands)
            points.push(vertical ? [band, along] : [along, band]);
    }
    return points;
}

function outside(points, rect) {
    return points.filter(([x, y]) => x < rect.x || x >= rect.x + rect.width || y < rect.y || y >= rect.y + rect.height);
}

const HIGHLIGHT_STATES = [
    '.applet-box:hover', '.applet-box:checked', '.applet-cornerbar-box:hover',
    '.grouped-window-list-item-box:hover', '.grouped-window-list-item-box:focus',
    '.window-list-item-box:hover', '.window-list-item-box:groupFocus', '.window-list-item-box:focus',
    '.window-list-item-box:checked', '.window-list-item-box:active', '.window-list-item-box:running',
];

const ATTENTION_STATES = ['.grouped-window-list-item-demands-attention', '.window-list-item-demands-attention'];
const MENU_STATES = ['.applet-box.menu-cinnamon-org-applet:hover', '.applet-box.menu-cinnamon-org-applet:checked'];

const GLYPHS = ['StLabel', '.vitrin-glyph'];

function isGlyphIcon(styleClass, iconName) {
    const name = String(iconName ?? '');
    return (styleClass ?? '').split(' ').includes('system-status-icon') || name.includes('-symbolic') || /(^|\s)xsi-/.test(name);
}
const DARK_GLYPH = 'rgba(20, 20, 22, 0.9)';

function glyphShadow(tone, alpha) {
    const shadow = alpha > 0 ? `0 1px 3px rgba(${tone}, ${tone}, ${tone}, ${alpha})` : 'none';
    return [`text-shadow: ${shadow}`, `icon-shadow: ${shadow}`];
}

function highlightCss(scope, { radius, color, roundMenu, attention, shadow = 0 }) {
    const panel = `#panel.${scope}`;
    const select = (prefix, states) => states.map(state => `${prefix} ${state}`).join(',\n');
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(select(panel, HIGHLIGHT_STATES.concat(ATTENTION_STATES)), [`border-radius: ${radius}px`]);
    if (roundMenu)
        css += rule(select(panel, MENU_STATES), ['border-radius: 999px']);
    css += rule(select(`${panel}.vitrin-glass`, HIGHLIGHT_STATES),
        [`background-color: ${color}`, 'background-image: none', 'border-image: none', 'box-shadow: none']);
    if (attention)
        css += rule(select(panel, ATTENTION_STATES), ['background-gradient-direction: none', `background-color: ${attention}`]);
    css += rule(select(panel, ['.applet-cornerbar', '.applet-cornerbar-box:hover > .applet-cornerbar']),
        ['background-color: transparent', 'border-color: transparent']);
    css += rule(select(panel, ['.applet-cornerbar-box:hover']), [`background-color: ${color}`]);
    css += rule(select(`${panel}.vitrin-glass`, GLYPHS), glyphShadow(0, shadow));
    css += rule(select(`${panel}.vitrin-glass .vitrin-light`, GLYPHS), [`color: ${DARK_GLYPH}`, ...glyphShadow(255, shadow)]);
    return css;
}

const MENU_STATES_INNER = [
    '.appmenu-category-button:hover', '.appmenu-category-button-selected', '.appmenu-application-button-selected',
    '.appmenu-sidebar-button:hover', '.menu-favorites-button:hover', '.menu-category-button:hover',
    '.menu-category-button-selected', '.menu-application-button-selected', '.popup-menu-item:active',
    '.item-box:outlined', '.item-box:selected',
    '.calendar-day-base:hover', '.calendar-not-today:selected', '.calendar-event-button:hover',
    '.calendar-events-no-events-button:hover', '.calendar-today-home-button-enabled:hover',
    '.sound-button', '.sound-button:hover', '.sound-button:focus', '.sound-button:active',
    '.sound-player > StBoxLayout:first-child StButton:small:hover', '.sound-player > StBoxLayout:first-child StButton:small:active',
];
const MENU_SHAPES = ['.calendar-today', '.calendar-not-today', '.calendar-day-base', '.sound-player-overlay StButton'];
const MENU_PANES = ['.appmenu-sidebar', '.menu-favorites-box', '.popup-sub-menu', '.calendar', '.calendar-events-main-box',
    '.grouped-window-list-thumbnail-menu'];
const ARROWS = [['.calendar-change-month-back', 'left'], ['.calendar-change-month-forward', 'right']];

function menuPadding(radius) {
    return Math.ceil(radius / 2);
}

function menuCss(scope, { glass, radius, shadow, highlightColor, glyphShadow: glyph, assets }) {
    const menu = `.vitrin-menu.${scope}`;
    const inner = radius - menuPadding(radius);
    const select = (prefix, states) => states.map(state => `${prefix} ${state}`).join(',\n');
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(menu, [`border-radius: ${radius}px`, `box-shadow: 0 2px 12px rgba(0, 0, 0, ${shadow})`]);
    css += rule(`${menu} .popup-menu-content`, [`padding: ${menuPadding(radius)}px`]);
    css += rule(select(menu, MENU_STATES_INNER.concat(MENU_SHAPES, ['#appmenu-search-entry', '.appmenu-sidebar', '.calendar'])),
        [`border-radius: ${inner}px`]);
    css += rule(`${menu} .grouped-window-list-thumbnail-menu`, [`border-radius: ${radius}px`, `padding: ${menuPadding(radius)}px`]);
    css += rule(`${menu} .grouped-window-list-thumbnail-menu .item-box`, [`border-radius: ${inner}px`]);
    if (!glass)
        return css;
    const glassMenu = `${menu}.vitrin-menu-glass`;
    const light = `${glassMenu}.vitrin-light`;
    css += rule(glassMenu, ['background-color: transparent', 'background-image: none', 'background-gradient-direction: none',
                            'border-image: none']);
    css += rule(select(glassMenu, MENU_PANES), ['background-color: transparent', 'border-color: transparent', 'box-shadow: none']);
    css += rule(select(glassMenu, ['.sound-player-overlay']), ['border-color: transparent']);
    css += rule(`${glassMenu} #notification`, [`background-color: ${highlightColor}`, 'border-image: none', 'box-shadow: none',
                                               `border-radius: ${inner}px`]);
    for (const [tone, track, fill] of [[glassMenu, 'rgba(255, 255, 255, 0.25)', 'rgba(255, 255, 255, 0.9)'],
                                       [light, 'rgba(0, 0, 0, 0.15)', 'rgba(20, 20, 22, 0.75)']]) {
        css += rule(select(tone, ['.popup-slider-menu-item', '.slider']), [
            `-slider-background-color: ${track}`, `-slider-active-background-color: ${fill}`, '-slider-border-color: transparent',
            '-slider-active-border-color: transparent', `color: ${tone === light ? DARK_GLYPH : 'white'}`]);
    }
    if (assets) {
        for (const [selector, side] of ARROWS) {
            const mirrored = side === 'left' ? 'right' : 'left';
            css += rule(select(light, ['', ':hover', ':focus', ':active'].map(state => selector + state)),
                [`background-image: url("${assets}/arrow-${side}-dark.svg")`]);
            css += rule(select(light, ['', ':hover', ':focus', ':active'].map(state => `${selector}:rtl${state}`)),
                [`background-image: url("${assets}/arrow-${mirrored}-dark.svg")`]);
        }
    }
    css += rule(select(glassMenu, MENU_STATES_INNER), [`background-color: ${highlightColor}`, 'background-image: none',
                                                         'border-color: transparent', 'box-shadow: none']);
    css += rule(`${glassMenu} #appmenu-search-entry`, [`background-color: ${highlightColor}`, 'border-color: transparent', 'box-shadow: none']);
    const handle = state => ['vhandle', 'hhandle'].map(name => `${glassMenu}${state.light} StScrollBar StButton#${name}${state.pseudo}`).join(',\n');
    for (const [tone, alphas] of [['255, 255, 255', [0.35, 0.5, 0.65]], ['0, 0, 0', [0.25, 0.35, 0.45]]]) {
        const light = tone === '0, 0, 0' ? '.vitrin-light' : '';
        ['', ':hover', ':active'].forEach((pseudo, i) =>
            css += rule(handle({ light, pseudo }), [`background-color: rgba(${tone}, ${alphas[i]})`, 'border-radius: 999px']));
    }
    css += rule(`${glassMenu} StScrollBar StBin#trough`, ['background-color: transparent']);
    css += rule(`${glassMenu} .popup-separator-menu-item`, ['-gradient-start: rgba(255, 255, 255, 0)', '-gradient-end: rgba(255, 255, 255, 0.2)']);
    css += rule(`${glassMenu}.vitrin-light .popup-separator-menu-item`, ['-gradient-start: rgba(0, 0, 0, 0)', '-gradient-end: rgba(0, 0, 0, 0.18)']);
    css += rule(select(glassMenu, ['.appmenu-system-button-lock', '.appmenu-system-button-logout']),
        [`background-color: ${highlightColor}`, 'border-color: transparent']);
    css += rule(select(glassMenu, [...GLYPHS, 'StButton']), glyphShadow(0, glyph));
    css += rule(select(light, [...GLYPHS, 'StButton']), [`color: ${DARK_GLYPH}`, ...glyphShadow(255, glyph)]);
    css += rule(select(light, ['.calendar-other-month-day', '.calendar-week-number']), ['color: rgba(20, 20, 22, 0.4)']);
    css += rule(`${light} .appmenu-system-button-shutdown .vitrin-glyph`, ['color: white', 'icon-shadow: none']);
    return css;
}

function tooltipCss(scope, { glass, radius, shadow, glyphShadow: glyph }) {
    const tip = `#Tooltip.vitrin-tooltip.${scope}`;
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(tip, [`border-radius: ${radius}px`, `box-shadow: 0 2px 12px rgba(0, 0, 0, ${shadow})`]);
    if (!glass)
        return css;
    css += rule(`${tip}.vitrin-tooltip-glass`, ['background-color: transparent', 'background-image: none',
                                                'background-gradient-direction: none', 'border-image: none', ...glyphShadow(0, glyph)]);
    css += rule(`${tip}.vitrin-tooltip-glass.vitrin-light`, [`color: ${DARK_GLYPH}`, ...glyphShadow(255, glyph)]);
    return css;
}

function notificationCss(scope, { glass, radius, shadow, glyphShadow: glyph }) {
    const note = `#notification.vitrin-notification.${scope}`;
    const select = (prefix, states) => states.map(state => `${prefix} ${state}`).join(',\n');
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(note, [`border-radius: ${radius}px`, `box-shadow: 0 2px 12px rgba(0, 0, 0, ${shadow})`]);
    if (!glass)
        return css;
    const glassNote = `${note}.vitrin-notification-glass`;
    css += rule(glassNote, ['background-color: transparent', 'background-image: none', 'background-gradient-direction: none',
                            'border-image: none', 'border: none']);
    css += rule(select(glassNote, GLYPHS), glyphShadow(0, glyph));
    css += rule(select(`${glassNote}.vitrin-light`, GLYPHS), [`color: ${DARK_GLYPH}`, ...glyphShadow(255, glyph)]);
    return css;
}

function osdCss(scope, { glass, radius, shadow, glyphShadow: glyph }) {
    const osd = `.media-keys-osd.vitrin-osd.${scope}`;
    const select = (prefix, states) => states.map(state => `${prefix} ${state}`).join(',\n');
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(osd, [`border-radius: ${radius}px`, `box-shadow: 0 2px 12px rgba(0, 0, 0, ${shadow})`]);
    if (!glass)
        return css;
    const glassOsd = `${osd}.vitrin-osd-glass`;
    const light = `${glassOsd}.vitrin-light`;
    css += rule(glassOsd, ['background-color: transparent', 'background-image: none', 'background-gradient-direction: none',
                           'border-image: none', 'border: none']);
    css += rule(`${glassOsd} .level`, ['-barlevel-background-color: rgba(255, 255, 255, 0.25)', '-barlevel-active-background-color: rgba(255, 255, 255, 0.9)']);
    css += rule(`${light} .level`, ['-barlevel-background-color: rgba(0, 0, 0, 0.15)', '-barlevel-active-background-color: rgba(20, 20, 22, 0.75)']);
    css += rule(select(glassOsd, GLYPHS), glyphShadow(0, glyph));
    css += rule(select(light, GLYPHS), [`color: ${DARK_GLYPH}`, ...glyphShadow(255, glyph)]);
    return css;
}

function alttabCss(scope, { glass, radius, shadow, highlightColor, glyphShadow: glyph }) {
    const list = `.switcher-list.vitrin-alttab.${scope}`;
    const select = (prefix, states) => states.map(state => `${prefix} ${state}`).join(',\n');
    const rule = (selector, lines) => `${selector} {\n${lines.map(line => `    ${line};\n`).join('')}}\n\n`;
    let css = rule(list, [`border-radius: ${radius}px`, `box-shadow: 0 2px 12px rgba(0, 0, 0, ${shadow})`, `padding: ${menuPadding(radius)}px`]);
    css += rule(`${list} .item-box`, [`border-radius: ${radius - menuPadding(radius)}px`]);
    if (!glass)
        return css;
    const glassList = `${list}.vitrin-alttab-glass`;
    css += rule(glassList, ['background-color: transparent', 'background-image: none', 'background-gradient-direction: none',
                            'border-image: none', 'border: none']);
    css += rule(select(glassList, ['.item-box:outlined', '.item-box:selected']),
        [`background-color: ${highlightColor}`, 'background-image: none', 'border-color: transparent', 'box-shadow: none']);
    css += rule(select(glassList, GLYPHS), glyphShadow(0, glyph));
    css += rule(select(`${glassList}.vitrin-light`, GLYPHS), [`color: ${DARK_GLYPH}`, ...glyphShadow(255, glyph)]);
    return css;
}

function clampRect(x, y, width, height, area, inset) {
    return [
        Math.round(clamp(x, area.x + inset.x, Math.max(area.x + inset.x, area.x + area.width - inset.x - width))),
        Math.round(clamp(y, area.y + inset.y, Math.max(area.y + inset.y, area.y + area.height - inset.y - height))),
    ];
}

function slideEdge(position, monitor, panel, gap) {
    return [
        monitor.y + panel.height - gap,
        monitor.y + monitor.height - panel.height + gap,
        monitor.x + panel.width - gap,
        monitor.x + monitor.width - panel.width + gap,
    ][position];
}

function slideStart(position, rect, edge) {
    return [edge - (rect.y + rect.height), edge - rect.y, edge - (rect.x + rect.width), edge - rect.x][position];
}

function slideClip(position, rect, edge, offset) {
    const { width, height } = rect;
    const along = (start, size) => Math.min(Math.max(edge - start - offset, 0), size);
    switch (position) {
    case 0: {
        const top = along(rect.y, height);
        return [0, top, width, height - top];
    }
    case 1:
        return [0, 0, width, along(rect.y, height)];
    case 2: {
        const left = along(rect.x, width);
        return [left, 0, width - left, height];
    }
    default:
        return [0, 0, along(rect.x, width), height];
    }
}

function intersects(a, b) {
    return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

function subtract(a, b) {
    if (!intersects(a, b))
        return [a];
    const top = Math.max(a.y, b.y), bottom = Math.min(a.y + a.height, b.y + b.height);
    return [
        { x: a.x, y: a.y, width: a.width, height: top - a.y },
        { x: a.x, y: bottom, width: a.width, height: a.y + a.height - bottom },
        { x: a.x, y: top, width: b.x - a.x, height: bottom - top },
        { x: b.x + b.width, y: top, width: a.x + a.width - b.x - b.width, height: bottom - top },
    ].filter(r => r.width > 0 && r.height > 0);
}

function covered(rect, rects) {
    let left = [rect];
    for (const r of rects)
        left = left.flatMap(part => subtract(part, r));
    return left.length === 0;
}

function grow(rect, margin) {
    return { x: rect.x - margin, y: rect.y - margin, width: rect.width + 2 * margin, height: rect.height + 2 * margin };
}

function titlebarPlan(windows, margin) {
    const shown = windows.filter(w => w.shown);
    return shown.filter(w => w.decorated && !w.fullscreen && w.title > 0).flatMap(w => {
        const i = shown.indexOf(w);
        const bar = { x: w.frame.x, y: w.frame.y, width: w.frame.width, height: w.title };
        if (covered(bar, shown.slice(i + 1).filter(o => o.settled).map(o => o.frame)))
            return [];
        const reach = grow(bar, margin);
        return [{ id: w.id, bar, backdrop: shown.slice(0, i).filter(o => intersects(o.frame, reach)).map(o => o.id) }];
    });
}

function lensLimit(barHeight, scale) {
    return Math.max(1, Math.ceil(barHeight * 0.75 / scale));
}

var STYLE_KEYS = ['background', 'radius', 'blur', 'refraction', 'lens-width', 'fringe', 'highlight', 'frost', 'vibrancy',
    'shadow', 'adapt-glyphs', 'glyph-shadow', 'highlight-radius', 'highlight-color'];
var MENU_STYLE_KEYS = STYLE_KEYS.filter(key => key !== 'highlight-radius');
var TITLEBAR_STYLE_KEYS = ['blur', 'refraction', 'lens-width', 'fringe', 'highlight', 'frost', 'vibrancy'];
var TOOLTIP_STYLE_KEYS = MENU_STYLE_KEYS.filter(key => key !== 'highlight-color');
var NOTIFICATION_STYLE_KEYS = TOOLTIP_STYLE_KEYS;
var OSD_STYLE_KEYS = TOOLTIP_STYLE_KEYS;
var ALTTAB_STYLE_KEYS = MENU_STYLE_KEYS;

function camel(key) {
    return key.replace(/-./g, m => m[1].toUpperCase());
}

function styleFor(config, target) {
    const keys = { menu: MENU_STYLE_KEYS, titlebar: TITLEBAR_STYLE_KEYS, tooltip: TOOLTIP_STYLE_KEYS, notification: NOTIFICATION_STYLE_KEYS,
                   osd: OSD_STYLE_KEYS, alttab: ALTTAB_STYLE_KEYS };
    const own = config[`${target}Follow`] === false ? keys[target] : [];
    return Object.fromEntries(STYLE_KEYS.map(key => [camel(key), config[camel(own.includes(key) ? `${target}-${key}` : key)]]));
}

function glassUniforms(width, height, inset, style, scale) {
    return {
        width, height, scale,
        inset_x: inset.x,
        inset_y: inset.y,
        radius: style.radius * scale,
        bezel: style.lensWidth,
        lens: style.refraction,
        fringe: style.fringe,
        saturation: style.vibrancy,
        frost: style.frost,
        rim: style.highlight,
        shadow: style.shadow,
    };
}
