#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -I. \
  -DPI3UI_FAKE_SPI -DPI3_FIELD_TEST -DPI3_AI_TEST tools/test-connect.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/check"
(cd "$tmp" && ./check)
