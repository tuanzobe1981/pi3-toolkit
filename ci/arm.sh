#!/bin/bash
set -euo pipefail
out="$PWD/artifacts"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd p91/pi3ui
arm-linux-gnueabihf-g++ -std=c++17 -march=armv7-a -mtune=cortex-a53 -mfpu=neon-vfpv4 -mfloat-abi=hard -O2 -g0 -fno-exceptions -fno-rtti -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE -pie -Wl,-z,relro,-z,now -s main.cpp hw.cpp light.cpp assets.S -lm -o "$tmp/pi-ui"
file "$tmp/pi-ui"
readelf -h "$tmp/pi-ui" | grep 'hard-float ABI'
sha256sum "$tmp/pi-ui"
qemu-arm -L /usr/arm-linux-gnueabihf -cpu cortex-a7 "$tmp/pi-ui" --self-test
qemu-arm -L /usr/arm-linux-gnueabihf -cpu cortex-a7 "$tmp/pi-ui" --render "$tmp" assets/wifi-demo.pbm
python - "$tmp" "$out" <<'PY'
from pathlib import Path
from PIL import Image
import sys
dest=Path(sys.argv[2])/'tft'
dest.mkdir(exist_ok=True)
frames=list(Path(sys.argv[1]).glob('*.ppm'))
assert len(frames)==91,len(frames)
diff=[]
for p in frames:
    with Image.open(p) as a,Image.open(Path('previews')/(p.stem+'.png')) as b:
        assert a.size==b.size==(480,320)
        a.save(dest/(p.stem+'.png'))
        if a.convert('RGB').tobytes()!=b.convert('RGB').tobytes():diff.append(p.name)
print('TFT 480x320',len(frames),'differences',diff)
assert not diff
PY
