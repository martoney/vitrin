# Vitrin agent guide

Vitrin is a Cinnamon 6.6 and 6.8 extension that restyles panels, pop-up menus and window previews as floating, rounded glass ("Molten Quartz"). It ships as GitHub releases and an APT package, and stays ready for Cinnamon Spices. This file holds the rules every change follows; [CONTRIBUTING.md](CONTRIBUTING.md) covers issues and pull requests, and [tests/README.md](tests/README.md) the test suites.

## Layout

- `src/` is the extension exactly as it ships: `metadata.json`, `icon.png` and `po/vitrin.pot` at the top, and the code in `src/6.6/`: `extension.js` (Cinnamon integration), `lib.js` (pure helpers, unit-tested), `shaders.js` (GLSL), `settings-schema.json`. Cinnamon loads the highest version folder that isn't newer than itself.
- `spice/` holds the Spices page files. `make spice SPICES=<checkout>` assembles the spice into a cinnamon-spices-extensions checkout.
- `docs/` is the user guide, published with GitHub Pages; `docs/settings.md` documents every setting.
- `tests/unit/`, `tests/integration/` (virtual desktops and preview rendering).
- `scripts/release.py` releases a version and can submit one to Spices; `CHANGELOG.md` holds the notes. `scripts/spices-check.sh` runs the Spices repository's checks, pinned to the commits named at its top; raise those pins to pick up new Spices rules.
- `scripts/deb.sh` builds the `.deb`, which installs the extension into `/usr/share/cinnamon/extensions/vitrin`. `scripts/apt.py` builds the signed APT repository, and `.github/workflows/pages.yml` publishes it with `docs/` on GitHub Pages.

## Working a change

1. **Reproduce** the problem the way a user hits it, on Cinnamon. For a feature, see what Cinnamon does today where it goes.
2. **Fix the cause** with the smallest change that removes it, in the shared function all callers go through.
3. **Prove it** with a check that fails without the fix: a unit test for `lib.js` logic, an integration check for anything Cinnamon draws or does. Run the new check once against the old code to see it fail.
4. **Protect the look.** A refactor or performance change must not change a pixel: run the integration suite on the previous commit and on yours, and compare the screenshots in `tests/integration/out/`. Only the clock may differ.
5. **Hand off** with `make test` passing, and what you ran and saw.

## Product decisions

A new setting, a changed default, a different look, wording in the settings window, or anything that changes behavior for everyone is a product decision. The maintainer makes it before the code is written. Ask the person you work with, or for outside contributors, use an `accepted` feature request. When unsure, ask before building.

## Always-on rules

**Cinnamon and Spices**
- Support Cinnamon 6.6 and 6.8 from the one code folder, `src/6.6/`. Where 6.8 changed an API, detect what exists at runtime, never the version number. What 6.8 changed for Vitrin:
  - A panel is an `St.Widget` (`panel.actor === panel`) that lays out its three boxes in its own `vfunc_allocate`: it has no `allocate` signal, ignores padding, and never sizes other children. Vitrin sizes its layer on `notify::allocation` and insets the boxes with inline CSS margins, since St reapplies theme margins on every restyle.
  - `panel.height` is a deprecated getter that returns the zone size. Read panel sizes with `get_width()` and `get_height()`; the zone size is `heightForZones`.
  - `Clutter.Actor.allocate()` takes no flags; pass them only where Cinnamon gave some.
  - `PopupMenu.getPanel()` returns the panel instead of its actor.
  - Wallpapers live in a background group inside the window group, from `global.get_background_actors()`.
  - Settings reach disk after a short delay, and `updateSetting` payloads are parsed as JSON.
- Glass title bars live inside each window's surface actor (the child whose content is a `Meta.ShapedTexture`), so the Rounded Corners extension's effects clip them without either extension knowing the other. Never move, remove or reorder another extension's effects or actors. A title bar that can't be seen has no layer at all: culling destroys it.
- Keep the code acceptable to Cinnamon Spices: `make validate` runs Spices' `validate-spice` and its pattern checker for every supported Cinnamon version. The only findings allowed are `require_usage` and `global_background_actor` on 6.8, from the fallbacks 6.6 needs; anything new fails.
- Modules share code through top-level `var` and `function` declarations, never `module.exports`. `extension.js` loads them with `getCurrentExtension().imports` where Cinnamon has it, and `require()` otherwise.
- No synchronous I/O: no file, network, subprocess or D-Bus calls that block. Use async Gio calls.
- Never write to the extension's install directory. Runtime files go to `GLib.get_user_runtime_dir()`.
- Never download or execute code at runtime.
- Every signal, timer and patch made in `enable()` is undone in `disable()`. Disabling restores panels and pop-ups exactly.
- Wrap prototypes without breaking other extensions: on disable, only remove a patch that is still on top, and leave a pass-through otherwise.
- Use named return values: `GLib.SOURCE_REMOVE`, `GLib.SOURCE_CONTINUE`, `Clutter.EVENT_STOP`, `Clutter.EVENT_PROPAGATE`.

**Code**
- Follow the patterns of the surrounding code. Keep it simple; no abstractions for a single use.
- No code comments.
- No new dependencies.
- Logic that doesn't need Cinnamon goes in `lib.js`, with unit tests.
- Keep per-frame and per-event work small. Cache what doesn't change, and skip work while nothing is visible.

**Text**
- US English everywhere.
- The glass is called Molten Quartz. Never use "Liquid Glass" or other Apple naming.
- A changed setting updates `src/6.6/settings-schema.json`, `src/po/vitrin.pot` (regenerate it with the Spices repository's `cinnamon-spices-makepot`), `docs/settings.md` and `spice/README.md`.
- A user-visible change adds a line under `## Unreleased` in `CHANGELOG.md`, written for users.
- Never edit the version in `src/metadata.json` or a version heading in `CHANGELOG.md` by hand. `make release` changes both, tags, packages and publishes. `make validate` fails when they disagree.

**Tests and environment**
- Integration tests run on private X servers. Don't leave test Xorg processes running.
- Don't touch the user's running desktop (`make install`, D-Bus calls to Cinnamon) unless the person you work with asks for it.
- Temporary files go under `/tmp`.
- Preview images never show personal data. `tests/integration/preview.py` replaces the account name and fails on any other name.
- Don't commit, push or change GitHub settings unless asked.

## Validation

```sh
make unit          # lib.js
make validate      # the Spices repository's checks
make integration   # every scenario on this machine's Cinnamon, about seven minutes
make integration-6.8  # every scenario on Cinnamon 6.8, in Docker
make integration-deb  # the .deb installed with apt, in Docker
make test          # all of the above
```
