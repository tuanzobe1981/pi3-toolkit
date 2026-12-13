#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
g++ -O2 -std=c++17 -Wall -Wextra -Werror -DPI3UI_TEST_KEYS -DPI3UI_FAKE_SPI -I. tools/test-saved.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/saved"
"$tmp/saved" "$tmp/data"
