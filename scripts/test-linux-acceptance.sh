#!/usr/bin/env bash
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mode=native
kokoro=0
full=0
py=""
while (($#)); do
    case "$1" in
        --headless) mode=headless; shift ;;
        --native) mode=native; shift ;;
        --kokoro) kokoro=1; shift ;;
        --full) full=1; shift ;;
        --python) py="${2:?missing interpreter}"; shift 2 ;;
        -h|--help)
            echo "Usage: $0 [--native|--headless] [--kokoro] [--full] [--python /path/to/python3.12]"
            echo "Archives the current committed HEAD in an isolated test directory; no checkout or installs."
            exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done
if [[ "$mode" == native && -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
    echo "Run in a Linux desktop terminal, or use --headless (not desktop acceptance)." >&2
    exit 2
fi
if [[ -z "$py" ]]; then
    if [[ -x "$repo/.venv/bin/python" ]]; then py="$repo/.venv/bin/python"
    else py="$(command -v python3.12 || true)"; fi
fi
[[ -n "$py" ]] || { echo "A prepared Python 3.12 environment is required." >&2; exit 2; }
# Preserve virtualenv symlink, but make the path absolute before changing directories.
py="$(cd -- "$(dirname -- "$py")" && pwd)/$(basename -- "$py")"
"$py" -c 'import sys, pytest, pytestqt, PySide6, av; assert sys.version_info[:2] == (3, 12)'
for cmd in git ffmpeg ffprobe timeout; do command -v "$cmd" >/dev/null; done
sha="$(git -C "$repo" rev-parse --verify HEAD)"
run="$(mktemp -d "$HOME/SlideStudio17-acceptance-XXXXXXXX")"
mkdir -p "$run"/{source,state,config,data,cache,tmp,models}
git -C "$repo" archive "$sha" | tar -x -C "$run/source"
export XDG_STATE_HOME="$run/state" XDG_CONFIG_HOME="$run/config"
export XDG_DATA_HOME="$run/data" XDG_CACHE_HOME="$run/cache" TMPDIR="$run/tmp"
if (( kokoro )); then
    export SLIDESTUDIO_MODELS="${SLIDESTUDIO_MODELS:-$HOME/.local/share/slidestudio/models}"
    export SLIDESTUDIO_MODELS="$(realpath -m -- "$SLIDESTUDIO_MODELS")"
else
    export SLIDESTUDIO_MODELS="$run/models"
fi
export SLIDESTUDIO_AI=cpu SLIDESTUDIO_ACCEPTANCE=1 ACCEPTANCE_KOKORO="$kokoro"
export PYTHONPATH="$run/source/src" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HF_HUB_OFFLINE=1
unset TEST_AI TEST_LATEX PYTEST_ADDOPTS
if [[ "$mode" == headless ]]; then
    export QT_QPA_PLATFORM=offscreen ACCEPTANCE_NATIVE=0
else
    export ACCEPTANCE_NATIVE=1
    case "${QT_QPA_PLATFORM:-}" in
        xcb|wayland|wayland-egl) ;;
        *) if [[ -n "${DISPLAY:-}" ]]; then export QT_QPA_PLATFORM=xcb
           else export QT_QPA_PLATFORM=wayland; fi ;;
    esac
fi
cd -- "$run/source"
echo "Isolated run: $run"
{
    printf 'commit=%s\nqt_platform_requested=%s\nkokoro=%s\n' "$sha" "$QT_QPA_PLATFORM" "$kokoro"
    date -Is; uname -srmo; grep '^PRETTY_NAME=' /etc/os-release || true
    "$py" -c 'import sys, PySide6, av; print(sys.version, PySide6.__version__, av.__version__)'
    ffmpeg -version | sed -n '1p'
} | tee "$run/environment.txt"
set +e
timeout --kill-after=20s 20m "$py" -m slidestudio.offline -p pytestqt.plugin \
  -vv -s -ra -o junit_family=xunit1 --junitxml="$run/acceptance.xml" \
  --basetemp="$run/pytest-acceptance" tests/test_linux_acceptance17.py \
  2>&1 | tee "$run/acceptance.log"
status=${PIPESTATUS[0]}
printf '%s\n' "$status" > "$run/acceptance.exit"
if (( full )); then
    QT_QPA_PLATFORM=offscreen timeout --kill-after=20s 25m "$py" -m slidestudio.offline \
      -p pytestqt.plugin -q -ra --ignore=tests/test_linux_acceptance17.py \
      --junitxml="$run/core.xml" --basetemp="$run/pytest-core" 2>&1 | tee "$run/core.log"
    core=${PIPESTATUS[0]}
    printf '%s\n' "$core" > "$run/core.exit"
    if (( status == 0 )); then status="$core"; fi
fi
echo "Evidence and generated projects retained in $run. Exit $status; review skipped tests separately."
exit "$status"
