#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -I. \
 tools/test-sleep.cpp assets.S -Wl,--wrap=clock_gettime -Wl,--wrap=__clock_gettime64 -Wl,--wrap=usleep -lm -o "$tmp/test"
(cd "$tmp" && ./test)
