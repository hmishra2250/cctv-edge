#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Android/Sdk}}"
TOOLS="$SDK/build-tools/${BUILD_TOOLS_VERSION:-35.0.0}"
JDK="${JAVA_HOME:-/opt/android-studio/jbr}"
JAR="$SDK/platforms/${ANDROID_PLATFORM:-android-34}/android.jar"
OUT="$PWD/build"
mkdir -p "$OUT/classes" "$OUT/test" "$OUT/dex"
"$JDK/bin/javac" -encoding UTF-8 -source 8 -target 8 -d "$OUT/test" src/dev/cctvedge/android/OriginPolicy.java test/OriginPolicyTest.java
"$JDK/bin/java" -cp "$OUT/test" OriginPolicyTest
"$JDK/bin/javac" -encoding UTF-8 -source 8 -target 8 -classpath "$JAR" -d "$OUT/classes" src/dev/cctvedge/android/*.java
"$TOOLS/d8" --lib "$JAR" --min-api 26 --output "$OUT/dex" "$OUT"/classes/dev/cctvedge/android/*.class
"$TOOLS/aapt2" link -o "$OUT/unsigned.apk" -I "$JAR" --manifest AndroidManifest.xml
(cd "$OUT/dex" && zip -q "$OUT/unsigned.apk" classes.dex)
"$TOOLS/zipalign" -f 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
if [ ! -f "$OUT/development.jks" ]; then
    "$JDK/bin/keytool" -genkeypair -keystore "$OUT/development.jks" -storepass android -keypass android -alias development -keyalg RSA -keysize 2048 -validity 3650 -dname 'CN=CCTV Edge Development'
fi
"$TOOLS/apksigner" sign --ks "$OUT/development.jks" --ks-pass pass:android --key-pass pass:android --out "$OUT/cctv-edge-development.apk" "$OUT/aligned.apk"
"$TOOLS/apksigner" verify --verbose "$OUT/cctv-edge-development.apk"
ls -lh "$OUT/cctv-edge-development.apk"
