#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for mode in normal fake; do
 set --
 if [ "$mode" = fake ]; then set -- -DPI3UI_FAKE_SPI; fi
 "${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror "$@" tools/test-usb-plug.cpp -o "$tmp/test"
 mkdir "$tmp/$mode"
 (cd "$tmp/$mode" && ../test)
done
