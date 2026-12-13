#!/bin/sh
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/test.cpp" <<'CPP'
#include "light.h"
#include <cassert>
int main(){
 char app[]="test", flag[]="--pwm12";char*args[]={app,flag,nullptr};
 assert(light_open(1,args)==0);
 assert(light_open(2,args)==0);
 assert(light_set(40)==-1);
 light_close();
}
CPP
${CXX:-g++} -std=c++17 -Wall -Werror -I"$here" "$tmp/test.cpp" "$here/light.cpp" -o "$tmp/test"
"$tmp/test"
if nm -u "$tmp/test" | grep -E 'pinctrl|gpiod|openat|fopen|pwm'; then exit 1; fi
echo 'PASS legacy PWM request ignored, software brightness only, analog audio PWM reserved'
