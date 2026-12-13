#!/bin/bash
set -euo pipefail
bt="$ANDROID_HOME/build-tools/35.0.0"
jarfile="$ANDROID_HOME/platforms/android-36/android.jar"
if [[ ! -f "$jarfile" || ! -x "$bt/d8" ]]; then
  "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "platforms;android-36" "build-tools;35.0.0"
fi
src=p91/android/app/src/main
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
mkdir -p "$t"/{classes,gen,dex}
sed 's/<manifest /<manifest package="vn.quoctuan.piconnect" /' "$src/AndroidManifest.xml" > "$t/AndroidManifest.xml"
"$bt/aapt2" compile --dir "$src/res" -o "$t/res.zip"
"$bt/aapt2" link -I "$jarfile" --manifest "$t/AndroidManifest.xml" -A "$src/assets" --java "$t/gen" --min-sdk-version 26 --target-sdk-version 36 --version-code 904 --version-name 0.9.4 -o "$t/test.apk" "$t/res.zip"
javac -encoding UTF-8 --release 8 -classpath "$jarfile" -d "$t/classes" $(find "$src/java" "$t/gen" -name '*.java')
jar cf "$t/classes.jar" -C "$t/classes" .
"$bt/d8" --lib "$jarfile" --min-api 26 --output "$t/dex" "$t/classes.jar"
zip -qj "$t/test.apk" "$t/dex/classes.dex"
unzip -tq "$t/test.apk"
"$bt/aapt2" dump badging "$t/test.apk" > "$t/badging"
grep "^package: .*versionCode='904' versionName='0.9.4'" "$t/badging"
python test_parity_api.py "$t/test.apk"
