#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
SPICES_COMMIT=020f5bd60f88c9244ef730dbcbc4cd3f3082712f
CHECKER_COMMIT=f54e78132dda274254ab8cc5097386e79fa0c474
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
repo=$tmp/spices
make -s spice SPICES="$repo" >/dev/null

curl -fsSL -o "$repo/validate-spice" https://raw.githubusercontent.com/linuxmint/cinnamon-spices-extensions/$SPICES_COMMIT/validate-spice
(cd "$repo" && python3 validate-spice vitrin)

curl -fsSL https://codeload.github.com/linuxmint/github-actions/tar.gz/$CHECKER_COMMIT \
    | tar -xz -C "$tmp" --strip-components=1 github-actions-$CHECKER_COMMIT/pattern-checker
mv "$repo/vitrin" "$tmp/vitrin"
git -C "$repo" init -q
commit() { git -C "$repo" -c user.name=vitrin -c user.email=vitrin@localhost commit -q --allow-empty -m "$1"; }
commit base
mv "$tmp/vitrin" "$repo/vitrin"
git -C "$repo" add vitrin
commit vitrin

status=0
for version in $(python3 -c "import json; print(*json.load(open('src/metadata.json'))['cinnamon-version'])"); do
    out=$(cd "$repo" && python3 "$tmp/pattern-checker/pr_scanner.py" --cinnamon-version "$version" HEAD~1..HEAD | sed 's/\x1b\[[0-9;]*m//g') || true
    echo "$out" | grep -q '^Found [1-9][0-9]* changed files' || { echo "$out"; echo "Spices pattern check did not run"; exit 1; }
    unexpected=$(echo "$out" | sed -n 's/^\[[A-Z]*\] //p' | grep -vx -e require_usage -e global_background_actor || true)
    if [ -n "$unexpected" ]; then
        echo "$out"
        echo "Spices pattern check, Cinnamon $version: $(echo $unexpected)"
        status=1
    else
        echo "Spices pattern check, Cinnamon $version: no findings beyond the 6.6 fallbacks"
    fi
done
exit $status
