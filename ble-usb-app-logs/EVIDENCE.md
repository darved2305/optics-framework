# Android BLE and USB Get Logs evidence

## What ran

All measurements were taken on December 8, 2026, on a MacBook Pro with Apple M6, macOS 27.2.1 (26B7131). ADB client 37.0.1-15733141 connected to the running Android SDK Platform Tools ADB server 37.0.3 (16887417), with the native LIBADBUSB backend. Android Emulator 37.3.10.0 (16970787) ran Google APIs Android 14, arm64, build `UE1A.230829.050/12077443`, at 320 × 640. The airhand fixture answered over a macOS PTY with simulated firmware identity `airhand 0.1.6 id=FAKE0001`. The emulated session used real Package Manager, Logcat, SDK screenshots and a FastMCP 4.0.3 stdio process. There was no physical phone or dongle attached.

| Proof | Observed |
| --- | --- |
| Main `d99226bd7541415b09615b10296e280478f4f05e` | The screenshot showed the failure. The local keyword returned `E0105` in 0.7 ms. |
| Local branch | The first keyword call returned the masked application failure in 113.1 ms. The independent noise marker and synthetic secret returned no matches. |
| Process attribution | Original app PID 11634, retry process PID 11766, restarted app PID 11985, and fatal crash PID 12213. Both APKs emitted actual Android log records. |
| Stdio MCP | `run_keyword get_logs` returned one masked checkout error in 128.2 ms, then zero rows on the next incremental call. The screenshot resource returned the same failed app screen. |
| Device retention | The independent app's marker was still readable from Logcat after the journey. No command cleared any log buffer. |
| Teardown | No collector remained after closing either successful journey. The process fixture tests also covered disconnection, timeout, excessive output and failed identity. |

[Before and after screenshot](before-after.png) · [Original main ready and failed screenshots](main/) · [Original branch screenshots](branch/) · [Stdio screenshots](mcp/)

## Commands

The emulator ran with the Android SDK ARM64 Google APIs API 34 image:

```bash
export ANDROID_AVD_HOME="$(mktemp -d /tmp/optics-ble-logs.XXXXXX)"
printf 'no\n' | avdmanager create avd -n OpticsBleLogs -k 'system-images;android-34;google_apis;arm64-v8a'
emulator -avd OpticsBleLogs -port 5584 -no-window -no-audio -no-snapshot -gpu swiftshader_indirect
adb devices -l
adb -s emulator-5584 shell getprop ro.build.fingerprint
adb -s emulator-5584 shell cmd package list packages -U org.optics.logfixture
```

Set `ANDROID_SDK_ROOT` and point `OPTICS_PYTHON` at a Python environment with Optics' test extras. Set `base` to the directory containing these evidence files and `branch` to the local PR checkout.

```bash
base="/path/to/ble-usb-app-logs"
branch="/path/to/optics-feature-checkout"
fixture_build=$(mktemp -d /tmp/optics-log-fixtures.XXXXXX)
"$base/build-fixtures.sh" "$fixture_build"
adb -s emulator-5584 install "$fixture_build/target.apk"
adb -s emulator-5584 install "$fixture_build/noise.apk"

git -C "$branch" worktree add --detach /tmp/optics-ble-logs-main d99226bd
PYTHONPATH=/tmp/optics-ble-logs-main "$OPTICS_PYTHON" "$base/journey.py" \
  --baseline --emulator --serial emulator-5584 --output "$base/main"

export OPTICS_REAL_ADB="$(command -v adb)"
export PATH="$base/emulator-adapter:$PATH"
export PYTHONPATH="$branch"
"$OPTICS_PYTHON" "$base/journey.py" \
  --emulator --serial emulator-5584 --output "$base/branch"
"$OPTICS_PYTHON" "$base/mcp_journey.py" "$base/mcp"
"$OPTICS_PYTHON" "$base/probe-adb.py"
```

The emulator adapter only adds `usb:emulator-evidence` to the emulator's discovery row. The airhand fixture receives the normal serial tap command and the harness forwards the returned coordinates to `adb shell input tap`. All other ADB operations, APK log writes, binary packets, filters, and screenshot pixels are real. The synthetic secret was registered through Optics' existing secret handling.

The production app-log command uses this shape, with the timeout and epoch set per poll:

```bash
adb -t TRANSPORT_ID shell -T "trap '' HUP; exec timeout -k 0.2 SECONDS \
  logcat -B -b main -b crash --uid=PACKAGE_UID -t EPOCH_SECONDS.NANOSECONDS"
```

An intentionally idle, unguarded `-T` stream exceeded a host-only 800 ms deadline and briefly left an Android shell behind. A first watchdog probe showed that ADB could terminate the watchdog while its Logcat child stayed alive. The final command keeps the watchdog alive on hangup so it can reap its child. The [guarded stream probe](adb-probes.txt) killed the ADB client before the Android deadline at 256.9 ms and found zero device or host collectors by 517.5 ms. The ordinary poll and the timeout probe use `adb shell -T` so the host gets the device-side exit status.

## Physical Android acceptance pending

Plug in an authorized USB-debugging Android phone and the airhand dongle. Record the phone model, Android build, ADB version, actual dongle model, firmware, and transport ID. Install the two fixture APKs using the physical serial. Use a clean environment without `emulator-adapter` on `PATH`.

Run the main and branch commands with `--serial SERIAL --host HOST --dongle-port PORT --tap X Y` and remove `--emulator`. Use the center of the fixture's **Submit order** button for the physical screen. Keep `--baseline` on the main run. That mode emits the tap only through the real dongle. The App Management keyword supplies the failure record. Repeat the app restart, noise/secret, teardown and screenshot checks. Use those same device flags with `mcp_journey.py OUTPUT_DIR` for the stdio run. During a separate trial, unplug the device during a read and verify `E0106` and zero host collectors after the deadline. After reconnect, verify there are no device readers and a new session is required.

## iOS follow-up

This host had no paired iOS device, `idevicesyslog`, `idevice_id`, or full Xcode installation providing `devicectl`. Run the following on a Mac with a trusted device and the intended tool versions. Record the full iOS build and tool version.

```bash
idevice_id -l
idevicepair -u "$UDID" validate
idevicesyslog --version
idevicesyslog --help
idevicesyslog -u "$UDID" -x -p "$EXECUTABLE"
```

Obtain the expected bundle identifier and executable name from the signed test app and verify installation on the selected UDID. Run a second app with a distinct marker and, if possible, the same executable name under a different bundle ID. Test both across relaunch and log replay. The documented filter matches process name or PID, which alone cannot establish bundle ownership. Require verified bundle/process attribution from the device API before returning records. If that mapping is unavailable, leave iOS at `E0105`. Verify bounds, masking before filtering, and exit after unplug in the physical journey before documenting iOS support.

## Repository checks

- `pytest -o addopts= tests/units -q --tb=short` reported 1,348 passed, 22 skipped, and two expected failures in 126.47 seconds.
- `poetry run pre-commit run --files` passed all applicable hooks. Commitizen passed the commit-message check.
- `poetry build` built the wheel and source distribution. `git diff upstream/main...HEAD --check` passed.

## Upstream review

Reviewed the scoring evidence for #1591 and kept the existing keyword and session log contract. At the initial check, upstream and fork main both pointed to the audited commit. The local change is commit `c5541579`. #1656 addresses additional surfaces, #1699 remote scoping for current drivers, #1945 Appium platforms, and #1863 a separate airhand firmware/transport migration. This worktree started from upstream main and uses its current airhand dependency.

- [Issue #1646](https://github.com/mozarkai/optics-framework/issues/1646)
- [#1591 scoring evidence](https://github.com/mozarkai/optics-framework-org/blob/main/content/leaderboard/reviews.json)
- [Related #1656](https://github.com/mozarkai/optics-framework/pull/1656) · [#1699](https://github.com/mozarkai/optics-framework/pull/1699) · [#1945](https://github.com/mozarkai/optics-framework/pull/1945) · [#1863](https://github.com/mozarkai/optics-framework/pull/1863)
- [Android Logcat](https://developer.android.com/tools/logcat) · [ADB](https://developer.android.com/tools/adb) · [AOSP binary log header](https://android.googlesource.com/platform/system/logging/+/refs/heads/main/liblog/include/log/log_read.h)
- [Sauce Labs real-device log artifacts](https://docs.saucelabs.com/mobile-apps/real-device-access-api/real-device-access-api-test-results/) · [idevicesyslog manual](https://manpages.debian.org/unstable/libimobiledevice-utils/idevicesyslog.1.en.html) · [Appium XCUITest log capabilities](https://appium.github.io/appium-xcuitest-driver/latest/reference/capabilities/)
