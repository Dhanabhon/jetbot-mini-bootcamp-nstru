#!/bin/bash
# Build a non-relocatable package so Installer never updates a demo copy elsewhere.
set -eu
app=$1
out=$2
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/root" "$out"
ditto "$app" "$stage/root/JetBot Studio.app"
codesign --verify --deep "$stage/root/JetBot Studio.app"
pkgbuild --analyze --root "$stage/root" "$stage/components.plist"
plutil -replace 0.BundleIsRelocatable -bool NO "$stage/components.plist"
pkgbuild --root "$stage/root" --component-plist "$stage/components.plist" \
  --install-location /Applications --identifier th.ac.nstru.jetbotstudio \
  --version 0.5.0.18 --ownership recommended "$out/JetBot-Studio-0.5-macOS-arm64.pkg"
