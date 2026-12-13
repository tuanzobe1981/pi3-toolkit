#!/bin/sh
set -eu
test "$(uname -m)" = x86_64
export BASE="$PWD"
D=$PWD/host-tools/gnu
export PATH="$D/usr/bin:$PATH" LD_LIBRARY_PATH="$D/usr/lib/x86_64-linux-gnu"
cd p91/pi3ui
arm-linux-gnueabihf-g++-14 --sysroot="$D" -std=c++17 -march=armv7-a -mtune=cortex-a53 -mfpu=neon-vfpv4 -mfloat-abi=hard -O2 -g0 -fno-exceptions -fno-rtti -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE -pie -Wl,-z,relro,-z,now -s main.cpp hw.cpp light.cpp assets.S -lm -o "$BASE/pi-ui-gnu"
cd "$BASE"
file pi-ui-gnu
readelf -hW pi-ui-gnu | grep -E 'Flags|Machine'
readelf -dW pi-ui-gnu|grep NEEDED
sha256sum pi-ui-gnu
export QEMU_LD_PREFIX="$D/usr/arm-linux-gnueabihf"
unset LD_LIBRARY_PATH
qemu-arm -cpu cortex-a7 ./pi-ui-gnu --self-test
mkdir -p validation/armfinal
cd p91/pi3ui; qemu-arm -cpu cortex-a7 ../../pi-ui-gnu --render ../../validation/armfinal assets/wifi-demo.pbm
