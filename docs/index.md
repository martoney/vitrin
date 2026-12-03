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

**Readability.** Text and icons can switch to dark over bright backgrounds, and soft shadows set them apart from busy ones. The glass can be tinted darker or lighter.

**Behavior.** Clicks in the empty space around a panel still reach the nearest button, so throwing the pointer into a screen corner keeps working. An auto-hiding panel can hide the moment a window covers it.

Almost every part of the look can be tuned or turned off, and the glass can be swapped for your theme's own colors. Pop-up menus follow the panel's style by default, or can be styled on their own. See [Settings](settings.md) for every option and [Tips](tips.md) for readability and performance advice.

![The panel over a neon grid](screenshot-neon.png)

## Requirements

Cinnamon 6.6 or 6.8.

## Install

Install Vitrin one way only. A copy from Cinnamon Spices or from the source code takes precedence over the apt package.

### From Cinnamon Spices

Vitrin is being prepared for Cinnamon's official add-on catalog, Cinnamon Spices. Once it is published there:

1. Open **System Settings → Extensions** and switch to the **Download** tab.
2. Search for **Vitrin** and install it.
3. Switch back to the **Manage** tab and enable Vitrin.

### With apt

From its first release, Vitrin is also published as a package for Linux Mint, Ubuntu and Debian. Add its repository once, then install it:

```sh
sudo mkdir -p /etc/apt/keyrings
sudo curl -fsSLo /etc/apt/keyrings/vitrin.asc https://martoney.github.io/vitrin/apt/vitrin.asc
echo "deb [signed-by=/etc/apt/keyrings/vitrin.asc] https://martoney.github.io/vitrin/apt ./" | sudo tee /etc/apt/sources.list.d/vitrin.list
sudo apt update
sudo apt install vitrin
```

Then enable Vitrin in **System Settings → Extensions**. New versions arrive with your other updates; Cinnamon loads one the next time it starts, or when you restart it with **Ctrl+Alt+Esc**.

### From the source code

This needs `git` and `make`:

```sh
git clone https://github.com/martoney/vitrin.git
cd vitrin
make install
```

Then enable Vitrin in **System Settings → Extensions**.

## Configure

Open **System Settings → Extensions**, select Vitrin and click the settings button. Changes apply immediately. The settings window has three tabs:

- **Panel** — the panel's shape, its background and glass, and its highlights.
- **Pop-up menus** — whether pop-ups copy the panel's style, or their own style.
- **Behavior** — screen corners and auto-hide.

**Restore defaults**, at the bottom of the Panel tab, resets every tab.

## Remove

Disable or remove Vitrin in **System Settings → Extensions**. Panels and menus return to exactly how your theme draws them, without a restart.
