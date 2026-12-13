#!/bin/sh
set -eu
export O="$PWD/validation"
export T="$PWD/host-tools/gnu"
export PATH="$T/usr/bin:$PATH"
export QEMU_LD_PREFIX="$T/usr/arm-linux-gnueabihf"
cd p91/pi3ui
mkdir -p "$O/reg" "$O/phone"
for t in connect apps; do
 flags="-O2 -std=c++17 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -DPI3UI_FAKE_SPI -DPI3_FIELD_TEST -DPI3_AI_TEST -I. -D_FORTIFY_SOURCE=2"
 g++ $flags tools/test-$t.cpp hw.cpp light.cpp assets.S -lm -o "$O/reg/$t"
 (cd "$O/reg"; CONNECT_PREVIEWS="$O/phone" WEB_PREVIEWS="$O/webui" ./$t)
 LD_LIBRARY_PATH="$T/usr/lib/x86_64-linux-gnu" arm-linux-gnueabihf-g++-14 --sysroot="$T" -march=armv7-a -mtune=cortex-a53 -mfpu=neon-vfpv4 -mfloat-abi=hard $flags tools/test-$t.cpp hw.cpp light.cpp assets.S -lm -o "$O/reg/arm-$t"
 (cd "$O/reg"; qemu-arm -cpu cortex-a7 ./arm-$t)
done
