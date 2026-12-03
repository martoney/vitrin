# Vitrin

![Vitrin with the home menu open](docs/screenshot-menu.png)

A Cinnamon extension that restyles the desktop's panels, pop-up menus and window previews as floating, rounded glass, with an optional Molten Quartz background that blurs and bends whatever is behind it. The user guide, with every setting explained, is at [martoney.github.io/vitrin](https://martoney.github.io/vitrin/).

## Functionality
 * Floating panels, and pop-up menus that match them: the home menu, applet pop-ups, right-click menus and window previews.
 * Lensing effect in Molten Quartz mode.
 * Automatically update glyph color when background content changes, to enhance readability.
 * High degree of customization. Change margins, corner rounding and lens shader effect to make it your own.
 * Fine control over the glass: blur, refraction, color fringing, rim highlight, frost, vibrancy and shadows each have their own setting and can be turned off, or the glass can be swapped for the theme's own colors. Pop-up menus follow the panel's style or get their own.

Molten Quartz bends whatever is behind it, so it looks different over every backdrop:

![Vitrin over a neon grid](docs/screenshot-neon.png)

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
make screenshot    # render spice/screenshot.png and docs/screenshot-{menu,neon}.png on a virtual desktop, with default settings
```

How the tests work, every scenario and what each one checks: [tests/README.md](tests/README.md).

## License

GPL-3.0-or-later.
