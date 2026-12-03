#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
out=$(realpath "${1:-build}")
read -r version cinnamon <<EOF
$(python3 -c "import json; m = json.load(open('src/metadata.json')); print(m['version'], min(m['cinnamon-version'], key=lambda v: tuple(map(int, v.split('.')))))")
EOF

root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
ext=$root/usr/share/cinnamon/extensions/vitrin
doc=$root/usr/share/doc/vitrin
mkdir -p "$ext" "$doc" "$root/DEBIAN"
tar -C src --exclude=__pycache__ --exclude=po -c . | tar -C "$ext" -x
for po in src/po/*.po; do
    [ -e "$po" ] || continue
    mo=$root/usr/share/locale/$(basename "$po" .po)/LC_MESSAGES
    mkdir -p "$mo"
    msgfmt -o "$mo/vitrin.mo" "$po"
done

cat > "$doc/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Vitrin
Source: https://github.com/martoney/vitrin

Files: *
Copyright: 2026 martoney
License: GPL-3.0-or-later
 This program is free software: you can redistribute it and/or modify it
 under the terms of the GNU General Public License as published by the Free
 Software Foundation, either version 3 of the License, or (at your option)
 any later version.
 .
 On Debian systems, the complete text of the GNU General Public License
 version 3 can be found in /usr/share/common-licenses/GPL-3.
EOF

cat > "$root/DEBIAN/control" <<EOF
Package: vitrin
Version: $version
Architecture: all
Maintainer: martoney <203825398+martoney@users.noreply.github.com>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: cinnamon (>= $cinnamon)
Section: x11
Priority: optional
Homepage: https://martoney.github.io/vitrin/
Description: floating glass panels and pop-up menus for Cinnamon
 Vitrin restyles Cinnamon's panels, pop-up menus and window previews as
 floating, rounded glass, with an optional Molten Quartz background.
 .
 After installing, enable Vitrin in System Settings > Extensions.
EOF

chmod -R u=rwX,go=rX "$root"
mkdir -p "$out"
dpkg-deb --root-owner-group -Zxz --build "$root" "$out/vitrin_${version}_all.deb" >/dev/null
echo "$out/vitrin_${version}_all.deb"
