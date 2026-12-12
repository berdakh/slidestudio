#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
for app in python3.12 ffmpeg ffprobe; do
 command -v "$app" >/dev/null || { echo "Missing $app. See README.md"; exit 1; }
done
python3.12 -m venv .venv
.venv/bin/python -m pip install '.[test]'
dest="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dest"
if [ ! -e "$dest/slidestudio.desktop" ]; then
 sed "s|^Exec=.*|Exec=\"$PWD/.venv/bin/slidestudio\"|" scripts/slidestudio.desktop > "$dest/slidestudio.desktop"
fi
echo 'Launch with .venv/bin/slidestudio'
