#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
test "$(wc -c <assets/nature.raw)" -eq 19353600
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -I. tools/test-nature.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/test"
"$tmp/test" "$tmp/prefs" "$@"
