#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
 if command -v uv >/dev/null; then uv venv --python 3.13 --seed .venv
 else python3 -m venv .venv; fi
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
 if command -v uv >/dev/null; then
  uv pip install --python .venv/bin/python -r requirements.txt
 else
  .venv/bin/python -m pip install -r requirements.txt
 fi
 cp requirements.txt .venv/installed.txt
fi
(sleep 2; open http://127.0.0.1:8314) &
.venv/bin/python server.py
