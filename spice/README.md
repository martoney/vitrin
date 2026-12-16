# Vitrin

Floating, rounded glass for Cinnamon's panels, pop-up menus and window previews, with an optional Molten Quartz background.

The full guide, with every setting and readability tips, is at https://martoney.github.io/vitrin/.

![Vitrin](screenshot.png)

## Features

- **Floating panels.** Every panel is drawn as a rounded bar that floats a configurable distance away from the screen edge and the screen sides. The panel keeps its configured height; the gap is added around it.
- **Molten Quartz background.** The content behind panels and pop-ups shows through, blurred, with refraction and color fringing along the edges, a rim highlight and a soft shadow. Each part can be tuned or turned off. It can also be replaced by the theme's own colors.
- **Matching highlights.** Hovered, active and attention-seeking buttons get rounded highlights that stay inside the panel. The menu button can have a round one. The theme's Show Desktop bar is hidden until hovered.
- **Matching pop-up menus.** The home menu, applet pop-ups such as the calendar, sound and network, right-click menus, the panel menu and the window menu get the same rounded Molten Quartz or theme background. Pop-ups that open from a panel float the same distance from it and from the screen sides. The home menu slides out of the bar when it opens. Pop-ups follow the global style by default, or can be styled on their own.
- **Glass title bars (optional).** The title bars Cinnamon draws can get Molten Quartz too, with the windows below showing through and the title kept crisp. Off by default, as it costs more graphics power.
- **Glass tooltips (optional).** Cinnamon's tooltips can get the same rounded glass. Off by default.
- **Glass Alt-Tab switcher (optional).** The classic window switcher can get the same rounded glass, with a matching highlight on the selected window. Off by default.
- **Glass volume and brightness popup (optional).** The popup that media keys show can get the same rounded glass. Off by default.
- **Glass notifications (optional).** Notification banners can get the same rounded glass. Off by default; a sample shows while you configure them.
- **Window previews.** The grouped window list's hover previews get the glass frame, and their window thumbnails get rounded corners that match it.
- **Screen corners keep working.** Clicks in the empty space around the panel go to the nearest button, so throwing the pointer into a corner still opens the menu or shows the desktop.
- **Instant hide.** With an auto-hiding panel, the panel hides as soon as a window covers it instead of waiting for the hide delay. The delay still applies when the pointer leaves the panel.

## Settings

Open *System Settings → Extensions → Vitrin*.

| Tab | Section | Settings |
|---|---|---|
| Style | Preset | Morion (the default), Onyx, Howlite, Diamond, Fire Opal or Custom: starting points for the background, glass and highlight color. Changing any value afterwards switches to Custom |
| Style | Background | Molten Quartz, or the theme's panel color |
| Style | Molten Quartz | Blur, edge refraction, lens width, color fringing, rim highlight, frost (whitening, or darkening below zero), vibrancy, shadow strength, adapting icons and text to the background, icon and text shadows |
| Style | Highlight | Corner radius, color |
| Style | Defaults | Restore defaults (resets every tab) |
| Panel | Panels | Style panels (turn off to leave them as the theme draws them); round highlight for the menu button |
| Panel | Shape | Gap to the screen edge, side margins, inner padding (space between the panel's edge and its buttons; icons keep their size), corner radius |
| Pop-up menus | Pop-up menus | Style pop-up menus (turn off to leave them as the theme draws them); follow global style settings. Turning that off starts the pop-ups' own settings from the current global values |
| Pop-up menus | Background, Molten Quartz, Highlight | The same settings as the Style tab's, for pop-up menus only. Highlights inside a pop-up always follow its corners |
| Title bars | Title bars | Style title bars (off by default; can make older or integrated graphics stutter), follow global style settings |
| Title bars | Molten Quartz | The global glass settings, for title bars only. Lens width is limited to three quarters of the title bar |
| Tooltips | Tooltips | Style tooltips (off by default), follow global style settings |
| Tooltips | Background, Molten Quartz | The same settings as the Style tab's, for tooltips only. Lens width is limited to three quarters of the tooltip |
| Notifications | Notifications | Style notifications (off by default), follow global style settings. A sample notification shows while this tab is open |
| Notifications | Background, Molten Quartz | The same settings as the Style tab's, for notification banners only |
| On-screen display | On-screen display | Style the volume and brightness popup (off by default), follow global style settings |
| On-screen display | Background, Molten Quartz | The same settings as the Style tab's, for the volume and brightness popup only |
| Alt-Tab | Alt-Tab switcher | Style the classic Alt-Tab switcher (off by default), follow global style settings |
| Alt-Tab | Background, Molten Quartz, Highlight | The same settings as the Style tab's, for the Alt-Tab switcher only |
| Behavior | Panel | Extend edge buttons to the screen edges, and how far they reach in from the edge (shown in red while you change it); hide instantly when a window touches the panel |
| Behavior | Title bars | Disable the effect on maximized windows |

## Notes

- For maximized windows to reach the bottom of the screen with the panel floating over them, set the panel to *Intelligently hide* or *Auto hide* in the panel settings.
- Desklets are not shown through the glass.
