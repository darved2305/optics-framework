"""Run against a paired airhand, or bridge its serial fixture to real emulator input with --emulator."""
import argparse
import base64
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import subprocess
import time

from optics_framework.common.error import Code, OpticsError
from optics_framework.optics import Optics

TARGET = "org.optics.logfixture.target"
NOISE = "org.optics.logfixture.noise"
ACTIVITY = "org.optics.logfixture.FailureActivity"
SECRET = "optics-fixture-only-v6Q8"


def adb(serial, *args):
    return subprocess.run(
        [os.getenv("OPTICS_REAL_ADB", "adb"), "-s", serial, *args], check=True, capture_output=True, timeout=10,
    ).stdout


def wait_for_text(serial, text):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        adb(serial, "shell", "uiautomator", "dump", "/sdcard/optics-fixture-window.xml")
        if text.encode() in adb(serial, "shell", "cat", "/sdcard/optics-fixture-window.xml"):
            return
    raise AssertionError(f"Screen did not show {text!r}")


def collector_processes(serial):
    return [line for line in adb(serial, "shell", "ps", "-A", "-o", "USER,PID,ARGS").decode().splitlines()
            if re.search(r"\blogcat\b", line) and "--uid=" in line]


def ready(serial, fatal=False):
    for package in (NOISE, TARGET):
        adb(serial, "shell", "am", "force-stop", package)
    flags = ("--ez", "fatal", "true") if fatal else ()
    adb(serial, "shell", "am", "start", "-W", "-n", f"{TARGET}/{ACTIVITY}", *flags)
    wait_for_text(serial, "Checkout ready")


def tap(optics, serial, fixture, width, height, x, y):
    before = len(fixture.commands) if fixture else 0
    optics.press_by_coordinates(str(x), str(y))
    if fixture is not None:
        commands = [command for command in fixture.commands[before:] if command[0] == "tap"]
        assert len(commands) == 1, commands
        _, fx, fy = commands[0]
        adb(serial, "shell", "input", "tap", str(round(float(fx) * width)), str(round(float(fy) * height)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--dongle-port")
    parser.add_argument("--host")
    parser.add_argument("--emulator", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tap", nargs=2, type=int)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.emulator:
        from airhand.testing import FakeDongle
        dongle = FakeDongle(firmware="airhand 0.1.6", hosts=[("AA:BB:CC:DD:EE:FF", "Phone")])
    else:
        dongle = nullcontext()
        assert args.dongle_port and args.host and args.tap

    ready(args.serial)
    assert not collector_processes(args.serial)
    width, height = map(int, re.findall(rb"(\d+)x(\d+)", adb(args.serial, "shell", "wm", "size"))[-1])
    x, y = args.tap or (width // 2, round(height * 0.55))
    with dongle as fixture:
        caps = {"platform": "android", "brightness": None, "frame": {"width": width, "height": height},
                "port": fixture.port if fixture else args.dongle_port}
        if args.host or fixture:
            caps["host"] = args.host or "Phone"
        if not args.baseline:
            caps["app_logs"] = {"package": TARGET}
        optics = Optics()
        start = time.perf_counter()
        optics.setup(config={
            "driver_sources": [{"ble": {"enabled": True, "capabilities": caps}}],
            "elements_sources": [{"usb_screenshot": {"enabled": True, "capabilities": {"serial": args.serial}}}],
            "execution_output_path": str(args.output / "execution"),
            "save_captures": False,
        })
        print(f"setup_ms={(time.perf_counter()-start)*1000:.1f}")
        try:
            optics.store_element("fixture_password", SECRET)
            (args.output / "01-ready.png").write_bytes(base64.b64decode(optics.capture_screenshot()))
            adb(args.serial, "shell", "am", "start", "-W", "-n", f"{NOISE}/{ACTIVITY}", "--ez", "emit_noise", "true")
            adb(args.serial, "shell", "am", "start", "-W", "-n", f"{TARGET}/{ACTIVITY}")
            wait_for_text(args.serial, "Checkout ready")
            tap(optics, args.serial, fixture, width, height, x, y)
            wait_for_text(args.serial, "Checkout failed")
            (args.output / "02-failed.png").write_bytes(base64.b64decode(optics.capture_screenshot()))
            start = time.perf_counter()
            if args.baseline:
                try:
                    optics.get_logs(level="error")
                except OpticsError as error:
                    print(f"get_logs_ms={(time.perf_counter()-start)*1000:.1f} {error}")
                    assert error.code == Code.E0105
                else:
                    raise AssertionError("Expected main to refuse Get Logs")
                return

            rows = optics.get_logs(level="error", since_last_call=True)
            print(f"first_get_logs_ms={(time.perf_counter()-start)*1000:.1f}")
            print(json.dumps(rows, indent=2))
            assert any("CHECKOUT_FAILED" in row["message"] and "***" in row["message"] for row in rows)
            assert all("OTHER_APP" not in row["message"] and SECRET not in row["message"] for row in rows)
            assert optics.get_logs(level="all", contains=SECRET) == []
            print("contains synthetic secret -> []")
            end = time.monotonic() + 5
            while True:
                retained = optics.get_logs(level="all", contains="CHECKOUT_SECONDARY")
                if retained or time.monotonic() > end:
                    break
                time.sleep(0.1)
            assert retained
            print(f"secondary_process -> {retained[0]['message']}")
            assert optics.get_logs(level="error", since_last_call=True) == []
            print("incremental after first call -> []")
            assert optics.get_logs(level="error", contains="OTHER_APP") == []
            print("contains other app marker -> []")
            first = next(row for row in rows if "CHECKOUT_FAILED" in row["message"])
            ready(args.serial)
            wait_for_text(args.serial, "Checkout ready")
            tap(optics, args.serial, fixture, width, height, x, y)
            wait_for_text(args.serial, "Checkout failed")
            restarted = optics.get_logs(level="error", since_last_call=True, contains="CHECKOUT_FAILED")
            assert len(restarted) == 1 and restarted[0]["message"] != first["message"]
            print(f"restart -> {restarted[0]['message']}")
            assert optics.get_logs(level="error", since_last_call=True) == []
            assert len(optics.get_logs(level="error", contains="CHECKOUT_FAILED")) == 2
            ready(args.serial, fatal=True)
            tap(optics, args.serial, fixture, width, height, x, y)
            end = time.monotonic() + 5
            while True:
                fatal = optics.get_logs(level="error", contains="OPTICS_CONTROLLED_CRASH")
                if fatal or time.monotonic() > end:
                    break
                time.sleep(0.1)
            assert fatal
            print(f"fatal -> {fatal[0]['message']}")
            assert any("FATAL EXCEPTION" in row["message"] for row in optics.get_logs(level="error"))
            (args.output / "03-after-crash.png").write_bytes(base64.b64decode(optics.capture_screenshot()))
        finally:
            optics.quit()
    remaining = collector_processes(args.serial)
    print("collector_processes_on_device:", remaining)
    assert remaining == []


if __name__ == "__main__":
    main()
