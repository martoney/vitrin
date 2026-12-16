# Tests

Vitrin has two test suites and one rendering script:

| What | Where | Run |
|---|---|---|
| Unit tests for the pure helpers in `src/6.6/lib.js`, the release script's changelog handling and the `.deb` contents | `tests/unit/lib.test.js`, `tests/unit/test_release.py`, `tests/unit/test_deb.py`, `tests/unit/test_preview.py` | `make unit` |
| Integration tests on isolated virtual desktops | `tests/integration/run.py` | `make integration` |
| The same integration tests on Cinnamon 6.8, in a container | `tests/integration/cinnamon-6.8/` | `make integration-6.8` |
| The `.deb`, installed with apt from a signed repository in the 6.8 container | `tests/integration/cinnamon-6.8/package-test.sh` | `make integration-deb` |
| README and Spices previews | `tests/integration/preview.py` | `make screenshot` |

`make test` runs the unit tests, the Spices repository's checks (`validate-spice` and its pattern checker, see `scripts/spices-check.sh`) and the integration tests on both supported Cinnamon versions: this machine's (6.6) and 6.8 in a container, plus the package test.

## Requirements

- Node 18 or newer, for the unit tests, and `dpkg-deb` and `msgfmt` for the package ones.
- Cinnamon 6.6, `xserver-xorg-video-dummy`, `dbus-run-session`, `python3-gi`, `python3-pil` and ImageMagick's `import`, for the integration tests and previews. The menu preview also needs `toilet`, `lolcat` and `gir1.2-vte-2.91`.
- Docker, for the Cinnamon 6.8 tests. Nothing else is installed on the machine.

## Unit tests

`tests/unit/lib.test.js` uses Node's built-in test runner and covers everything in `src/6.6/lib.js` that doesn't need Cinnamon: panel geometry, the auto-hide dodge logic, glyph detection, light/dark hysteresis and sampling points, the generated stylesheets, the pop-up slide geometry, rectangle clamping and the style resolution of every surface. It also checks that each surface's settings in `settings-schema.json` match the global ones in everything but their texts, that Morion equals the schema defaults and that every preset sits inside its sliders' ranges and on their steps.

`tests/unit/test_release.py` uses Python's `unittest` and covers how `scripts/release.py` moves the Unreleased notes under a new version, refuses an empty release, and compares versions. It also checks that the tests run without the release token and that `scripts/spices-check.sh` downloads pinned commits.

`tests/unit/test_preview.py` loads the settings window's `Preview.py` widget with stand-ins for GTK and checks where it looks for translations that it tells Cinnamon about a shown sample without a blocking call and about a hidden one with a call that finishes before the window can close, and that picking a preset or changing a value updates the window at once.

## Integration tests

### Running

```sh
tests/integration/run.py                    # every scenario
tests/integration/run.py 1080p-glass        # one or more scenarios
tests/integration/run.py --list             # scenario names
tests/integration/run.py --keep NAME        # keep the session directory in /tmp for debugging
```

The title bar scenario needs the Rounded Corners extension: `tests/integration/rounded-corners.sh` downloads it, pinned to one Cinnamon Spices commit, into `build/`. `make integration` and `make integration-6.8` run it for you.

Each scenario prints `PASS` or `FAIL` with its check count; failing checks are listed with their details. Screenshots land in `tests/integration/out/`, and a failing scenario's Cinnamon log is copied there as `NAME.log`. A full run takes about seven minutes.

### How a scenario runs

The desktop running the tests is never touched.

1. **Isolated session** (`session()`): the scenario runs in a new process with a throwaway home directory, its own XDG directories and a private D-Bus session.
2. **Boot** (`boot()`):
   - draws the scenario's wallpaper;
   - links `src/` into the throwaway extensions directory;
   - writes Cinnamon's settings with `gsettings`: panels, their heights and auto-hide, the applets, the theme and the scaling factor;
   - starts a private Xorg server with the dummy video driver at the scenario's resolution, then Cinnamon on it;
   - shows the wallpaper as a desktop window;
   - injects a set of JavaScript helpers (`global.__vt`) through Cinnamon's `Eval` D-Bus method;
   - records the panels before Vitrin, enables it and applies the scenario's settings.
3. **Checks**: the harness drives the desktop through the helpers and a virtual pointer, reads state back over D-Bus and compares screenshots against the wallpaper.

Settings are changed the way the settings window changes them: by rewriting the settings file and notifying Cinnamon over D-Bus.

### Baseline settings

Every scenario starts from frost 0.15 with adaptive icons on, on top of its own settings. Those values give the optical and light/dark checks a known starting point.

### Scenarios

| Scenario | Desktop | Focus |
|---|---|---|
| `1080p-glass` | 1920×1080, bottom panel | Home menu, every pop-up, pop-up style uncoupling, monitor hotplug, theme reload, windows stacked and moved behind the glass, coexistence with another extension's menu patch |
| `1080p-mint-x` | Mint-X theme | A theme with a gradient panel |
| `768p-theme-small` | 1366×768, 24 px panel, theme color background | Theme background on a small screen, home menu and pop-ups |
| `1440p-top-tall` | 2560×1440, 56 px top panel | Top panel and its menu |
| `4k-hidpi-autohide` | 3840×2160 at 2×, intelligent hide | HiDPI, instant hide, the glass pausing while the panel is hidden |
| `1080p-left-vertical` | Left panel | Vertical panel, home menu and pop-ups |
| `1080p-right-vertical` | Right panel | Vertical panel and home menu |
| `1080p-side-margins` | Gap 16, side margins 300, radius 20 | Custom shape, clicks beside the bar |
| `1080p-two-panels` | Bottom and top panels | Several panels at once |
| `1080p-features-off` | Intelligent hide, edge buttons, instant hide and the round menu button off | Every behavior switched off |
| `1080p-dark-no-padding` | Near-black wallpaper, inner padding 0 | Exact glass edge positions, no bright outline |
| `1080p-white` | White wallpaper | Light text and icon adaptation in the panel and pop-ups |
| `1080p-dark-timing` | Near-black wallpaper, intelligent hide | How fast icons adapt after a window first draws and when the panel slides in |
| `1440p-split-hidpi` | Half white, half black, 2× | Per-region adaptation, HiDPI pop-ups |
| `1440p-hidpi-color` | Colored wallpaper, 2× | HiDPI glass |
| `1080p-titlebars` | Near-black wallpaper, glass title bars on, the Rounded Corners extension installed | Title bar glass, its culling, and working alongside Rounded Corners |
| `1080p-tooltips` | Glass tooltips on | Tooltip glass |
| `1080p-alttab` | Glass Alt-Tab switcher on, two windows | Classic Alt-Tab switcher glass |
| `1080p-matrix` | Two decorated windows | Every surface on or off, inheriting or custom, over both global backgrounds |
| `1080p-presets` | Striped wallpaper | The Style tab's presets; `1080p-presets-<name>.png` show each with the home menu open |
| `1080p-osd` | Glass on-screen display on | Volume and brightness popup glass |
| `1080p-notifications` | Glass notifications on | Notification banner glass and the settings window's sample notification |

Scenario fields (`SCENARIOS` in `run.py`, defaults in `DEFAULTS`):

- `res`, `scale`, `height`, `panels` (`{id: 'bottom'|'top'|'left'|'right'}`), `autohide` (`'false'`, `'true'` or `'intel'`), `show_desktop`, `cinnamon_theme` and `settings`;
- `wallpaper`: `color`, `dark`, `white`, `split`, `stripes` or `synthwave`;
- flags that enable groups of checks: `menu`, `popups`, `menu_independent`, `lifecycle`, `timing`, `stacking` and `titlebars`.

### What is checked

**Panels**
- The panel grows by the gap and inner padding without changing its icon size, carries Vitrin's style classes, and stays attached to its edge. A panel that doesn't auto-hide reserves its full thickness, so maximized windows stop at its edge.
- Screen corners show the wallpaper.
- The bar tints the backdrop (or shows the theme color), with no colored lines on the rim and no bright outline. On a dark wallpaper the glass edges sit exactly where configured.
- Changing the corner radius doesn't move any button.

**Highlights**
- Hover capsules get the configured radius and color, and the menu button's is round.
- Attention highlights get the panel's shape and a translucent theme color.

**Edge buttons and auto-hide**
- Clicks in the screen corners reach the first and last applet, or nothing when the option is off.
- Beside a bar with side margins (`1080p-side-margins`): a click focuses the window underneath instead of an applet, a second click on the now focused window never reaches Cinnamon, the panel doesn't count the pointer there as on it, and a click on the screen's edge row still reaches the nearest applet.
- Raising Edge size to 6 px makes the strip 6 px tall, paints it red right away and clears it 2 seconds later, and a click 5 px above the edge in a margin then reaches the nearest applet.
- With auto-hide and the pointer resting beside the bar, the panel hides once and stays hidden, and it still reveals from the edge under the margin and under the bar.
- A shown panel switched to auto-hide at runtime stops reserving space right away.
- An intelligently hidden panel hides at once, or after the hide delay, when a window covers it, and comes back.
- While hidden, its glass pauses without changing a pixel of the strip left on screen.

**Adaptive icons and text**
- Icons and text switch per region over light backdrops.
- Symbolic tray icons adapt and colored icons are left alone.
- No icon is left half-faded.
- The switch happens soon after a window first draws and as the panel slides in. Both timing checks take the best of three attempts, as a CPU-rendered desktop under load can miss once.

**Fullscreen** (`1080p-glass`, with a fullscreen window over the panel)
- No stage input rectangle is left over the panel, so the fullscreen window gets every click and hover there.
- A notification Cinnamon suppresses under the fullscreen window gets no glass layer.
- No backdrop is sampled while the panel isn't painted.
- Leaving fullscreen brings back the panel's input rectangles and the sampling.

**Glass**
- Frost whitens and darkens the bar.
- Overlapping windows behind the panel show in the right stacking order, and the glass follows a window that moves away.

**Settings**
- Changes apply live (gap, highlight radius, background switch).
- Mirroring a changed corner radius into the surfaces that follow the global style writes the settings file once.

**Home menu**
- Placement one gap from the panel, inside the margins, on all four panel positions.
- Shape, rounded corners, glass and scrollbar handle.
- Text and every symbolic icon adapting over light backdrops. With the theme color background, no icon is tagged at all.
- It slides in from behind the bar, with the clip meeting the bar edge mid-slide.
- It closes at once, even mid-slide.
- Its glass is freed while closed and complete as soon as it opens.
- A custom style copies the global one, applies its own background and radius, and inheriting again brings back the global style.

**Pop-ups**
- Every stock applet pop-up, an applet's right-click menu, the panel menu and a hovered window preview each get glass, shape and placement, and don't slide.
- The calendar pane is transparent and sliders are restyled.
- No menu icon grows past text size.
- Highlights follow the pop-up's corner, and the preview thumbnails are rounded.

**Panel switch**
- With Style panels off, every panel is exactly as before Vitrin was enabled; turned back on, panels get Vitrin's style again.

**Pop-up switch**
- With Style pop-up menus off, the `PopupMenu.open` patch is gone, no pop-up is tracked, and the home menu and calendar open without any of Vitrin's classes or effects.
- Turned back on, pop-ups get Vitrin's style again.

**Lifecycle**
- Panels re-created after a monitor change are picked up.
- Styles survive Cinnamon reloading its theme after a GPU memory purge, with exactly one runtime stylesheet.

**Disable**
- The panel and every pop-up are restored exactly, and the `PopupMenu.open` prototype is put back.
- Another extension's later wrapper on `PopupMenu.open` keeps working, and so does one on a panel's `_showPanel`.
- Calling `disable()` a second time does nothing.
- With Vitrin enabled again, Cinnamon survives a restart the way Update Manager triggers one (`RestartCinnamon` over D-Bus): the process re-executes instead of crashing, and Vitrin loads again.

**Title bars** (`1080p-titlebars`, with two Muffin-decorated windows overlapping and one GTK window with its own header bar)
- Only the Muffin-decorated windows get a glass layer, and each layer's backdrop holds only the windows below it.
- The upper title bar shows the green window under it, and the title text keeps its luminance within 25 of the original.
- The theme's bar color is gone: over the near-black wallpaper the bar stays dark glass instead of the theme's light gray, and the pixels around the title carry the halo that keeps it readable.
- No glass outside Rounded Corners' corners, and its shadow is unchanged; without Rounded Corners, the theme's own corners are unchanged.
- The glass follows a moved window.
- Lens width on title bars is limited to three quarters of the bar, rounded up: quietly while inheriting the global style, and through the setting's maximum and value with a custom style.
- With Disable effect on maximized windows on, a maximized window has no glass and gets it back when unmaximized.
- While inheriting the global style, the separate pop-up and title bar values already equal the global ones, so the settings window shows current values the moment the style is switched to Custom.
- A window going fullscreen while it still animates in hides nothing below it until its animation ends.
- A minimizing window keeps its glass for as long as its actor is visible, so the theme's gray never flashes during the minimize animation.
- Culling: a fullscreen window removes every title bar layer under it, leaving fullscreen brings them back, a maximized window on top removes the layers it covers, and minimized windows and windows on another workspace have none.
- An idle desktop with glass title bars draws at most 3 frames in 2 seconds.
- Drawing a copy of a window, as Alt-Tab and the panel glass do, leaves its title bar glass intact. Without Rounded Corners the copy shows the original title bar, which keeps copies from nesting; with it, Clutter reuses Rounded Corners' stored picture of the window.
- Disabling Vitrin keeps Rounded Corners' effects, and Vitrin enabled after Rounded Corners is still clipped by its corners.
- Cinnamon survives a restart with glass title bars, which come back.
- A title bar's backdrop drops wallpaper actors that are gone and picks up the ones that replace them.
- A window that opened and closed, with its close animation, is no longer watched.

Culling across two monitors is covered by the unit tests only: Muffin can't drive the dummy driver's second output.

**Tooltips** (`1080p-tooltips`, hovering the calendar applet; `1080p-tooltips-glass.png` and `1080p-tooltips-theme.png` show both looks)
- The tooltip gets Vitrin's classes, the global corner radius and a transparent theme background, with a glass layer stacked right below it that matches its box, holds the backdrop and keeps its lens within three quarters of its height. Its padding shows the wallpaper rather than the theme color.
- Once the tooltip hides, its glass layer is gone.
- Turning Style tooltips off brings back the theme's tooltip: no classes, no layer, the theme's radius and color.

**Notifications** (`1080p-notifications`, with a critical notification so it stays up; `1080p-notifications-glass.png` and `1080p-notifications-theme.png` show both looks)
- The banner gets Vitrin's classes, the global corner radius, no theme background or border, and a glass layer stacked right below its bin that matches its box, holds the backdrop, fades with it and uses the same radius. Its padding shows the wallpaper rather than the theme color.
- Once the banner hides, its glass layer is gone and the hidden notification carries none of Vitrin's classes, so the notification list doesn't inherit them.
- Turning Style notifications off brings back the theme's banner: no classes, no layer, the theme's radius and background.
- Vitrin's real settings window opened on the Surfaces tab with Notifications picked shows a glass sample notification titled Vitrin, which follows a corner radius change, and closing the window removes it and clears the flag.
- A sample opened while another notification is up waits its turn, then shows without the notification sound and stays past the notification duration.
- The sample goes away while another window has focus, a real notification shows meanwhile, and the sample returns with the settings window's focus.
- The window opened on another tab, or with another surface picked, shows no sample; a killed window takes the sample with it and its flag is cleared; a stale flag shows nothing and is cleared when Vitrin starts.

**On-screen display** (`1080p-osd`, shown through Cinnamon's own OSD manager and held on screen while it is checked; `1080p-osd-glass.png` and `1080p-osd-theme.png` show both looks)
- The popup's box gets Vitrin's classes, the global corner radius, no theme background or border, and a level bar in Vitrin's colors (dark on a light backdrop), with a glass layer stacked right below the OSD window that matches the box, holds the backdrop and fades with it. Its padding shows the wallpaper rather than the theme color.
- Once the popup hides, its glass layer is gone.
- Turning the setting off brings back the theme's popup: no classes, no layer, the theme's radius, background and level colors.

**Alt-Tab switcher** (`1080p-alttab`, holding Alt and tapping Tab on a virtual keyboard; `1080p-alttab-glass.png`, `1080p-alttab-preview.png` and `1080p-alttab-theme.png` show the looks)
- With icons and thumbnails, both lists get Vitrin's classes, the global corner radius, half of it as padding, no theme background or border, and a glass layer right below each list in the switcher that matches its box and holds the backdrop. The selected window gets the highlight color with corners nested inside the list's, and the padding shows the wallpaper rather than the theme color.
- Releasing Alt leaves nothing behind in the UI group.
- With icons and window preview, the glass stays right below the icon list after the switcher adds its backdrop and window clones.
- Turning the setting off brings back the theme's switcher: no classes, no layer, the theme's radius and background.

**Presets** (`1080p-presets`, changing settings the way the settings window does: rewriting the file and telling Cinnamon)
- At the start, values that aren't a preset show Custom.
- Picking each preset sets all twelve values in the settings file, in the configuration, in the panel's glass and blur uniforms and in the pop-ups that follow the global style, and takes one write of the settings file.
- Changing one value switches to Custom, and setting it back brings the preset back. Picking Custom changes nothing.
- Custom values survive a restart, and values that match a preset are named when Vitrin starts.
- A settings file from 1.3.0 with surfaces that don't follow the global style turns them into custom styles, keeping their background.
- Vitrin's real settings window lists the presets with Custom last, applies a picked preset to its sliders at once, and switches to Custom as soon as a slider moves.
- It has the tabs Style, Surfaces and Behavior. Picking a surface shows only that surface, right below the picker whichever it is, with its background and corner radius only for a custom style and its glass settings only for a custom Molten Quartz style. The sample notification shows only while Notifications is picked.

**Surface matrix** (`1080p-matrix`, two decorated windows, every surface checked live after each change)
- Over the Molten Quartz and the theme color global background, each of pop-up menus, title bars, tooltips, notifications, the OSD and the Alt-Tab switcher goes through six states: off with Inherit, off with a custom Molten Quartz or theme color style, on with Inherit, and on with a custom Molten Quartz or theme color style. The states rotate, so every surface meets every state while the others are in different ones, and the panel switches on and off along the way.
- A surface that is off keeps the theme's look. One that is on takes the global background and corner radius when inheriting, and its own background, corner radius and lens width when custom.
- Title bars get glass only when their effective background is Molten Quartz; with the theme color, inherited or custom, they keep the theme's own title bar.
- The panel is styled only while switched on, with glass only over the Molten Quartz background.
- `tests/unit/lib.test.js` checks the same rules for every one of the 4,096 combinations of the six surfaces on or off and inheriting or custom, over both global and both custom backgrounds, with the panel on and off.

**Logs**
- No JavaScript errors or warnings from Vitrin's files, in Cinnamon's log or its error stack.
- No access to an already disposed object from Vitrin, such as disconnecting from a panel Cinnamon destroyed.

### Adding a check

Add a JavaScript helper to `JS_HELPERS` if the check needs new state, call it with `cin.eval(...)`, and record the result with `checks.check(name, ok, detail)`. Put the detail you'd need to debug a failure into the detail string. A check should fail on the old behavior. Confirm that by running it once against a copy of `src/` without the fix: run the scenario with `VITRIN_SRC` set to that copy, for example a `git archive` of the previous commit.

## Cinnamon 6.8

`make integration-6.8` runs the same scenarios and checks against Cinnamon 6.8, inside a Docker container, so the machine itself can stay on 6.6.

- `tests/integration/cinnamon-6.8/Dockerfile` builds the image from the official `linuxmintd/mint27-amd64` image, which already uses Linux Mint's `adrien` repository, where Cinnamon 6.8 ships. It adds Cinnamon, `mint-artwork` (so the defaults match a Mint desktop, including the Mint-Y-Dark-Aqua theme), the Mint themes and icons, Xorg with the dummy driver, and the Python and ImageMagick tools the harness uses. It also adds stand-in Firefox and Terminal launchers and pins them like Cinnamon 6.6 does, so the panels in both screenshot sets hold the same buttons. The first build downloads about 3 GB.
- `entrypoint.sh` starts a private system D-Bus, which Cinnamon 6.8 needs at startup, then runs `run.py` as an unprivileged user with the repository mounted at `/vitrin`.
- Screenshots go to `tests/integration/out-6.8/`, set through the `VITRIN_OUT` variable, so they don't overwrite the 6.6 ones.
- `make integration-6.8 SCENARIOS="1080p-glass 1080p-white"` runs some scenarios.

The harness works on both versions: it reaches the extension's module through `extension.module` where `getModuleByIndex()` no longer exists, reads panel sizes with `get_width()` and `get_height()`, reads settings from Cinnamon's memory because 6.8 saves them to disk with a delay, and sets `XDG_SESSION_TYPE=x11`, which 6.8's window manager requires. It enables Vitrin only once Cinnamon's run state is `RUNNING`: until then 6.8 covers the screen with a black startup shroud, and on a machine without the background daemon, such as the container, that lasts four seconds. `CINNAMON_2D=1` keeps 6.8 from showing its software-rendering notification over the screenshots; 6.6 ignores it.

## The package

`make integration-deb` checks the `.deb` the way a user installs it. It builds the package with `scripts/deb.sh`, then, in the Cinnamon 6.8 container, `package-test.sh` signs a repository of it with a throwaway key through `scripts/apt.py` (the same script that publishes the real one), installs `vitrin` from it with `apt`, which verifies the signature, and runs `1080p-glass` on the installed copy. `VITRIN_SYSTEM=1` makes the harness skip its usual link into `~/.local/share/cinnamon/extensions`, and the extra check `loaded-from-package` confirms Cinnamon loaded Vitrin from `/usr/share/cinnamon/extensions/vitrin`. Screenshots go to `tests/integration/out-deb/`.

## Previews

`tests/integration/preview.py` boots the same isolated session with Vitrin's default settings and saves three images, without running any checks:

| Name | Image | Content |
|---|---|---|
| `bar` | `spice/screenshot.png` | The panel over the striped wallpaper, for the Spices page |
| `neon` | `docs/screenshot-neon.png` | The panel over the synthwave wallpaper |
| `menu` | `docs/screenshot-menu.png` | The panel with the home menu open over the striped wallpaper, at 2×, beside a terminal with a glass title bar showing only the output of `toilet VITRIN --font future \| lolcat` (seeded, so the colors never change). It is the only preview with title bars on, and it runs Cinnamon's settings daemon so window frames are 2× like on a real desktop |

```sh
tests/integration/preview.py          # all three, about 25 seconds
tests/integration/preview.py menu     # one
```

The menu preview shows the name "John Doe" instead of the account's real name, and the script fails rather than save an image with any other name. The wallpapers are drawn by `tests/integration/showcase.py`.
