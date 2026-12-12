#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p src-tauri/sidecars
.demo-env/bin/pyinstaller --clean -y --onefile --workpath .demo-env/work --specpath .demo-env --distpath src-tauri/sidecars --name studio-demo ../studio_demo.py
