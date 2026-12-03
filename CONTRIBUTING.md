# Contributing to Vitrin

## Before you start

Every pull request links an issue, and which issue depends on the change.

- **Bug fix.** Open a [bug report](https://github.com/martoney/vitrin/issues/new?template=bug_report.yml), or find the existing one, and put `Fixes #N` in the pull request description. You don't need to wait for anyone.
- **New feature, or a change to how something looks or behaves.** Open a [feature request](https://github.com/martoney/vitrin/issues/new?template=feature_request.yml) and wait until the maintainer labels it `accepted`. Write it in a few sentences of your own: what you were trying to do, what got in your way, what you'd want instead.

Pull requests that only change documentation, tests or translations don't need an issue. Any other pull request without a linked bug report or accepted feature request is closed.

**What counts as a feature request?** Anything where two reasonable people could disagree about whether it should exist or how it should behave. Vitrin is mostly about looks, so that covers a lot: a new setting, a changed default, a different shape, color, shadow or animation, a widget styled differently, wording or grouping in the settings window, anything that turns behavior on or off for everyone.

A bug is a crash, an error in the log, something that doesn't do what it plainly says, a look that breaks on a theme or layout, or a performance fix that keeps the look and behavior identical.

Not sure which one it is? Open a feature request and ask.

## Getting started

You need Cinnamon 6.6 or 6.8. The tests also run Vitrin on Cinnamon 6.8 in a Docker container, so you can check both versions from either.

```sh
git clone https://github.com/martoney/vitrin.git
cd vitrin
make install
```

`make install` copies `src/` into `~/.local/share/cinnamon/extensions/vitrin` and reloads the extension. Enable Vitrin once in **System Settings → Extensions**; after that, every `make install` reloads it in place.

| Command | What it does |
|---|---|
| `make install` | Install and reload on your desktop |
| `make unit` | Unit tests (Node 18+) |
| `make validate` | The Spices repository's own `validate-spice` script |
| `make integration` | Integration tests on isolated virtual desktops, on this machine's Cinnamon |
| `make integration-6.8` | The same tests on Cinnamon 6.8, in a Docker container |
| `make integration-deb` | Install the `.deb` with apt in the 6.8 container and test that copy |
| `make test` | All of the above |
| `make deb` | Build the package, `build/vitrin_<version>_all.deb` |
| `make screenshot` | Re-render the README and Spices previews |
| `make submit` | Send a version to Cinnamon Spices (maintainer only, see *Releases*) |
| `make release` | Tag and publish a version Spices has merged (maintainer only) |

The integration tests need `xserver-xorg-video-dummy`, `python3-gi`, `python3-pil` and ImageMagick. They never touch your own desktop. [tests/README.md](tests/README.md) explains how they work and what each scenario checks.

## Project structure

```
src/                 The extension, exactly as it ships
  metadata.json, icon.png, po/vitrin.pot
  6.6/               Code for Cinnamon 6.6 and newer
    extension.js     Panels, pop-up menus, glass, adaptive glyphs
    lib.js           Pure helpers (geometry, generated stylesheets), unit-tested
    shaders.js       GLSL for the glass, the blur and rounded thumbnails
    settings-schema.json
spice/               Spices page files: info.json, README.md, screenshot.png
docs/                User guide, published at https://martoney.github.io/vitrin/
tests/               Unit tests, integration tests, preview rendering
```

[AGENTS.md](AGENTS.md) has the rules every change follows. Read it whether or not you use an AI agent.

## Before submitting

- `make test` passes: unit tests, validation and every integration scenario, on Cinnamon 6.6 and 6.8.
- A fix comes with a check that fails without it. A new integration check is confirmed to fail on the old code.
- A changed setting updates `src/6.6/settings-schema.json`, the translation template `src/po/vitrin.pot`, the [Settings page](docs/settings.md) and `spice/README.md`.
- A user-visible change adds a line under `## Unreleased` in `CHANGELOG.md`.

## Pull requests

A pull request is a handoff: the reviewer must be able to understand the intended behavior, judge the risk and verify the result without redoing your work. Keep it focused; unrelated cleanups go in their own pull request. The [pull request template](.github/PULL_REQUEST_TEMPLATE.md) asks for:

- **What and why.** The story of the change in plain words: what was wrong as a user saw it, what they see now, and why this way. Not a walk through the diff.
- **Validation.** The exact commands you ran and their results. A command name without a result is not evidence.
- **Live run.** Vitrin runs inside Cinnamon, so tests are not enough: install your branch with `make install` on a real Cinnamon 6.6 or 6.8 desktop and use what you changed. Say which theme, panel layout and scaling you used and what you saw.
- **Visual evidence.** A change to the look needs before and after screenshots, and a short recording for animations. Light and dark wallpapers both matter when colors or adaptation change. Attach them to the pull request description; don't commit them.
- **Measurements.** A claim about performance needs before and after numbers.
- **Known problems: none.** A pull request is ready when you know of no problem in it. A case you noticed while building is checked and fixed in the same pull request.

## Changelog

Every user-visible change adds a line under `## Unreleased` in [CHANGELOG.md](CHANGELOG.md), in the same pull request. Write it for users: what they notice, not how it was done.

## Releases

Vitrin is published through [Cinnamon Spices](https://cinnamon-spices.linuxmint.com). Code changes go to this repository, not to the Spices repository. Translations are welcome in either place; ones made in the Spices repository are brought back here on every release.

A version exists once Spices has merged it, so a release has two steps. Until the merge, this repository has no tag, GitHub release or version bump for it, however long the review takes. Both run from a clean `main`, with a clean checkout of the maintainer's fork of `cinnamon-spices-extensions`.

**1. Submit.**

```sh
make submit VERSION=1.2.0 SPICES=../cinnamon-spices-extensions
```

This copies new translations from the Spices checkout into `src/po/` and runs `make test`. It then commits the spice, with version 1.2.0 in its `metadata.json` and the `Unreleased` notes, on the branch `vitrin-1.2.0` in the Spices checkout. Nothing else changes in this repository: `src/metadata.json` keeps the last released version, and nothing is tagged or published. Push the branch to the fork and open the pull request to `linuxmint/cinnamon-spices-extensions`. For review changes, run `make submit` again: it adds a commit to the same branch, and the pull request updates. `BRANCH=name` picks a different branch.

**2. Release, after Spices has merged the pull request.**

```sh
GITHUB_TOKEN=... make release VERSION=1.2.0 SPICES=../cinnamon-spices-extensions
```

This fetches the Spices repository and refuses unless its `vitrin` folder is exactly the spice built from this checkout as 1.2.0, apart from translations. It then copies those translations, runs `make test`, moves the `Unreleased` notes under `## 1.2.0 - <date>`, sets the version in `src/metadata.json`, commits `Release 1.2.0`, tags `v1.2.0`, builds `vitrin_1.2.0_all.deb`, pushes, publishes the GitHub release with the same notes and the `.deb` attached, and runs the Pages workflow. `scripts/release.py release 1.2.0 --spices DIR --dry-run` does everything except pushing, publishing and the workflow. The token needs write access to the repository's contents and actions.

The Pages workflow, `.github/workflows/pages.yml`, publishes the user guide and the APT repository together at `https://martoney.github.io/vitrin/`. It runs on every push to `main` and after a release. `scripts/apt.py` downloads the `.deb` of every published release, indexes them and signs the index with the key in the repository secret `APT_SIGNING_KEY`. Users trust that key once, so losing it means every user has to add a new one: keep the offline backup safe, and never replace the secret with another key without telling users.

Never edit the version by hand: `make validate` fails when `src/metadata.json` and `CHANGELOG.md` disagree.

## Not a developer?

You can still help:

- Report bugs. Your Cinnamon version, theme, panel layout and a screenshot make a report easy to act on. Please write in English; machine translation is fine.
- Try Vitrin on other themes, scaling factors and graphics hardware.
- Translate the settings: copy `src/po/vitrin.pot` to `src/po/<language>.po`, translate it with a tool such as Poedit, and open a pull request.
- Suggest features with a [feature request](https://github.com/martoney/vitrin/issues/new?template=feature_request.yml).

## Questions?

Ask in [Q&A discussions](https://github.com/martoney/vitrin/discussions/categories/q-a).
