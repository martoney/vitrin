#!/bin/sh
set -e
mkdir -p /run/dbus
dbus-daemon --system --fork
exec setpriv --reuid=ubuntu --regid=ubuntu --init-groups env HOME=/home/ubuntu tests/integration/run.py "$@"
