#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cxx="${CXX:-g++}"
"$cxx" -std=c++17 -Wall -Wextra -Werror -fno-rtti -fno-exceptions -fsyntax-only -x c++ -include camera-hello.h /dev/null
"$cxx" -std=c++17 -Wall -Wextra -Werror -fno-rtti -fno-exceptions -O2 -DPI3_FIELD_TEST tools/test-hello.cpp -o "$tmp/test"
"$tmp/test"
