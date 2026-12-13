#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p src-tauri/sidecars
.demo-env/bin/pyinstaller --clean -y --onefile --add-data "$PWD/src/tooltip.js:desktop/src" --workpath .demo-env/work --specpath .demo-env --distpath src-tauri/sidecars --name studio-demo ../studio_demo.py
