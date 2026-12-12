#!/usr/bin/env bash
set -euo pipefail
base="$(dirname "$(readlink -f "$0")")/../share/slidestudio"
wheel="$base/slidestudio-1.5.0-py3-none-any.whl"
data="${XDG_DATA_HOME:-$HOME/.local/share}/slidestudio"
envdir="$data/app-1.5"
mkdir -p "$data"
exec 9>"$data/setup-1.5.lock"
flock 9
fingerprint=$(sha256sum "$wheel" "$base/runtime.lock" | sha256sum | cut -d' ' -f1)
site="$envdir/lib/python3.12/site-packages"
if [[ ${1:-} == --doctor ]]; then
    echo "SlideStudio 1.5 • session ${XDG_SESSION_TYPE:-unknown} • platform ${QT_QPA_PLATFORM:-automatic}"
    df -h "$data"
    failed=0
    for tool in python3.12 ffmpeg ffprobe; do
        command -v "$tool" || { echo "Missing $tool"; failed=1; }
    done
    for tool in libreoffice pdflatex gst-launch-1.0; do
        command -v "$tool" || echo "Optional tool unavailable: $tool"
    done
    if [[ -x "$envdir/bin/python" ]]; then
        "$envdir/bin/python" -m pip check || failed=1
        "$envdir/bin/python" -c 'import av, pptx, numpy, pypdfium2, slidestudio.studio; from slidestudio.acceleration import devices; print("DRM devices",devices())' || failed=1
    else
        echo "Application environment has not been set up."
        failed=1
    fi
    if (( failed )); then echo "Run slidestudio-professional --repair after installing missing system dependencies."; fi
    exit "$failed"
fi
repair=false
if [[ -f "$envdir/installed" ]]; then
    for file in PySide6/QtWidgets.abi3.so av/__init__.py numpy/__init__.py pptx/__init__.py pypdfium2/__init__.py slidestudio/studio.py; do
        if [[ ! -s "$site/$file" ]]; then repair=true; break; fi
    done
fi
if [[ ${1:-} == --repair ]]; then repair=true; shift; fi
if $repair || [[ ! -x "$envdir/bin/slidestudio" || ! -f "$envdir/installed" || "$(cat "$envdir/installed" 2>/dev/null || true)" != "$fingerprint" ]]; then
    echo 'Setting up SlideStudio Professional 1.5. Internet is needed for the core packages.'
    trap 'echo "Setup interrupted. Check internet and disk space, then run slidestudio-professional --repair" >&2' ERR
    python3.12 -m venv "$envdir"
    pip=("$envdir/bin/python" -m pip --disable-pip-version-check)
    extra=()
    if $repair; then extra+=(--force-reinstall); fi
    "${pip[@]}" install --only-binary=:all: --require-hashes "${extra[@]}" -r "$base/runtime.lock"
    "${pip[@]}" install --no-index --no-deps --force-reinstall "$wheel"
    "${pip[@]}" check
    "$envdir/bin/python" -c 'import av, pptx, pypdfium2, slidestudio.studio'
    printf '%s\n' "$fingerprint" >"$envdir/installed.new"
    mv -f "$envdir/installed.new" "$envdir/installed"
    trap - ERR
fi
for example in beamer-example signal-example; do
    if [[ ! -e "$data/$example" ]]; then
        staging=$(mktemp -d "$data/example.XXXXXXXX")
        cp -r "$base/$example/." "$staging/"
        mv -T "$staging" "$data/$example"
    fi
done
exec 9>&-
exec "$envdir/bin/slidestudio" "$@"
