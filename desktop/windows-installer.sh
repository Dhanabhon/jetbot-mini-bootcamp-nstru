#!/bin/bash
# Run after cross-windows.sh. Keep compilation inside a disposable Linux container.
set -eu
mkdir -p "$1"
out=$(cd "$1" && pwd)
cd "$(dirname "$0")"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 windows_bundle.py "$stage/portable"
cp installer.nsi src-tauri/icons/icon.ico "$stage/"
version=$(node -p 'require("./src-tauri/tauri.conf.json").version')
cd "$stage"
unzip -q portable.zip
python3 - <<'PY'
from pathlib import Path
root = Path("JetBot-Studio")
with open("remove-files.nsh", "w", encoding="utf-8-sig") as script:
    for path in sorted(root.rglob("*"), reverse=True):
        name = str(path.relative_to(root)).replace("/", "\\").replace("$", "$$")
        command = "RMDir" if path.is_dir() else "Delete"
        print(f'{command} "$INSTDIR\\{name}"', file=script)
PY
docker run --rm -v "$stage:/build" -w /build -e STUDIO_VERSION="$version" rust:1.96-bookworm bash -ec '
apt-get update -qq
apt-get install -yqq --no-install-recommends nsis p7zip-full
makensis -INPUTCHARSET UTF8 -DSTUDIO_VERSION="$STUDIO_VERSION" installer.nsi
7z t *Setup.exe
'
cp *Setup.exe "$out/"
cp portable.zip "$out/JetBot-Studio-1.0.0-Windows-x64.zip"
