#!/usr/bin/env bash
# Opt-in real FFmpeg integration, without opening a user's saved projects.
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${SLIDESTUDIO_TEST_PYTHON:-.venv/bin/python}
for tool in ffmpeg ffprobe timeout; do command -v "$tool" >/dev/null; done
test -x "$python_bin"
test_dir=$(mktemp -d -t slidestudio-ffmpeg-XXXXXXXX)
trap 'rm -rf "$test_dir"' EXIT
export XDG_CONFIG_HOME="$test_dir/config" XDG_STATE_HOME="$test_dir/state"
export XDG_DATA_HOME="$test_dir/data" XDG_CACHE_HOME="$test_dir/cache"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}" SLIDESTUDIO_TEST_FFMPEG=1
export PYTHONPATH="$PWD/src" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
# Offline runner is the same as scripts/test.sh; pytest-qt explicitly loaded.
timeout --signal=TERM --kill-after=10s 300s "$python_bin" -m slidestudio.offline \
  -p pytestqt.plugin tests/test_ffmpeg_export_integration.py -v -ra "$@"
