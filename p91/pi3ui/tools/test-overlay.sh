#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-g++}" -O2 -std=c++17 -Wall -Wextra -Werror -DPI3UI_FAKE_SPI -DPI3_FIELD_TEST -DPI3_AI_TEST -I. \
    tools/test-overlay.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/test"
(cd "$tmp" && ./test)
/usr/bin/python3 -I -B - "$tmp" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0,str(Path("ai").resolve()))
from service import Service
root=Path(sys.argv[1])
svc=Service(root/"private",root,ready=lambda:False,probe=lambda _: {})
rows=(root/"requests").read_bytes().splitlines()
assert len(rows)==23
for raw in rows:
    svc.dispatch(raw)
    token=raw.split(b'\t')[1]
    answer=(root/"overlay").read_bytes().splitlines()
    assert answer[:2]==[token,b'READ'], (raw, answer[:2])
    svc.dispatch(b'cancel\t'+token)
print("PASS C++ to AI Core round trips for all 23 eligible views with offline service")
PY
