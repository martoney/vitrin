---
title: Tips
nav_order: 3
---

# Tips
{: .no_toc }

1. TOC
{:toc}

## Readability

Text on glass is only as readable as the contrast between it and what shows through. Vitrin offers three tools for that: tinting the glass with **Frost**, calming the backdrop with **Blur** and **Vibrancy**, and switching text dark with **Adapt icons and text**. Start from the situation closest to yours.

### Bright or white wallpapers

- **Keep light text:** leave Frost negative. The default −0.5 halves the backdrop's brightness; go to −0.6 or −0.7 if text still feels faint over white windows.
- **Prefer dark text on light glass:** set Frost to about 0.2 and turn on **Adapt icons and text to the background**. Text and symbolic icons turn dark wherever the backdrop is bright.

### Busy or colorful wallpapers

- Raise **Blur** to 2–4 so detail behind the text dissolves.
- Lower **Vibrancy** to about 0.8 so strong colors don't compete with the icons.
- Keep **Icon and text shadows** at 0.4 or above.

### Dark wallpapers

The theme's light text is readable as is. For a frosted look instead of a smoked one, set Frost to around 0.1–0.2; above that, consider turning on adaptive icons.

### Maximum contrast

Set **Background** on the Style tab to **Theme color**. The panel and pop-ups keep the floating, rounded shape with your theme's solid colors.

### Pop-up menus

Pop-ups sit over windows more often than the panel does, so they may need different settings. On the Surfaces tab, pick **Pop-up menus**, set **Look** to **Own Molten Quartz** and give them, for example, a darker Frost or more Blur. With **Adapt icons and text** on, each pop-up checks the backdrop once when it opens.

## Looks to try

| Look | Settings |
|---|---|
| Subtle glass | Edge refraction 0.5, Color fringing 0, Rim highlight 0.2 |
| Strong lens | Edge refraction 2.5, Lens width 60, Color fringing 0.6 |
| Clear glass | Frost 0, Blur 0, Vibrancy 1 |
| Frosted glass | Frost 0.3, Blur 6, adaptive icons on |
| Classic panel | Gap 0, Side margins 0, Corner radius 0, Theme color background |

## Performance

The glass is redrawn only when something behind it changes, and Vitrin keeps that work small: hidden pop-ups hold no glass, and an auto-hidden panel stops redrawing its glass while it is out of sight. If your graphics hardware is modest:

- **Blur 0** switches the blur off entirely, which saves most of the glass's cost.
- **Glass title bars** cost the most: every visible title bar redraws when a window behind it changes. They are off by default; if the desktop stutters with them on, lower **Blur** for title bars (on the Surfaces tab, pick **Title bars** and set **Look** to **Own Molten Quartz**) or turn them off. Fullscreen and fully covered windows never cost anything.
- **Theme color background** draws no glass at all, the lightest option.
- **Adapt icons and text** samples the screen behind the panel once a second, and more often while you drag a window. Leave it off, the default, if you don't need it.

## Maximized windows

A floating panel still reserves its space, so maximized windows stop above it. To let windows reach the screen edge with the panel floating over them, set the panel to **Auto-hide** or **Intelligently hide** in Cinnamon's panel settings. With intelligent hide, **Hide instantly when a window touches the panel** on the Behavior tab makes the panel get out of the way at once.

## Known limits

- Vitrin supports Cinnamon 6.6 and 6.8.
- Desklets don't show through the glass.
- Tray icon menus are drawn by the applications themselves, so Vitrin can't style them.
- Title bar culling treats every window as opaque. A translucent terminal that fully covers another window's title bar shows that bar in the theme's own color, not as glass.
- Other extensions that restyle pop-up menus, such as blur extensions, may stack their effect on Vitrin's glass. Use only one of them for menus.
- In the settings window, switching tabs after scrolling far down the Style tab can show a blank page. Scroll up to see the tab. This comes from Cinnamon's settings window.

## Troubleshooting

- **Something looks wrong after experimenting:** pick **Morion** in **Preset** on the Style tab, and set each surface's **Look** back to **Style tab** on the Surfaces tab.
- **The panel or menus look broken:** disable and re-enable Vitrin in **System Settings → Extensions**. Disabling restores your theme's look exactly.
- **Reporting a problem:** open an issue on [GitHub](https://github.com/martoney/vitrin/issues) with your Cinnamon version, your theme, a screenshot, and any lines that mention `vitrin` in `~/.xsession-errors`.
