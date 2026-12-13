#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
src=app/src/main/java/vn/quoctuan/piconnect
if command -v javac >/dev/null 2>&1; then set -- javac; else set -- java -m jdk.compiler/com.sun.tools.javac.Main; fi
"$@" -source 8 -target 8 -Xlint:-options -encoding UTF-8 -d "$d" "$src/Wire.java" "$src/Mux.java" tests/Offline.java
keytool -genkeypair -alias example -keystore "$d/ephemeral.p12" -storetype PKCS12 -storepass temporary -keypass temporary \
        -dname "CN=loopback.invalid" -validity 1 -keyalg EC -groupname secp256r1 >/dev/null 2>&1
java -ea -cp "$d" vn.quoctuan.piconnect.Offline "$d/ephemeral.p12" "$src"/*.java
