#!/bin/sh
# Run the actual event loop with a mock screen and marker delayed beyond 5 s.
set -eu
cd "$(dirname "$0")/.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
cat > "$t/hw-fake.cpp" <<'CPP'
#include "hw.h"
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
static int frames=0;
int hw_open(int,char**){return 0;}
void hw_show(const unsigned short*p){
 int count=0;
 for(int n=0;n<480*320;n++)count+=p[n]!=0;
 if(count<2000)abort();
 if(count>480*320/2){
   if(access("ready",F_OK)!=0 || frames<10)abort();
   puts("PASS loop reached complete home frame after readiness (no blank frame)");
   raise(SIGTERM);
 }else if(++frames==1)puts("splash");
}
int hw_poll(int*,int*){return 0;}
void hw_close(){}
HwStats hw_last_stats(){return {};}
bool hw_set_hz(unsigned){return true;}
void hw_force_full(){}
bool hw_fault(){return false;}
CPP
g++ -std=c++17 -O1 -DPI3UI_FAKE_SPI -I. main.cpp "$t/hw-fake.cpp" light.cpp assets.S -lm -o "$t/test"
cd "$t"
(sleep 6;touch ready) &
pid=$!
timeout 15 ./test --raw --spi-ili9488 --boot-ready ready > frames
wait "$pid"
grep -q '^splash' frames
grep '^PASS' frames
