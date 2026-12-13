#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -O2 -std=c++17 -DPI3UI_FAKE_SPI -I. tools/test-regions.cpp hw.cpp assets.S -lm -o "$tmp/verify"
"$tmp/verify"
