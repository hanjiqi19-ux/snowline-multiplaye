#!/bin/sh
set -eu
cd "$(dirname "$0")/server"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if ! .venv/bin/python -c 'import aiohttp' 2>/dev/null; then .venv/bin/python -m pip install -r requirements.txt; fi
exec .venv/bin/python launch.py
