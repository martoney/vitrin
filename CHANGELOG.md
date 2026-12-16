# Changelog

User-visible changes to Vitrin. Each version below is a git tag and a GitHub release, and the version in `src/metadata.json` always matches the newest one. New changes collect under Unreleased until `make release` moves them under a version.

## Unreleased

## 1.3.1 - 2026-12-16

- Added a Preset drop-down on the Style tab with five looks: Morion (today's default), Onyx, Howlite, Diamond and Fire Opal. Picking one replaces the background, glass and highlight color values; changing any of them afterwards switches to Custom.
- Changed the default Edge refraction to 1.7 and Color fringing to 0.05.
- Added a Title and button halo setting to custom title bar styles, so every Style tab setting a surface uses can now be customized for it.
- Changed the settings window from nine tabs to three: Style, Surfaces and Behavior. The Surfaces tab lists every part Vitrin can style under Apply style to, and a Surface drop-down shows one part's settings at a time. A Style drop-down (Inherit or Custom) replaces each part's Follow global style settings switch.
- Changed title bars to keep the theme's own look while their background is the theme color, inherited from the Style tab or chosen in a custom style. Before, they stayed glass.
- Removed Restore defaults. Pick Morion in Preset to return to the default look.

## 1.3.0 - 2026-12-15

- Added glass notifications, off by default: a new Notifications tab gives Cinnamon's notification banners Molten Quartz or the theme color, following the global style or their own. While the tab is open, a sample notification shows.
- Added a glass volume and brightness popup, off by default: a new On-screen display tab gives the popup that media keys show Molten Quartz or the theme color, following the global style or its own.
- Added a glass Alt-Tab switcher, off by default: a new Alt-Tab tab gives the classic switcher styles Molten Quartz or the theme color and a matching highlight on the selected window, following the global style or their own.
- Fixed panels that don't auto-hide no longer reserving their space since 1.2.0: maximized windows and the volume popup went under the panel.
- Fixed clicks and hover not reaching a fullscreen app where the panel's bar would be, since 1.2.0.
- Fixed Restore defaults leaving glass tooltips on until Cinnamon restarted.
- Fixed title bar glass losing the wallpaper after a monitor change on Cinnamon 6.8.
- Lighter on the system: backdrop sampling pauses under fullscreen windows, theme-colored menus open without an extra pass over their items, style changes write the settings file once, and closed windows are no longer kept watched while title bars are styled.

## 1.2.0 - 2026-12-15

- Added glass tooltips ([#2](https://github.com/martoney/vitrin/issues/2)), off by default: a new Tooltips tab gives Cinnamon's tooltips Molten Quartz or the theme color, following the global style or their own.
- Fixed the empty space beside a panel with side margins swallowing clicks: windows under it now get them, and an auto-hiding panel hides when the pointer moves there. The screen corners and a strip along the screen edge still reach the outermost buttons; a new Edge size setting on the Behavior tab sets how wide that strip is, and shows it in red while you change it.

## 1.1.0 - 2026-12-14

- Optional Molten Quartz title bars, off by default. The title bars Cinnamon draws lose their color and show the windows below, like the panel, while the title and buttons stay crisp. Title bars that can't be seen, such as those under a fullscreen window, cost nothing. On older or integrated graphics they can make the desktop stutter.
- Title bars work with the Rounded Corners extension, and a switch on the Behavior tab leaves maximized windows alone.
- Settings are reorganized. A new Style tab holds the look that panels use and that pop-up menus and title bars follow by default. Restore defaults moved there, and "Follow the panel's style" is now "Follow global style settings".
- New switches to leave parts of the desktop to the theme: Style panels on the Panel tab and Style pop-up menus on the Pop-up menus tab, both on by default.

## 1.0.1 - 2026-12-04

- Fixed Cinnamon crashing while it restarts with Vitrin enabled, for example after Update Manager updates an applet or after Ctrl+Alt+Esc.

## 1.0.0 - 2026-12-03

First release, for Cinnamon 6.6 and 6.8.

- Panels float as rounded bars, with a configurable gap to the screen edge, side margins, inner padding and corner radius. Icons keep their size.
- Molten Quartz background: the content behind the glass shows through blurred, with edge refraction, color fringing, a rim highlight, frost that whitens or darkens, vibrancy and a soft shadow. Each part can be tuned or turned off, or the glass replaced by the theme's own colors.
- Rounded highlights for hovered, active and attention-seeking buttons, and an optional round highlight for the menu button.
- Pop-up menus match the panel: the home menu, which slides out of the panel, applet pop-ups such as the calendar, sound and network, right-click menus, the panel menu and the window menu. Pop-ups follow the panel's style or get their own.
- Window previews of the grouped window list get the glass frame and rounded thumbnails.
- Text and symbolic icons can turn dark over bright backdrops, with soft shadows to separate them from busy ones.
- Clicks around a floating panel still reach the nearest button, so screen corners keep working.
- An auto-hiding panel can hide as soon as a window covers it.
- Installs with apt from Vitrin's own package repository on Linux Mint, Ubuntu and Debian.
