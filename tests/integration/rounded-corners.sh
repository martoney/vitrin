#!/bin/sh
set -eu
COMMIT=d9f042208fcacb022238e25a8ad4c56a6f82a0be
UUID=RoundedCorners@klangman
out=${1:-$(dirname "$0")/../../build/$UUID}
[ -f "$out/.commit" ] && [ "$(cat "$out/.commit")" = $COMMIT ] && exit 0
base=https://raw.githubusercontent.com/linuxmint/cinnamon-spices-extensions/$COMMIT/$UUID/files/$UUID
rm -rf "$out"
mkdir -p "$out/6.0"
for file in metadata.json icon.png 6.0/corner.glsl 6.0/corner.js 6.0/CustomWidgets.py 6.0/effect_base.js \
            6.0/extension.js 6.0/settings-schema.json 6.0/shadow.glsl; do
    curl -fsSL -o "$out/$file" "$base/$file"
done
echo $COMMIT > "$out/.commit"
