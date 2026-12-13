#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Build in an unprivileged temporary directory. Never installs anything.
set -eu
umask 022
export LC_ALL=C SOURCE_DATE_EPOCH=1797033600
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
out=${OUT:-"$PWD/out"}
mkdir -p "$out"
printf '%s  %s\n' cb5977b0a5360431520c4770ca0bec7f414712717fd720d6feecf0cf71feffb8 captdriver-6271924.tar.gz | sha256sum -c -
tar --no-same-owner -xzf captdriver-6271924.tar.gz --strip-components=1 -C "$work"
patch -d "$work" -p1 --fuzz=0 < pi3.patch
pkg=$work/pkg
d=$pkg/usr/share/ppd/pi3-capt
filter=$pkg/usr/lib/cups/filter/rastertopi3capt
doc=$pkg/usr/share/doc/pi3-capt-filter
mkdir -p "$d" "$doc" "$pkg/DEBIAN" "$(dirname "$filter")"
compile() {
 if [ -n "${ZIG:-}" ]; then
    : "${SYSROOT:?Expected path to a local armhf sysroot}"
    "$ZIG" cc -target arm-linux-gnueabihf.2.36 -mcpu=cortex_a53 -I"$SYSROOT/usr/include" "$@" "$SYSROOT/usr/lib/arm-linux-gnueabihf/libcups.so.2"
 else
    test "$(dpkg --print-architecture)" = armhf || { echo 'Only armhf for native build' >&2; exit 1; }
    cc "$@" -lcups
 fi
}
compile -std=gnu99 -O2 -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,relro,-z,now -fPIE -pie -s "$work"/src/*.c -o "$filter"
chmod 755 "$filter"
ppdc -I "${PPDC_DEFS:-/usr/share/cups/ppdc}" "$work/src/canon-lbp.drv" -d "$d"
for ppd in "$d"/*.ppd; do
 sed -i -e '2i *% Pi3 CAPT 2026-12-12 GPLv3. Local filter and short label.' \
    -e '/^\*ShortNickName: /s/Canon Inc LBP3010\/LBP3018\/LBP3050 r2c/Canon LBP3010\/3018\/3050/' "$ppd"
 grep -q '^\*cupsFilter: "application/vnd.cups-raster 1 rastertopi3capt"' "$ppd"
done
cupstestppd -q -I filters "$d"/*.ppd
install -m 644 "$work/AUTHORS" "$doc/AUTHORS"
install -m 644 COPYING "$doc/copyright"
install -m 644 CHANGES "$doc/CHANGES"
cat > "$pkg/DEBIAN/control" <<'END'
Package: pi3-capt-filter
Version: 0.1.4.1-1pi3
Architecture: armhf
Section: text
Priority: optional
Maintainer: Local Pi3 build <root@localhost>
Depends: cups (>= 2.2), cups (<< 3), libcups2t64, libc6 (>= 2.34)
Homepage: https://github.com/mounaiban/captdriver
Description: Optional CAPT filter and PPDs for a Pi 3B+ with CUPS 2
 Unofficial GPLv3 CUPS USB driver for Canon LBP2900, LBP3000
 (experimental), and LBP3010/3018/3050. Requires ARMv8-A.
 Does not create or modify printer queues.
END
dpkg-deb --root-owner-group --build "$pkg" "$out/pi3-capt-filter_0.1.4.1-1pi3_armhf.deb"
