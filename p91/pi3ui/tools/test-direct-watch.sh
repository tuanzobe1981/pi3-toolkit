#!/bin/sh
set -eu
if [ "$#" -eq 1 ]; then
  mkdir -p "$1"
  set -- "$(cd "$1" && pwd)"
fi
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -O2 -std=c++17 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -DPI3_FIELD_TEST -I. \
    tools/test-direct-watch.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/test"
(cd "$tmp" && ./test "$@")
