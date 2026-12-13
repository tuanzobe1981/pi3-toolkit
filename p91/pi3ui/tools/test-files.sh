#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
g++ -O2 -std=c++17 -DPI3UI_FAKE_SPI -DPI3_FILES_TEST -I. tools/test-files.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/test"
"$tmp/test" "$tmp/files"
