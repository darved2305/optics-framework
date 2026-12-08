"""Use a deliberately idle stream to test device cleanup after a host deadline."""
import re
import shutil
import subprocess
import time

from optics_framework.common.android_usb import AndroidUsbDevice
from optics_framework.common.error import Code, OpticsError

adb = shutil.which("adb")
serial = "emulator-5584"
devices = subprocess.check_output([adb, "devices", "-l"], text=True, timeout=5)
transport = re.search(rf"^{serial}.*transport_id:(\d+)", devices, re.M)[1]
device = AndroidUsbDevice(adb, serial, transport)


def target(*args):
    return subprocess.check_output(device.command(*args), text=True, timeout=5)


def collectors(uid):
    return [line for line in target("shell", "ps", "-A", "-o", "USER,PID,ARGS").splitlines()
            if "logcat" in line and f"--uid={uid}" in line]


def host_collectors():
    ps = subprocess.check_output(["ps", "-axo", "comm,args"], text=True, timeout=5)
    return [line for line in ps.splitlines() if line.split() and line.split()[0].endswith("/adb")
            and "logcat -B" in line]


packages = target("shell", "cmd", "package", "list", "packages", "-U", "org.optics.logfixture")
uid = re.search(r"\.target uid:(\d+)", packages)[1]
noise_uid = re.search(r"\.noise uid:(\d+)", packages)[1]
print("device_collectors_before =", collectors(uid))
started = time.monotonic()
command = ("shell", "-T", "trap '' HUP; exec timeout", "-k", "0.2", "0.45",
           "logcat", "-B", "-b", "main", f"--uid={uid}", "-T", "2100000000.000000000")
print("guarded stream diagnostic command =", device.command(*command))
try:
    device.read(*command, deadline=started + 0.25, limit=8192)
except OpticsError as error:
    print(f"host_deadline_wall_ms = {(time.monotonic()-started)*1000:.1f}; {error}")
    assert error.code == Code.E0102 and "timed out" in str(error)
else:
    raise AssertionError("fixture stream must reach the deadline")
limit = started + 2
remaining = collectors(uid)
while remaining and time.monotonic() < limit:
    time.sleep(0.05)
    remaining = collectors(uid)
assert not remaining
print(f"first_zero_device_collectors_ms = {(time.monotonic()-started)*1000:.1f}")
print("device_collectors_after =", remaining)
print("host_collectors_after =", host_collectors())
assert not host_collectors()
noise = target("shell", "-T", "logcat", "-d", "-v", "brief", f"--uid={noise_uid}", "-s", "OpticsFixture:E")
marker = [line for line in noise.splitlines() if "OTHER_APP" in line]
print("noise remains in device ring =", marker[-1])
