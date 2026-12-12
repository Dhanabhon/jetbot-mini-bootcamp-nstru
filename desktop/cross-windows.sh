#!/bin/bash
# Cross-compile the student EXE on macOS/Linux. Uses installed WebView2 on Windows.
set -eu
cd "$(dirname "$0")"
npm run build
mkdir -p src-tauri/target/windows
docker run --rm -v "$PWD/src-tauri:/in:ro" -v "$PWD/dist:/dist:ro" -v "$PWD/src-tauri/target/windows:/out" rust:1.96-bookworm bash -ec '
apt-get update -qq
apt-get install -y --no-install-recommends gcc-mingw-w64-x86-64-posix
rustup target add x86_64-pc-windows-gnu
mkdir /build
cd /build
cp -r /in/{src,icons,Cargo.toml,Cargo.lock,build.rs,tauri.conf.json} .
CARGO_BUILD_JOBS=6 cargo build --locked --release --features tauri/custom-protocol --target x86_64-pc-windows-gnu
cp target/x86_64-pc-windows-gnu/release/jetbot-studio.exe /out/JetBot-Studio.exe
cp /usr/local/cargo/registry/src/*/webview2-com-sys-*/x64/WebView2Loader.dll /out/
x86_64-w64-mingw32-objdump -p /out/JetBot-Studio.exe | grep "DLL Name"
'
