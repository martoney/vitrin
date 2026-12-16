# Vitrin

![Vitrin with the home menu open](docs/screenshot-menu.png)

A Cinnamon extension that restyles the desktop's panels, pop-up menus and window previews as floating, rounded glass, with an optional Molten Quartz background that blurs and bends whatever is behind it. The user guide, with every setting explained, is at [martoney.github.io/vitrin](https://martoney.github.io/vitrin/).

## Functionality
 * Floating panels, and pop-up menus that match them: the home menu, applet pop-ups, right-click menus and window previews.
 * Lensing effect in Molten Quartz mode.
 * Automatically update glyph color when background content changes, to enhance readability.
 * High degree of customization. Change margins, corner rounding and lens shader effect to make it your own.
 * Five presets, from smoky Morion and dark Onyx to frosted Howlite, clear Diamond and fiery Fire Opal.
 * Fine control over the glass: blur, refraction, color fringing, rim highlight, frost, vibrancy and shadows each have their own setting and can be turned off, or the glass can be swapped for the theme's own colors. Pop-up menus, title bars, tooltips, notifications, the volume popup and the Alt-Tab switcher follow one global style or get their own.
 * Optional glass title bars: the windows below show through the title bars Cinnamon draws, and the title stays crisp. Works with the Rounded Corners extension.
 * Optional glass tooltips, notifications, volume and brightness popup, and Alt-Tab switcher.

Molten Quartz bends whatever is behind it, so it looks different over every backdrop:

![Vitrin over a neon grid](docs/screenshot-neon.png)

## Installation

Vitrin needs Cinnamon 6.6 or 6.8, on Linux Mint, Ubuntu or Debian.

### With apt

Add Vitrin's package repository once, then install it. New versions then arrive with your other updates:

```sh
sudo mkdir -p /etc/apt/keyrings
sudo curl -fsSLo /etc/apt/keyrings/vitrin.asc https://martoney.github.io/vitrin/apt/vitrin.asc
echo "deb [signed-by=/etc/apt/keyrings/vitrin.asc] https://martoney.github.io/vitrin/apt ./" | sudo tee /etc/apt/sources.list.d/vitrin.list
sudo apt update
sudo apt install vitrin
```

### From the .deb

Download `vitrin_<version>_all.deb` from the [latest release](https://github.com/martoney/vitrin/releases/latest) and install it:

```sh
sudo apt install ./vitrin_*_all.deb
```

This way doesn't update itself: install each new release the same way.

After either, enable Vitrin in **System Settings → Extensions**. Cinnamon loads a new version the next time it starts, or when you restart it with **Ctrl+Alt+Esc**.

## Development

```sh
make install       # install like a Spice (copy into ~/.local/share/cinnamon/extensions) and reload it
make unit          # unit tests (Node 18+)
make validate      # the Spices repository's checks: validate-spice and its pattern checker
make integration   # virtual desktop tests on this machine's Cinnamon
make integration-6.8  # the same tests on Cinnamon 6.8, in a container (needs Docker)
make integration-deb  # install the .deb with apt in the 6.8 container and test that copy
make test          # all of the above except install
make deb           # build build/vitrin_<version>_all.deb
make screenshot    # render spice/screenshot.png and docs/screenshot-{menu,neon}.png on a virtual desktop, with default settings (plus glass title bars in the menu preview)
```

How the tests work, every scenario and what each one checks: [tests/README.md](tests/README.md).

## License

GPL-3.0-or-later.
