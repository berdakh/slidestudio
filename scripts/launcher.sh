#!/usr/bin/env bash
set -euo pipefail
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
export PYTHONNOUSERSITE=1
base="$(dirname "$(readlink -f "$0")")/../share/slidestudio"
wheel="$base/slidestudio-2.2.0-py3-none-any.whl"
data="${XDG_DATA_HOME:-$HOME/.local/share}/slidestudio"
envdir="$data/app-2.2.0"
runtime="$data/cpython-3.12.16"
mkdir -p "$data"
exec 9>"$data/setup-2.2.0.lock"
flock 9
fingerprint=$(sha256sum "$wheel" "$base/runtime.lock" | cut -d" " -f1 | sha256sum | cut -d' ' -f1)
site="$envdir/lib/python3.12/site-packages"
if [[ ${1:-} == --doctor ]]; then
    if [[ -r "$base/GIT_COMMIT" ]]; then echo "Git commit $(cat "$base/GIT_COMMIT")"; fi
    echo "SlideStudio 2.2.0 • session ${XDG_SESSION_TYPE:-unknown} • platform ${QT_QPA_PLATFORM:-automatic}"
    df -h "$data"
    failed=0
    for tool in "$runtime/bin/python3.12" ffmpeg ffprobe; do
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
if [[ ! -x "$runtime/bin/python3.12" || ${1:-} == --repair ]]; then
    staging=$(mktemp -d "$data/runtime.XXXXXXXX")
    trap 'rm -rf "$staging"' EXIT
    tar -xzf "$base/python.tar.gz" -C "$staging"
    "$staging/python/bin/python3.12" -I -c 'import ssl, venv, ensurepip'
    if [[ -e "$runtime" ]]; then mv "$runtime" "$staging/old"; fi
    mv "$staging/python" "$runtime"
    rm -rf "$staging"
    trap - EXIT
fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    echo "SlideStudio needs FFmpeg. On Pop!_OS run sudo apt install ffmpeg" >&2
    exit 1
fi
repair=false
if [[ -f "$envdir/installed" ]]; then
    for file in PySide6/QtWidgets.abi3.so av/__init__.py numpy/__init__.py pptx/__init__.py pypdfium2/__init__.py slidestudio/studio.py; do
        if [[ ! -s "$site/$file" ]]; then repair=true; break; fi
    done
fi
if [[ ${1:-} == --repair ]]; then repair=true; shift; fi
if $repair || [[ ! -x "$envdir/bin/slidestudio" || ! -f "$envdir/installed" || "$(cat "$envdir/installed" 2>/dev/null || true)" != "$fingerprint" ]]; then
    echo 'Setting up SlideStudio Professional 2.2.0. Installing bundled packages offline.'
    trap 'echo "Setup interrupted. Check disk space and installation files, then run slidestudio-professional --repair" >&2' ERR
    "$runtime/bin/python3.12" -I -m venv "$envdir"
    pip=("$envdir/bin/python" -m pip --disable-pip-version-check)
    extra=()
    if $repair; then extra+=(--force-reinstall); fi
    "${pip[@]}" install --no-index --find-links "$base/wheels" --only-binary=:all: --require-hashes "${extra[@]}" -r "$base/runtime.lock"
    "${pip[@]}" install --no-index --no-deps --force-reinstall "$wheel"
    "${pip[@]}" check
    "$envdir/bin/python" -c 'import av, pptx, pypdfium2, slidestudio.studio'
    printf '%s\n' "$fingerprint" >"$envdir/installed.new"
    mv -f "$envdir/installed.new" "$envdir/installed"
    trap - ERR
fi
exec 9>&-
exec "$envdir/bin/python" -m slidestudio "$@"
