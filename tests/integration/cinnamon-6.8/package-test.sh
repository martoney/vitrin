#!/bin/sh
set -eu
debs=$1
shift
export GNUPGHOME="$(mktemp -d)"
gpg --batch --passphrase '' --quick-gen-key 'Vitrin test key' rsa3072 sign never 2>/dev/null
APT_SIGNING_KEY="$(gpg --armor --export-secret-keys)" python3 scripts/apt.py /srv/apt --debs "$debs"
gpgconf --kill all
rm -rf "$GNUPGHOME"
unset GNUPGHOME

echo 'deb [signed-by=/srv/apt/vitrin.asc] file:/srv/apt ./' > /etc/apt/sources.list.d/vitrin.list
only="-o Dir::Etc::SourceList=/etc/apt/sources.list.d/vitrin.list -o Dir::Etc::SourceParts=-"
apt-get $only -qq update
apt-get $only -qq install -y vitrin >/dev/null
test -f /usr/share/cinnamon/extensions/vitrin/6.6/extension.js
exec vitrin-tests "$@"
