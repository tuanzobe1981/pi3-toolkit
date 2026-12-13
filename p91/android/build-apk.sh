#!/bin/sh
# Local, self-contained diagnostic APK build using installed Android SDK tools.
set -eu
umask 077
cd "$(dirname "$0")"
src=app/src/main
sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:-"$HOME/Android/Sdk"}}
bt="$sdk/build-tools/${BUILD_TOOLS:-35.0.0}"
api="$sdk/platforms/android-36/android.jar"
for page in index.html style.css app.js; do test -s "$src/assets/$page" || { echo "Thiếu $page trong assets." >&2; exit 1; }; done
test -f "$api" || { echo "Thiếu SDK Android 36 tại $api" >&2; exit 2; }
for tool in java javac jar keytool; do command -v "$tool" >/dev/null || { echo "Thiếu $tool" >&2; exit 2; }; done
for tool in aapt2 d8 zipalign apksigner; do test -x "$bt/$tool" || { echo "Thiếu $bt/$tool" >&2; exit 2; }; done
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
mkdir -p "$dir/res" "$dir/gen" "$dir/classes" "$dir/dex" out
sed 's#<manifest xmlns:#<manifest package="vn.quoctuan.piconnect" xmlns:#' "$src/AndroidManifest.xml" >"$dir/AndroidManifest.xml"
"$bt/aapt2" compile --dir "$src/res" -o "$dir/resources.zip"
"$bt/aapt2" link -I "$api" --manifest "$dir/AndroidManifest.xml" --java "$dir/gen" \
    --min-sdk-version 26 --target-sdk-version 36 --version-code 904 --version-name 0.9.4 \
    -A "$src/assets" -o "$dir/base.apk" "$dir/resources.zip"
find "$src/java" "$dir/gen" -name '*.java' -print >"$dir/sources"
# Keep JDK bootstrap symbols for LambdaMetafactory. D8 still targets API 26.
javac -encoding UTF-8 -source 8 -target 8 -classpath "$api" -d "$dir/classes" @"$dir/sources"
jar cf "$dir/classes.jar" -C "$dir/classes" .
"$bt/d8" --lib "$api" --min-api 26 --output "$dir/dex" "$dir/classes.jar"
jar uf "$dir/base.apk" -C "$dir/dex" classes.dex
"$bt/zipalign" -f 4 "$dir/base.apk" "$dir/aligned.apk"
key=${PI_ANDROID_DEBUG_KEYSTORE:-"$HOME/.android/debug.keystore"}
if ! test -f "$key"; then
  mkdir -p "$(dirname "$key")"
  keytool -genkeypair -keystore "$key" -storepass android -keypass android -alias androiddebugkey \
    -dname "CN=Android Debug,O=Android,C=US" -validity 10000 -keyalg RSA -keysize 3072
fi
"$bt/apksigner" sign --ks "$key" --ks-key-alias androiddebugkey --ks-pass pass:android \
  --key-pass pass:android --out "$dir/PiConnect-09.1.apk" "$dir/aligned.apk"
"$bt/apksigner" verify --verbose --print-certs "$dir/PiConnect-09.1.apk"
apk=out/PiConnect-09.1.apk
if test -e "$apk"; then apk="out/PiConnect-09.1-$(date +%Y%m%d-%H%M%S).apk"; fi
test ! -e "$apk" || exit 2
mv "$dir/PiConnect-09.1.apk" "$apk"
echo "APK thử nghiệm đã ký trong $apk"
if command -v sha256sum >/dev/null 2>&1; then sha256sum "$apk"; else shasum -a 256 "$apk"; fi
