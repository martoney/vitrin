Fixes #

<!-- `Fixes #N` for a bug report or an accepted feature request, `Part of #N` for one piece of an accepted feature request. Documentation, test and translation changes need no issue. See CONTRIBUTING.md. -->

## What and why

<!-- What was wrong as a user saw it, what they see now, and why this way. Not a walk through the diff. -->

## Validation

<!-- The exact commands and their results, e.g. the `make test` summary. For a fix: the check that fails without it. -->

## Live run

<!-- After `make install` on a real Cinnamon 6.6 or 6.8 desktop: theme, panel layout, scaling, what you did and what you saw. -->

## Visual evidence

<!-- Before and after screenshots for any change to the look, a recording for animations. Attach them here; don't commit them. Write "No visual change" otherwise. -->

## Checklist

- [ ] `make test` passes
- [ ] A changed setting also updates `src/po/vitrin.pot`, `docs/settings.md` and `spice/README.md`
- [ ] Performance claims include before and after measurements
- [ ] I know of no problem left in this change
