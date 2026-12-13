#!/usr/bin/env bash
set -eu -o pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
if [ -x /usr/bin/google-chrome ]; then export CHROMIUM=/usr/bin/google-chrome; fi
out="$PWD/artifacts"
mkdir -p "$out"
failed=0
run() {
  local label="$1" rc=0
  shift
  echo "::group::$label"
  timeout 360 "$@" >"$out/$label.log" 2>&1 || rc=$?
  tail -n 20 "$out/$label.log"
  echo "::endgroup::"
  printf '%s %s\n' "$label" "$rc" | tee -a "$out/status.txt"
  if [ "$rc" != 0 ]; then failed=1; fi
}
: > "$out/status.txt"
run syntax bash -ec 'python -m compileall -q -f p91 pack win ci *.py
node --check p91/android/app/src/main/assets/app.js
while read -r f; do bash -n "$f"; done < <(git ls-files "*.sh")
git archive -o /tmp/r4-source-$$.zip HEAD
unzip -tq /tmp/r4-source-$$.zip'
run api python -m unittest discover -s p91/tests -v
run grant python test_grant.py
run field python -m unittest discover -s p91/pi3ui/field -v
run network python -m unittest discover -s p91/pi3ui/network -v
run ssh python p91/pi3ui/tools/test_find_pi.py
run wifi python -m unittest discover -s p91/pi3ui/wifi -v
for suite in ai media apps; do
  run "$suite-python" python -m unittest discover -s "p91/pi3ui/$suite" -v
done
for suite in test_speaker test-inventory test-share-deps test-add-084-context test-update-pi06 test-update-pi07 test-update-pi08; do
  run "$suite" python "p91/pi3ui/tools/$suite.py"
done
run drivers python p91/pi3ui/tools/test_print_drivers.py
run canon python p91/pi3ui/tools/test-canon-vn.py
run embedded python p91/pi3ui/apps/pack.py --check
for suite in usb-info usb-plug usb-keys; do
  run "$suite" bash "p91/pi3ui/tools/test-$suite.sh"
done
run java bash p91/android/tests/test-java.sh
run peer python p91/android/tests/test-peer.py
run phone python p91/android/tests/test-view.py "$out/phone"
run parity python test_parity_api.py
run connect bash p91/pi3ui/tools/test-connect.sh
run apps bash p91/pi3ui/tools/test-apps.sh
run arm bash ci/arm.sh
run android bash ci/android.sh
run removal python ci/removal.py
python ci/results.py
exit "$failed"
