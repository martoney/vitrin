# Vitrin

![Vitrin](spice/screenshot.png)

![Vitrin with the home menu open](docs/screenshot-menu.png)

A Cinnamon extension that makes panels float as rounded bars, with an optional Molten Quartz background. User documentation is in [spice/README.md](spice/README.md).

## Functionality
 * Lensing effect in Molten Quartz mode.
 * Automatically update glyph color when background content changes, to enhance readability.
 * High degree of customization. Change margins, corner rounding and lens shader effect to make it your own.

Molten Quartz bends whatever is behind the bar, so it looks different over every backdrop:

![Vitrin over a neon grid](docs/screenshot-neon.png)

## Development

```sh
make install       # install like a Spice (copy into ~/.local/share/cinnamon/extensions) and reload it
make unit          # unit tests (Node 18+)
make validate      # the official validate-spice script
make integration   # virtual desktop tests
make test          # all of the above except install
make screenshot    # render spice/screenshot.png and docs/screenshot-{menu,neon}.png on a virtual desktop, with default settings
```

## Integration tests

`tests/integration/run.py` starts, for every scenario, a private Xorg server using the dummy video driver, a private D-Bus session and a throwaway home directory, then runs Cinnamon in it. The desktop running the tests is never touched. Each scenario sets a resolution, scaling factor, panel layout, applets and Vitrin settings, on top of a baseline of frost 0.15 with adaptive icons on, so the optical checks have a known starting point. It then checks:

- the panel grows by the gap without changing its icon size, and stays attached to its edge
- the Molten Quartz or theme background is drawn, also on themes with gradient panels: screen corners show the wallpaper, the bar tints it, its edges sit exactly where configured, corners are rounded
- hover, menu and attention highlights get the configured shape and color
- clicks in the screen corners reach the first and last applet (or don't, when disabled)
- an auto-hiding panel hides instantly, or after the hide delay, when a window covers it, and returns when it closes
- settings changes apply live, and *Restore defaults* resets them, through the same D-Bus calls the settings window uses
- the stock home menu floats one gap above the panel and inside the side margins, gets the panel's rounded glass or theme style, adapts its text over light backgrounds, slides out of the bar on all four panel positions, and can be uncoupled and styled on its own
- every stock applet pop-up, an applet's right-click menu, the panel's right-click menu and the window list's preview get the same style and placement without sliding; the calendar's pane, sliders and the preview's rounded thumbnails are checked too
- panels re-created after a monitor change are picked up, and styles survive Cinnamon reloading its theme after a GPU memory purge
- the settings window sizes each tab to its own content and opens every tab at the top
- disabling the extension restores the panel and every pop-up exactly
- Cinnamon's log holds no errors or warnings from the extension's files

```sh
tests/integration/run.py --list            # scenarios
tests/integration/run.py 1080p-glass       # one scenario
tests/integration/run.py --keep NAME       # keep the session directory for debugging
```

Screenshots land in `tests/integration/out/`. Requirements: `xserver-xorg-video-dummy`, `python3-gi`, `python3-pil` and Cinnamon itself.

## License

GPL-3.0-or-later.
