#!/bin/sh
# Local tests, no actual printer, no modifying network/boot, no production installer.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
n=0
one(){
 n=$((n+1))
 printf '(%s) %s\n' "$n" "$*"
 if "$@" >"$t/log" 2>&1; then
    if grep -q 'skipped=' "$t/log"; then cat "$t/log";echo 'INCOMPLETE';exit 2;fi
    grep -E '^(OK|PASS|Ran [0-9]|PI3UI|RCLONE_NOT_INSTALLED|home,|RESTORED V05)' "$t/log" || true
 else cat "$t/log";echo "FAILED $n";exit 1;fi
}
printf '%s\n' 'Offline simulation. Messages about recovery refer to isolated test folders.'
test -x bin/pi-ui-native
one bin/pi-ui-native --self-test
one bin/pi-ui-native --render "$t" assets/wifi-demo.pbm
one /usr/bin/python3 -I -B - "$t" <<'PY'
from pathlib import Path
from PIL import Image
import sys
screens=list(Path(sys.argv[1]).glob('*.ppm'))
assert len(screens)==91
for p in screens:
    with Image.open(p) as a, Image.open(Path('previews')/(p.stem+'.png')) as b:
        assert a.size==b.size==(480,320) and a.convert('RGB').tobytes()==b.convert('RGB').tobytes(),p.name
print('PASS 91 reference screens')
PY
for f in test_print_drivers test-canon-vn test-inventory test-update-pi08 test-update-pi07 test-update-pi06 test_find_pi test_speaker; do
 one /usr/bin/python3 -I -B "tools/$f.py"
done
for f in field media wifi network ai; do
 one /usr/bin/python3 -B -m unittest discover -s "$f"
done
for f in test-ai test-context test-fields test-overlay test-nature test-ip-scanner test-press test-usb-plug test-usb-info test-linked test-direct-watch test-qt test-field test-files test-jack test-keyboard test-landscape test-prefs test-regions test-saved test-sleep test-splash test_light; do
 one sh "tools/$f.sh"
done
one sh boot/test-boot.sh
one sh tools/test-mouse.sh
for f in test-usb-keys test-pocket test-apps test-cam-ip test-hello; do
 one sh "tools/$f.sh"
done
one /usr/bin/python3 -I -B apps/pack.py --check
for f in test_apps test_storage test_publish; do
 one /usr/bin/python3 -I -B "apps/$f.py"
done
for f in test-add-084-context test-share-deps; do
 one /usr/bin/python3 -I -B "tools/$f.py"
done
one systemd-analyze verify --man=no --generators=no ai/pi3ai.service field/pi3field.service field/pi3ui-backlight.service media/pi3media.service network/pi3ui-ip-report.service boot/pi3ui-ready.service
one systemd-analyze verify --man=no --generators=no --recursive-errors=no wifi/pi3ui-wifi.service
one sha256sum -c SHA256SUMS
echo "PASS $n local groups. Verify NetworkManager and actual hardware separately."
