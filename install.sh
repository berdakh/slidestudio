#!/usr/bin/env bash
# Install exactly the checked-out commit. Fetching is deliberately a separate step.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
commit=$(git rev-parse --verify HEAD)
marker=/usr/share/slidestudio/GIT_COMMIT
installed=unknown
if [[ -r $marker ]]; then read -r installed <"$marker"; fi
printf 'Debian installation  %s\nCheckout             %s\n' "$installed" "$commit"
if [[ $installed =~ ^[0-9a-f]{40}$ ]] && git cat-file -e "$installed^{commit}" 2>/dev/null; then
    git log --oneline "$installed..$commit"
fi
case ${1:-} in
    --shortcut)
        desktop=$(xdg-user-dir DESKTOP 2>/dev/null || printf '%s' "$HOME/Desktop")
        entry=/usr/share/applications/slidestudio-professional.desktop
        [[ -f $entry ]] || { echo "Run ./install.sh first." >&2; exit 1; }
        [[ -n $desktop && $desktop != "$HOME" && $desktop != "$HOME/" ]] || { echo "Desktop folder disabled." >&2; exit 1; }
        mkdir -p "$desktop"
        target="$desktop/slidestudio-professional.desktop"
        if [[ -e $target || -L $target ]]; then
            echo "Existing shortcut left unchanged: $target"
            exit 0
        fi
        install -m755 "$entry" "$target"
        gio set "$target" metadata::trusted true 2>/dev/null || echo "Right-click the icon and choose Allow Launching if prompted."
        echo "Shortcut created at $target"
        exit 0 ;;
    --status) git status -sb; exit 0 ;;
    --build-only|'') ;;
    *) echo "Usage: ./install.sh [--status|--shortcut|--build-only]" >&2; exit 2 ;;
esac
if (( EUID == 0 )); then echo "Run as your desktop user. Only apt needs sudo." >&2; exit 1; fi
if [[ $(dpkg --print-architecture) != amd64 ]]; then echo "Requires Linux amd64." >&2; exit 1; fi
if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
    echo "Commit or stash tracked edits before installing. No files were changed." >&2
    exit 1
fi
if [[ $installed == "$commit" && $# == 0 ]] && dpkg-query -W -f='${Status}' slidestudio-professional 2>/dev/null | grep -qx 'install ok installed'; then
    echo "Already installed."
    exit 0
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/source"
git archive "$commit" | tar -x -C "$work/source"
(
    cd "$work/source"
    unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
    export PYTHONNOUSERSITE=1 SLIDESTUDIO_REVISION="$commit"
    if [[ ${1:-} != --build-only ]]; then export BUILD_APPIMAGE=0; fi
    source scripts/binary-inputs.sh
    tar -xzf "$cache/python.tar.gz" -C "$work"
    "$work/python/bin/python3.12" -I -m venv "$work/build-env"
    export PATH="$work/build-env/bin:$PATH"
    bash scripts/build-deb.sh
)
packages=("$work"/SlideStudio-*-amd64.deb)
[[ ${#packages[@]} == 1 && -s ${packages[0]} ]]
if [[ ${1:-} == --build-only ]]; then
    mv "${packages[0]}" ../
    if [[ ${BUILD_APPIMAGE:-0} == 1 ]]; then mv "$work"/SlideStudio-*.AppImage ../; fi
    exit 0
fi
sudo apt install --reinstall "${packages[0]}"
[[ $(cat "$marker") == "$commit" ]] || { echo "Installed revision does not match checkout." >&2; exit 1; }
echo "Installed $commit. Launch slidestudio-professional."
