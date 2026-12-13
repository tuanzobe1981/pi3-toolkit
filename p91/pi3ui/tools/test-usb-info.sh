#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI tools/test-usb-info.cpp -o "$tmp/test"
(cd "$tmp" && ./test)
