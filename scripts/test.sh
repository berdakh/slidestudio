#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export QT_QPA_PLATFORM=offscreen
export PYTHONPATH="$PWD/src"
if [ "${1:-}" = "--ai" ]; then
  export TEST_AI=1
fi
.venv/bin/python -m slidestudio.offline -q -ra
