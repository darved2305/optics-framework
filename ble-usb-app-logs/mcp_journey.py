"""Use real stdio MCP with a physical airhand or the Android emulator evidence adapter."""
import argparse
import asyncio
import base64
from contextlib import nullcontext
import os
from pathlib import Path
import re
import sys
import time

from airhand.testing import FakeDongle
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from journey import ACTIVITY, NOISE, SECRET, TARGET, adb, collector_processes, ready, wait_for_text


async def run(output, serial, port, host, tap):
    await asyncio.to_thread(ready, serial)
    assert collector_processes(serial) == []
    width, height = map(int, re.findall(rb"(\d+)x(\d+)", adb(serial, "shell", "wm", "size"))[-1])
    x, y = tap or (width // 2, round(height * 0.55))
    dongle_device = (nullcontext() if port else
                     FakeDongle(firmware="airhand 0.1.6", hosts=[("AA:BB:CC:DD:EE:FF", host)]))
    with dongle_device as dongle:
        transport = StdioTransport(
            sys.executable,
            args=["-c", "from optics_framework.helper.mcp_server import run_mcp_server; run_mcp_server('stdio')"],
            env={**os.environ, "OPTICS_NO_FEEDBACK": "1", "OPTICS_MCP_ALLOW_COORDINATE_TAPS": "1"},
            cwd=str(output.resolve()),
            log_file=output / "server-stderr.txt",
        )
        async with Client(transport) as client:
            start = await client.call_tool("start_session", {
                "devices": {"qa": {
                    "driver": "ble",
                    "capabilities": {"port": dongle.port if dongle else port, "host": host, "platform": "android", "brightness": None,
                                     "frame": {"width": width, "height": height}, "app_logs": {"package": TARGET}},
                    "elements_sources": [{"usb_screenshot": {"capabilities": {"serial": serial}}}],
                    "values": {"fixture_password": SECRET},
                }},
                "text_detection": [], "image_detection": [],
            })
            print(start.content[0].text)
            session = re.search(r"session (\S+) \(qa, ble\)", start.content[0].text)
            assert session is not None
            sid = session[1]
            uri = f"optics://session/{sid}/screenshot"
            ready_png = (await client.read_resource(uri))[0]
            (output / "01-ready.png").write_bytes(base64.b64decode(ready_png.blob))
            await asyncio.to_thread(adb, serial, "shell", "am", "start", "-W", "-n", f"{NOISE}/{ACTIVITY}",
                                    "--ez", "emit_noise", "true")
            await asyncio.to_thread(adb, serial, "shell", "am", "start", "-W", "-n", f"{TARGET}/{ACTIVITY}")
            await asyncio.to_thread(wait_for_text, serial, "Checkout ready")
            clicked = await client.call_tool("run_keyword", {"session_id": sid, "keyword": "press_by_coordinates",
                                                             "params": {"coor_x": str(x), "coor_y": str(y)}})
            print(clicked.content[0].text)
            if dongle is not None:
                _, frac_x, frac_y = [words for words in dongle.commands if words[0] == "tap"][-1]
                await asyncio.to_thread(adb, serial, "shell", "input", "tap",
                                        str(round(float(frac_x) * width)), str(round(float(frac_y) * height)))
            await asyncio.to_thread(wait_for_text, serial, "Checkout failed")
            failed_png = (await client.read_resource(uri))[0]
            (output / "02-failed.png").write_bytes(base64.b64decode(failed_png.blob))
            args = {"session_id": sid, "keyword": "get_logs"}
            tick = time.perf_counter()
            records = (await client.call_tool("run_keyword", args | {
                "params": {"level": "error", "since_last_call": "true", "contains": "CHECKOUT_FAILED"},
            })).content[0].text
            print(f"mcp_get_logs_ms={(time.perf_counter()-tick)*1000:.1f}")
            print(records)
            assert "CHECKOUT_FAILED" in records and "secret=****" in records
            assert SECRET not in records and "OTHER_APP" not in records
            empty = (await client.call_tool("run_keyword", args | {
                "params": {"level": "error", "since_last_call": "true", "contains": "CHECKOUT_FAILED"},
            })).content[0].text
            print(empty)
            assert "CHECKOUT_FAILED" not in empty
            await client.call_tool("terminate_session", {"session_id": sid})
    print(f"collector_processes_on_device: {collector_processes(serial)}")
    assert collector_processes(serial) == []


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--serial", default="emulator-5584")
    parser.add_argument("--dongle-port")
    parser.add_argument("--host", default="Phone")
    parser.add_argument("--tap", nargs=2, type=int)
    args = parser.parse_args()
    if args.serial != "emulator-5584" and (not args.dongle_port or not args.tap):
        parser.error("Provide --dongle-port and --tap for a physical device")
    args.output.mkdir(parents=True, exist_ok=True)
    asyncio.run(run(args.output, args.serial, args.dongle_port, args.host, args.tap))
