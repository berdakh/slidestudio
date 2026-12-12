#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
deb=../SlideStudio-1.5-amd64.deb
test "$(dpkg-deb -f "$deb" Version)" = '1.5.0'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dpkg-deb -x "$deb" "$tmp"
unset PYTHONPATH
export XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/state"
export QT_QPA_PLATFORM=offscreen XDG_DATA_HOME="$tmp/test data"
"$tmp/usr/bin/slidestudio-professional" --smoke-test
test -f "$XDG_DATA_HOME/slidestudio/beamer-example/manifest.json"
PIP_NO_INDEX=1 "$tmp/usr/bin/slidestudio-professional" --smoke-test
test -s "$XDG_DATA_HOME/slidestudio/signal-example/manifest.json"
PIP_NO_INDEX=1 "$tmp/usr/bin/slidestudio-professional" --render-check

"$tmp/usr/bin/slidestudio-professional" --doctor
target="$XDG_DATA_HOME/slidestudio/app-1.5/lib/python3.12/site-packages/pptx/__init__.py"
test -s "$target"
mv "$target" "$tmp/removed"
"$tmp/usr/bin/slidestudio-professional" --smoke-test
test -s "$target"
