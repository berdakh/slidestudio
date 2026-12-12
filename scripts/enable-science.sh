#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
.venv/bin/python -m pip install '.[test,ai,science]'
.venv/bin/python scripts/models.py
