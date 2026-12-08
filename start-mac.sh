#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f web/vendor/live2dcubismcore-5.3.min.js ]; then
 echo "Missing Cubism Core: see README.md" >&2; exit 1
fi
exec .venv/bin/python -X utf8 server.py --source "${1:-iphone_browser}" --no-camera-scan
