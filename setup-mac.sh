#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3.11}"
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
mkdir -p models
if [ ! -s models/face_landmarker.task ]; then
 curl --fail --location https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task -o models/face_landmarker.task.download
 mv models/face_landmarker.task.download models/face_landmarker.task
fi
printf '\nSetup complete. Add Cubism Core as described in README.md, then bash start-mac.sh\n'
