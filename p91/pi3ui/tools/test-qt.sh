#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
test "$(wc -c <assets/default-wall.raw)" -eq 307200
test "$(wc -c <assets/qt-glow.raw)" -eq 47870
test "$(wc -c <assets/lake.raw)" -eq 307200
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -I. tools/test-qt.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/qt"
"$tmp/qt" "$@"
