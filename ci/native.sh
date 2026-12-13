#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
case "$1" in
  navigation) set -- ai context fields overlay nature press qt landscape splash ;;
  controls) set -- field files jack keyboard prefs regions saved sleep mouse ;;
  devices) set -- ip-scanner linked direct-watch pocket cam-ip hello light boot ;;
  *) exit 2 ;;
esac
export PYTHONDONTWRITEBYTECODE=1
mkdir -p artifacts
: > artifacts/status.txt
failed=0
for test in "$@"; do
  script="tools/test-$test.sh"
  if [[ "$test" == light ]]; then script=tools/test_light.sh; fi
  if [[ "$test" == boot ]]; then script=boot/test-boot.sh; fi
  code=0
  timeout 180 bash "p91/pi3ui/$script" > "artifacts/$test.log" 2>&1 || code=$?
  echo "$test $code" | tee -a artifacts/status.txt
  if [[ "$code" != 0 ]]; then tail -n 12 "artifacts/$test.log"; failed=1; fi
done
python3 ci/results.py
exit "$failed"
