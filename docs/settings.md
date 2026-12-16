---
title: Settings
nav_order: 2
---

# Settings
{: .no_toc }

Open **System Settings → Extensions**, select Vitrin and click the settings button. Every change applies immediately, so you can watch the panel while you adjust it.

1. TOC
{:toc}

## Style tab

The global style. Panels always use it; every other surface uses it while its **Follow global style settings** switch is on.

### Preset

| Setting | Default |
|---|---|
| Preset | Morion |

**Preset** picks a starting point for everything else on this tab: the background, all the Molten Quartz values and the highlight color. Picking a preset always replaces those values. Shape settings, such as the corner radius and the gaps, belong to the Panel tab and stay as they are.

| Preset | Look |
|---|---|
| Morion | The default: smoky, darkened glass with clear edge lensing and a hint of color fringing. |
| Onyx | The darkest and most readable: deep tint, a soft blur and gentle lensing. Good over busy wallpapers. |
| Howlite | Frosted, whitened and strongly blurred, with subtle lensing and dark text. |
| Diamond | Clear and transparent, with no blur, no lensing and no fringing. Only a thin rim and a soft shadow mark its edges. |
| Fire Opal | Frost 0, strong lensing and strong chromatic aberration: the most dramatic look. |
| Custom | Your own values. |

Change any value on this tab afterwards and **Preset** switches to **Custom**; set the values back to a preset's by hand, or press **Restore defaults**, and it shows that preset again. The settings window shows the new values a couple of seconds after you pick a preset, and the sliders may jump back if you move one before they appear.

### Background

**Background** chooses, for panels and for whatever follows the global style:

- **Molten Quartz** (default): see-through glass, tuned in the next section.
- **Theme color**: your theme's own panel color, in the floating, rounded shape. This is the most readable and the lightest on the graphics card, and it suits themes with solid or gradient panels.

### Molten Quartz

These settings appear when the background is Molten Quartz.

| Setting | Default | Range |
|---|---|---|
| Lens width | 40 px | 1–64 px |
| Adapt icons and text to the background | Off | |
| Blur | 0.5 | 0–16 |
| Edge refraction | 1.5 | 0–3 |
| Color fringing | 0.3 | 0–1 |
| Rim highlight | 0.4 | 0–1 |
| Frost | −0.5 | −0.8–0.8 |
| Vibrancy | 1.15 | 0–2 |
| Shadow strength | 0.2 | 0–1 |
| Icon and text shadows | 0.4 | 0–1 |

**Lens width** is how far the bending glass edge reaches into the bar. Small values give a thin, sharp rim; large values bend the backdrop across most of a thin panel.

**Adapt icons and text to the background** turns text and symbolic icons dark while the backdrop behind them is bright, and back to light when it darkens. The left, center and right of the panel switch independently, so a bright window behind one end does not affect the other. Colored app icons are never changed. When it is off, text and icons keep your theme's colors.

**Blur** softens what is behind the glass. Low values keep the backdrop recognizable; higher values turn busy wallpapers and windows into calm color fields, which makes text easier to read. At 0 the blur is switched off entirely.

**Edge refraction** is how strongly the edges bend the backdrop, like the edge of a lens. At 0 the glass is flat.

**Color fringing** splits red and blue slightly apart where the edges bend, like real glass. It only shows where there is refraction. At 0 the edges stay color-true.

**Rim highlight** is the light catching the glass edge: a thin bright line along the edges, strongest where light falls from above, and a soft glow inside the rim. Higher values make the bar stand out from dark backdrops.

**Frost** tints the glass. Positive values mix in white, like frosted glass; negative values mix in black, like smoked glass. The default of −0.5 darkens the backdrop by half, which keeps the theme's light text readable over almost any wallpaper. Values near 0 show the backdrop's true colors.

**Vibrancy** is the color saturation of what is behind the glass. Above 1 colors get richer; below 1 they fade toward gray, which calms colorful wallpapers. At 0 the glass is grayscale.

**Shadow strength** is the soft shadow under the bar that lifts it off the desktop.

**Icon and text shadows** adds soft shadows around text and symbolic icons: dark ones behind light text, light ones behind dark text. They help most over detailed backdrops. On glass title bars it sets the halo around the title and buttons.

### Highlight

| Setting | Default | Range |
|---|---|---|
| Corner radius | 10 px | 0–64 px |
| Color | white at 16 % | |

**Corner radius** shapes the highlight behind hovered, active and attention-seeking buttons in the panel.

**Color** is the highlight's color, including its transparency. It applies with the Molten Quartz background; with the theme color background, your theme's own highlight colors are used.

### Defaults

**Restore defaults** resets every setting on every tab.

## Panel tab

### Panels

| Setting | Default |
|---|---|
| Style panels | On |
| Round highlight for the menu button | On |

**Style panels** lets Vitrin restyle Cinnamon's panels. Turn it off to leave them exactly as your theme draws them; pop-up menus and title bars keep their own switches.

**Round highlight for the menu button** makes the home menu button's highlight a circle or capsule, whatever the highlight's corner radius.

### Shape

| Setting | Default | Range |
|---|---|---|
| Gap to the screen edge | 10 px | 0–64 px |
| Side margins | 10 px | 0–2000 px |
| Inner padding | 3 px | 0–16 px |
| Corner radius | 25 px | 0–64 px |

**Gap to the screen edge** is the space between the panel and the screen edge it is attached to. Pop-up menus that open from the panel keep the same distance from it. A gap of 0 makes the panel touch the edge, like a classic panel.

**Side margins** is the space between the ends of the panel and the sides of the screen. Large values turn a full-width panel into a shorter, centered bar; pop-up menus also stay inside these margins. The space beside the bar belongs to the windows underneath: clicks there reach them, and an auto-hiding panel counts the pointer there as gone.

**Inner padding** is the space between the panel's edge and its buttons. It makes the bar thicker without making icons bigger, which gives highlights and icons more breathing room.

**Corner radius** rounds the bar's corners. At about half the panel's thickness the ends become fully round. Pop-up menus that follow the global style use the same radius.

## Pop-up menus tab

### Pop-up menus

**Style pop-up menus** (on by default) lets Vitrin restyle pop-up menus, right-click menus and window previews. Turn it off to leave them exactly as your theme draws them.

**Follow global style settings** (on by default) gives pop-up menus the Style tab's background, glass and highlight color, and the panel's corner radius. While it is on, the other sections of this tab are hidden.

Turn it off to style pop-ups separately. Their settings start as a copy of the current global ones, so nothing changes until you adjust them.

### Background, Molten Quartz and Highlight

These have the same meaning as on the Style tab, applied to pop-up menus only:

- **Pop-up menu background**: Molten Quartz or the theme color.
- **Corner radius** of the pop-ups.
- **Molten Quartz**: the same glass settings as the Style tab's. **Adapt icons and text** works per pop-up: it checks the backdrop once when the pop-up opens and switches the whole pop-up.
- **Color** of the highlight behind hovered and selected items.

Pop-ups have no highlight radius setting. Their content sits half the corner radius away from the edge, and every highlight inside uses the radius that follows the pop-up's corner, so the shapes nest neatly.

## Title bars tab

| Setting | Default |
|---|---|
| Style title bars | Off |
| Follow global style settings | On |

**Style title bars** puts glass behind the title bars Cinnamon draws, with the windows below showing through. The title, the buttons and the theme's lines stay as crisp as the theme drew them; the bar's own color is removed entirely, so the glass looks exactly like the panel's. A soft halo in the opposite tone keeps the title readable over any backdrop; its strength is **Icon and text shadows** on the Style tab. It is off by default because it redraws parts of every window: on older or integrated graphics it can make the desktop stutter.

- Applications that draw their own title bar, such as many GNOME applications, keep theirs.
- A title bar that can't be seen costs nothing: Vitrin removes the glass of fullscreen windows, of minimized windows, of windows on other workspaces and of any title bar completely covered by other windows. A fullscreen window therefore stops all title bar glass on its monitor, once its opening animation has finished.
- Themes whose title bars are an image or a strong sideways gradient look best with this off.
- It works with the Rounded Corners extension: the glass follows its corners, border and shadow.
- Title bars are always glass: with **Theme color** as the Style tab's background, they still use its Molten Quartz values.

**Follow global style settings** gives title bars the Style tab's glass settings. Turn it off to set **Lens width**, **Blur**, **Edge refraction**, **Color fringing**, **Rim highlight**, **Frost** and **Vibrancy** for title bars only; they start as a copy of the global ones.

**Lens width** on title bars never exceeds three quarters of the title bar's height. While following the global style the limit applies quietly; with separate settings, the largest value you can pick is three quarters of your theme's title bar, rounded up.

## Tooltips tab

### Tooltips

| Setting | Default |
|---|---|
| Style tooltips | Off |
| Follow global style settings | On |

**Style tooltips** puts glass behind the tooltips Cinnamon shows: those of panel buttons, window list items, Expo and other parts of the desktop. Tooltips that applications draw themselves keep the application's style.

**Follow global style settings** gives tooltips the Style tab's background and glass, and the panel's corner radius. While it is on, the other sections of this tab are hidden. Turn it off to style tooltips separately; their settings start as a copy of the current global ones.

### Background and Molten Quartz

These have the same meaning as on the Style tab, applied to tooltips only:

- **Tooltip background**: Molten Quartz or the theme color.
- **Corner radius** of tooltips. A radius larger than half the tooltip's height makes its ends fully round.
- **Molten Quartz**: the same glass settings as the Style tab's. **Lens width** never exceeds three quarters of the tooltip's height. **Adapt text to the background** checks the backdrop once each time a tooltip shows.

## Notifications tab

### Notifications

| Setting | Default |
|---|---|
| Style notifications | Off |
| Follow global style settings | On |

While this tab is open and the settings window has focus, a sample notification shows where Cinnamon puts notifications, so you can watch it change as you adjust the settings. With **Style notifications** off it shows the theme's own notification, which makes the switch easy to compare. The sample goes away when you switch tabs, switch to another window or close the settings window, so it never holds back a real notification. It never plays a sound or lands in the notification list.

**Style notifications** puts glass behind the notification banners Cinnamon shows at the edge of the screen. The theme's background, border and accent stripe are removed, and the banner gets the corner radius and shadow of the pop-ups. Where banners appear, and for how long, stays as set in Cinnamon's Notifications settings. The notification list in the panel's pop-up belongs to the Pop-up menus tab.

**Follow global style settings** gives notifications the Style tab's background and glass, and the panel's corner radius. While it is on, the other sections of this tab are hidden. Turn it off to style notifications separately; their settings start as a copy of the current global ones.

### Background and Molten Quartz

These have the same meaning as on the Style tab, applied to notifications only:

- **Notification background**: Molten Quartz or the theme color.
- **Corner radius** of the banners.
- **Molten Quartz**: the same glass settings as the Style tab's. **Adapt icons and text to the background** checks the backdrop once each time a banner shows.

## On-screen display tab

### On-screen display

| Setting | Default |
|---|---|
| Style the on-screen display | Off |
| Follow global style settings | On |

**Style the on-screen display** puts glass behind the popup Cinnamon shows when you change the volume or the brightness with the keyboard, or press other media keys. The theme's background and border are removed, the popup gets the corner radius and shadow of the pop-ups, and its level bar turns white, or dark over bright backgrounds. To see it while you adjust the settings, press a volume key.

**Follow global style settings** gives the on-screen display the Style tab's background and glass, and the panel's corner radius. While it is on, the other sections of this tab are hidden. Turn it off to style it separately; its settings start as a copy of the current global ones.

### Background and Molten Quartz

These have the same meaning as on the Style tab, applied to the on-screen display only:

- **On-screen display background**: Molten Quartz or the theme color.
- **Corner radius** of the popup.
- **Molten Quartz**: the same glass settings as the Style tab's. **Adapt icons and text to the background** checks the backdrop once each time the popup shows.

## Alt-Tab tab

### Alt-Tab switcher

| Setting | Default |
|---|---|
| Style the Alt-Tab switcher | Off |
| Follow global style settings | On |

**Style the Alt-Tab switcher** puts glass behind the window switcher Cinnamon shows while you hold Alt-Tab, in its classic styles: icons, thumbnails, and window preview. The theme's background and border are removed, the switcher gets the corner radius and shadow of the pop-ups, and the selected window gets the highlight color, with corners that follow the switcher's. The 3D styles, Coverflow and Timeline, keep their look. Pick the style in Cinnamon's Windows settings, on the Alt-Tab tab.

**Follow global style settings** gives the switcher the Style tab's background, glass and highlight color, and the panel's corner radius. While it is on, the other sections of this tab are hidden. Turn it off to style it separately; its settings start as a copy of the current global ones.

### Background, Molten Quartz and Highlight

These have the same meaning as on the Style tab, applied to the Alt-Tab switcher only:

- **Alt-Tab switcher background**: Molten Quartz or the theme color.
- **Corner radius** of the switcher. Its content sits half the radius away from the edge, like in pop-ups.
- **Molten Quartz**: the same glass settings as the Style tab's. **Adapt icons and text to the background** checks the backdrop once each time the switcher opens.
- **Color** of the highlight behind the selected window.

## Behavior tab

### Panel

| Setting | Default |
|---|---|
| Extend edge buttons to the screen edges | On |
| Edge size | 2 px (1–32 px) |
| Hide instantly when a window touches the panel | On |

**Extend edge buttons to the screen edges** sends clicks and scrolls in the empty space around the panel to the nearest button. Beside a bar with side margins, only a thin strip along the screen edge does this, so windows there stay clickable. Throwing the pointer into a screen corner and clicking still opens the menu or shows the desktop, even though the panel floats away from the edge.

**Edge size** is how far that strip reaches in from the screen edge. While you change it, the strip shows in bright red for two seconds, and a hidden panel peeks out so you can see it.

**Hide instantly when a window touches the panel** applies to panels set to auto-hide or intelligently hide in Cinnamon's panel settings. The panel hides as soon as a window covers it, instead of waiting for the hide delay. The delay still applies when the pointer leaves the panel.

### Title bars

| Setting | Default |
|---|---|
| Disable effect on maximized windows | Off |

**Disable effect on maximized windows** gives maximized windows back the theme's own title bar. Fullscreen windows have no title bar, so they never get glass either way. It only matters while **Style title bars** is on.
