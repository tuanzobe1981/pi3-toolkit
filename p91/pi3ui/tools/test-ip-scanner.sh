#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -O2 -std=c++17 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -DPI3_FIELD_TEST -I. \
    tools/test-ip-scanner.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/test"
(cd "$tmp" && ./test)
"${CXX:-g++}" -O2 -std=c++17 -Wall -Wextra -Werror -I. tools/test-ip-catalog.cpp -o "$tmp/catalog"
(cd "$tmp" && ./catalog)
