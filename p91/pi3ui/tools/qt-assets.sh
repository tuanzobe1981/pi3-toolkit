#!/bin/sh
# Optional, OFFLINE only. The release contains prebuilt raw textures.
set -eu
cd "$(dirname "$0")/.."
test "$(sha256sum assets/qt.webp | cut -d' ' -f1)" = 105a85a82fc64c12106866c392bdd97a85aec880889db9f5c094c603a8ff8cb0
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
"${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror tools/qt-assets.cpp -o "$temp/compile"
ffmpeg -v error -i assets/qt.webp -frames:v 1 -f rawvideo -pix_fmt rgb24 - >"$temp/qt.rgb"
"$temp/compile" <"$temp/qt.rgb"
wc -c assets/default-wall.raw assets/qt-glow.raw
