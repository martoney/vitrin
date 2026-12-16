---
title: Home
nav_order: 1
---

# Vitrin

Vitrin restyles the Cinnamon desktop's panels, pop-up menus and window previews as floating, rounded glass. Its Molten Quartz background blurs and bends whatever is behind it, like a lens.

![The panel and the home menu over a striped wallpaper](screenshot-menu.png)

## What Vitrin changes

**Panels.** Every panel becomes a rounded bar that floats a set distance from the screen edge and from the screen sides. Icons keep their size; the space is added around them. Hover and active highlights become rounded capsules that stay inside the bar, and the menu button can get a round one.

**Pop-up menus.** The home menu, applet pop-ups such as the calendar, sound, network and power menus, right-click menus, the panel's own menu and the window menu all get the same rounded glass. Pop-ups that open from a panel float one gap away from it and stay inside the side margins. The home menu slides out of the panel when it opens.

**Window previews.** The previews that the grouped window list shows on hover get the glass frame, and the window thumbnails inside them get rounded corners that match it.

**Title bars.** Optionally, the title bars Cinnamon draws get Molten Quartz too, with the windows below showing through and the title and buttons kept as crisp as your theme drew them. It is off by default, because it costs more graphics power. It works with the Rounded Corners extension.

**Tooltips, notifications, the volume popup and Alt-Tab.** Optionally, Cinnamon's tooltips, notification banners, volume and brightness popup and classic Alt-Tab switcher get the same rounded glass. All are off by default.

**Readability.** Text and icons can switch to dark over bright backgrounds, and soft shadows set them apart from busy ones. The glass can be tinted darker or lighter.

**Behavior.** Clicks in the empty space around a panel still reach the nearest button, so throwing the pointer into a screen corner keeps working. An auto-hiding panel can hide the moment a window covers it.

Almost every part of the look can be tuned or turned off, and the glass can be swapped for your theme's own colors. Pop-up menus, title bars, tooltips, notifications, the volume popup and the Alt-Tab switcher follow one global style by default, or can be styled on their own. See [Settings](settings.md) for every option and [Tips](tips.md) for readability and performance advice.

![The panel over a neon grid](screenshot-neon.png)

## Requirements

Cinnamon 6.6 or 6.8.

## Install

### With apt

Vitrin is published as a package for Linux Mint, Ubuntu and Debian. Add its repository once, then install it:

```sh
sudo mkdir -p /etc/apt/keyrings
sudo curl -fsSLo /etc/apt/keyrings/vitrin.asc https://martoney.github.io/vitrin/apt/vitrin.asc
echo "deb [signed-by=/etc/apt/keyrings/vitrin.asc] https://martoney.github.io/vitrin/apt ./" | sudo tee /etc/apt/sources.list.d/vitrin.list
sudo apt update
sudo apt install vitrin
```

Then enable Vitrin in **System Settings → Extensions**. New versions arrive with your other updates; Cinnamon loads one the next time it starts, or when you restart it with **Ctrl+Alt+Esc**.

### From the .deb

Download `vitrin_<version>_all.deb` from the [latest release](https://github.com/martoney/vitrin/releases/latest) and install it:

```sh
sudo apt install ./vitrin_*_all.deb
```

Then enable Vitrin in **System Settings → Extensions**. This way doesn't update itself: install each new release the same way.

### From the source code

This needs `git` and `make`:

```sh
git clone https://github.com/martoney/vitrin.git
cd vitrin
make install
```

Then enable Vitrin in **System Settings → Extensions**. A copy installed this way takes precedence over the apt package, so use one or the other.

## Configure

Open **System Settings → Extensions**, select Vitrin and click the settings button. Changes apply immediately. The settings window has nine tabs:

- **Style** — a preset, then the global background, glass and highlights.
- **Panel** — whether Vitrin styles panels, and their shape.
- **Pop-up menus** — whether Vitrin styles pop-ups, and whether they follow the global style or get their own.
- **Title bars** — glass title bars, off by default, following the global style or their own.
- **Tooltips** — glass tooltips, off by default, following the global style or their own.
- **Notifications** — glass notification banners, off by default, with a live sample while the tab is open.
- **On-screen display** — the volume and brightness popup in glass, off by default.
- **Alt-Tab** — the classic Alt-Tab switcher in glass, off by default.
- **Behavior** — screen corners and auto-hide, and leaving maximized windows' title bars alone.

**Restore defaults**, at the bottom of the Style tab, resets every tab.

## Remove

Disable or remove Vitrin in **System Settings → Extensions**. Panels and menus return to exactly how your theme draws them, without a restart.
