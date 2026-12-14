#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
image=../SlideStudio-2.2.0-x86_64.AppImage
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PIP_NO_INDEX=1 XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/state"
export QT_QPA_PLATFORM=offscreen XDG_DATA_HOME="$tmp/test data"
for mode in --smoke-test --doctor --render-check; do
    "$image" --appimage-extract-and-run "$mode"
done
