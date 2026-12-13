#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p bin
test "$(wc -c <assets/nature.raw)" -eq 19353600
build_one(){
  triplet=$1
  name=$2
  obj=$(mktemp)
  trap 'rm -f "$obj"' EXIT
  "$ZIG" cc -target "$triplet" -mcpu=cortex_a53 -c assets.S -o "$obj.o"
  "$ZIG" cc -target "$triplet" -mcpu=cortex_a53 -std=c++17 -O2 -static -s -fno-exceptions -fno-rtti -nostdlib++ main.cpp hw.cpp light.cpp "$obj.o" -lm -o bin/pi-ui-"$name"
  rm -f "$obj.o" "$obj"
}
case "${1:-native}" in
 native) "${CXX:-g++}" -std=c++17 -O2 -fno-exceptions -fno-rtti main.cpp hw.cpp light.cpp assets.S -lm -o bin/pi-ui-native; bin/pi-ui-native --self-test;;
 cross) : "${ZIG:=zig}"; build_one aarch64-linux-musl arm64; build_one arm-linux-musleabihf armhf;;
 *) echo 'usage: sh build.sh native|cross' >&2;exit 2;;
esac
