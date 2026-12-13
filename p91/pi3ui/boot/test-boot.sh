#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$tmp/boot/firmware" "$tmp/etc/default"
echo 'PI_UI_ARGS="--old"' > "$tmp/etc/default/pi3ui"
p="$tmp/boot/firmware"
echo '[all]' > "$p/config.txt"
echo 'console=serial0,115200 root=PARTUUID=fake-02 rootwait ip=dhcp' > "$p/cmdline.txt"
cp -r "$p" "$tmp/original"
python3 install-boot.py --root "$tmp" --spi-ili9488
test ! -e "$tmp/etc/systemd"
python3 install-boot.py --root "$tmp" --apply --spi-ili9488 --swap --cal 310,3870,3900,290
grep -q -- '--spi-ili9488 --swap --cal 310,3870,3900,290' "$tmp/etc/default/pi3ui"
python3 install-boot.py --root "$tmp" --apply --restore "$tmp"/var/backups/pi3ui/service-*
grep -q -- '--old' "$tmp/etc/default/pi3ui"
python3 install-boot.py --root "$tmp" --apply --fb /dev/fb1 --touch /dev/input/event0
if python3 install-boot.py --root "$tmp" --fb /dev/fb1 --spi-ili9488 2>/dev/null; then exit 1; fi
if python3 install-boot.py --root "$tmp" --spi-ili9488 --touch /dev/input/event2 2>/dev/null; then exit 1; fi
python3 quiet-boot.py --root "$tmp" --spi
diff -r "$tmp/original" "$p"
python3 quiet-boot.py --root "$tmp" --spi --apply
grep -q "^$(cat "$tmp/original/cmdline.txt") quiet" "$p/cmdline.txt"
if grep -q 'dtoverlay=pwm' "$p/config.txt"; then exit 1; fi
if python3 quiet-boot.py --root "$tmp" --spi --pwm12 2>/dev/null; then exit 1; fi
python3 quiet-boot.py --root "$tmp" --spi --apply
python3 quiet-boot.py --root "$tmp" --restore "$tmp"/var/backups/pi3ui/boot-* --apply
diff -r "$tmp/original" "$p"
if command -v systemd-analyze >/dev/null; then
    u="$tmp/etc/systemd/system"
    mkdir -p "$u/multi-user.target.wants"
    for n in pi3ui pi3ui-ready; do ln -s "../$n.service" "$u/multi-user.target.wants/$n.service"; done
    sed -i 's|/opt/pi3ui/pi-ui |/usr/bin/true |' "$u/pi3ui.service"
    SYSTEMD_UNIT_PATH="$u:" systemd-analyze verify --man=no --generators=no "$u/pi3ui.service" "$u/pi3ui-ready.service" /usr/lib/systemd/system/multi-user.target
fi
echo 'PASS startup units, temporary config, dry run, repeated application and restore'
