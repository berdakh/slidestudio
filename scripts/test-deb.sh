#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
deb=../SlideStudio-1.7.0-amd64.deb
test "$(dpkg-deb -f "$deb" Version)" = '1.7.0'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dpkg-deb -x "$deb" "$tmp"
if [[ -n ${GITHUB_SHA:-} ]]; then test "$(cat "$tmp/usr/share/slidestudio/GIT_COMMIT")" = "$GITHUB_SHA"; fi
unset PYTHONPATH
export PIP_NO_INDEX=1
export XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/state"
export QT_QPA_PLATFORM=offscreen XDG_DATA_HOME="$tmp/test data"
"$tmp/usr/bin/slidestudio-professional" --smoke-test
PIP_NO_INDEX=1 "$tmp/usr/bin/slidestudio-professional" --smoke-test
PIP_NO_INDEX=1 "$tmp/usr/bin/slidestudio-professional" --render-check

"$tmp/usr/bin/slidestudio-professional" --doctor
target="$XDG_DATA_HOME/slidestudio/app-1.7.0/lib/python3.12/site-packages/pptx/__init__.py"
test -s "$target"
mv "$target" "$tmp/removed"
"$tmp/usr/bin/slidestudio-professional" --smoke-test
test -s "$target"
entry="$tmp/usr/share/applications/slidestudio-professional.desktop"
grep -qx 'Icon=slidestudio' "$entry"
grep -qx 'StartupWMClass=slidestudio-professional' "$entry"
grep -qx 'Terminal=false' "$entry"
test -s "$tmp/usr/share/icons/hicolor/scalable/apps/slidestudio.svg"
