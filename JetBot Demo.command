#!/bin/bash
set -eu
cd "$(dirname "$0")"
for interpreter in .venv/bin/python /opt/miniconda3/bin/python python3 python; do
  if "$interpreter" -c 'import cv2, numpy' 2>/dev/null; then
    exec "$interpreter" studio_demo.py --open
  fi
done
echo 'Python with OpenCV and NumPy is required.'
exit 1
