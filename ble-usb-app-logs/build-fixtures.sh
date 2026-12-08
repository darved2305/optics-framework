#!/usr/bin/env bash
set -euo pipefail
sdk=${ANDROID_SDK_ROOT:?Point ANDROID_SDK_ROOT to your Android SDK}
tools="$sdk/build-tools/34.0.0"
platform="$sdk/platforms/android-34/android.jar"
output=${1:?Pass a build output directory}
mkdir -p "$output/classes" "$output/dex"
javac --release 8 -cp "$platform" -d "$output/classes" "$(dirname "$0")/FailureActivity.java"
find "$output/classes" -name '*.class' -print0 | xargs -0 "$tools/d8" --lib "$platform" --output "$output/dex" --min-api 28
if [[ ! -f "$output/fixture.jks" ]]; then
  keytool -genkeypair -keystore "$output/fixture.jks" -alias fixture -storepass fixture123 -keypass fixture123 \
    -keyalg RSA -dname 'CN=Optics local test fixtures' -validity 30
fi
for app in target noise; do
  cat > "$output/AndroidManifest.xml" <<MANIFEST
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.optics.logfixture.$app">
  <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34"/>
  <application android:label="Optics Checkout ($app)" android:theme="@android:style/Theme.Material.Light.NoActionBar">
    <activity android:name="org.optics.logfixture.FailureActivity" android:exported="true"/>
    <receiver android:name="org.optics.logfixture.FailureActivity\$Secondary" android:exported="false" android:process=":retry"/>
  </application>
</manifest>
MANIFEST
  "$tools/aapt2" link -I "$platform" --manifest "$output/AndroidManifest.xml" -o "$output/$app-unsigned.apk"
  zip -q -j "$output/$app-unsigned.apk" "$output/dex/classes.dex"
  "$tools/apksigner" sign --ks "$output/fixture.jks" --ks-pass pass:fixture123 --out "$output/$app.apk" "$output/$app-unsigned.apk"
done
