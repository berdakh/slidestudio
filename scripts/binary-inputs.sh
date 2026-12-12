#!/usr/bin/env bash
# Reuse a verified build cache or fetch from the upstream projects.
set -euo pipefail
cache="${SLIDESTUDIO_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/slidestudio-build}"
mkdir -p "$cache"
fetch() {
    local path="$cache/$1" url=$2 hash=$3
    if [[ ! -f "$path" ]]; then
        curl --proto '=https' --proto-redir '=https' -fL --retry 2 "$url" -o "$path.partial"
        echo "$hash  $path.partial" | sha256sum -c -
        mv "$path.partial" "$path"
    fi
    echo "$hash  $path" | sha256sum -c -
}
fetch python.tar.gz 'https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.12.16%2B20261201-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz' 9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617
if [[ ${BUILD_APPIMAGE:-0} == 1 ]]; then
    fetch runtime-x86_64 'https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64' 617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46
fi
