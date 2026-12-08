"""Drive the same loopback checkout through Optics main or the review branch."""
import asyncio
import base64
import contextlib
from concurrent.futures import ThreadPoolExecutor
import http.server
import json
import os
from pathlib import Path
import re
import socket
import statistics
import subprocess
import sys
import threading
import time

import fastmcp
import httpx

HERE = Path(__file__).resolve().parent
TOKEN = "synthetic-owner-bearer-926"
OTHER = "synthetic-other-bearer-423"
PAGE = b"""<!doctype html><title>Optics checkout</title>
<h1>Checkout</h1><label>Email <input id="email"></label>
<button id="pay" onclick="document.querySelector('#receipt').hidden=false">Place order</button>
<p id="receipt" hidden>Order placed</p><p hidden>synthetic-DOM-751</p>"""
CAPS = {"headless": True, "locator_timeout_ms": 175, "settle_timeout_ms": 200}
HEAD = {"Authorization": f"Bearer {TOKEN}"}
OTHER_HEAD = {"Authorization": f"Bearer {OTHER}"}
HOLD_ENTERED, HOLD_RELEASE = threading.Event(), threading.Event()


def show(label, value):
    print(label, json.dumps(value, ensure_ascii=False), flush=True)


class Checkout(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.endswith("/synthetic-hold"):
            HOLD_ENTERED.set()
            HOLD_RELEASE.wait(12)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Set-Cookie", "cart=synthetic-cookie-143")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def fixture():
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Checkout) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/synthetic-url-342"
        finally:
            server.shutdown()


@contextlib.contextmanager
def server(repo, surface, label, enabled=False, extra=None, store_args="", toolset="full"):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    flags = ["--transport", "http", "--toolset", toolset] if surface == "mcp" else []
    env = {**os.environ, "PYTHONPATH": str(repo), "OPTICS_API_TOKENS": f"owner:{TOKEN},other:{OTHER}",
           "OPTICS_FAILURE_EVIDENCE": "1" if enabled else "0",
           "OPTICS_EVENT_DRAIN_TIMEOUT_S": "0.01", **(extra or {})}
    env.pop("OPTICS_API_TOKEN", None)
    with (HERE / f"{label}-{surface}.server.log").open("w") as output:
        setup = (f"from optics_framework.common import failure_evidence as e; e.store = e.Store({store_args}); "
                 if store_args else "")
        process = subprocess.Popen(
            [sys.executable, "-c", setup + "from optics_framework.helper.cli import main; main()",
             surface, "--port", str(port), *flags], cwd=repo, env=env, stdout=output, stderr=output,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    assert process.poll() is None, f"server exited; see {output.name}"
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"startup timeout; see {output.name}")
            yield f"http://127.0.0.1:{port}", process.pid
        finally:
            process.terminate()
            try:
                process.wait(15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def rest_start(client, url, opt):
    fields = {"failure_evidence": True} if opt else {}
    response = client.post("/v1/sessions/start", json={
        "driver_sources": [{"playwright": {"capabilities": CAPS}}],
        "elements_sources": ["playwright_page_source", "playwright_find_element", "playwright_screenshot"],
        **fields,
    })
    response.raise_for_status()
    sid = response.json()["session_id"]
    path = f"/v1/sessions/{sid}"
    rest_step(client, path, "Launch App", [url]).raise_for_status()
    return path, response.json()


def rest_step(client, path, keyword, params):
    return client.post(f"{path}/action", json={"mode": "keyword", "keyword": keyword, "params": params})


def rest_checkout(client, path):
    for kw, params in [("Enter Text", ["css=#email", "synthetic-input-265"]),
                       ("Press Element", [["css=#synthetic-fallback-613", "css=#pay"]]),
                       ("Assert Presence", ["css=#receipt"])]:
        response = rest_step(client, path, kw, params)
        response.raise_for_status()
        show(f"REST {kw}", response.json()["status"])


def mcp_client(base, headers=HEAD, mode="auto"):
    return fastmcp.Client(fastmcp.client.transports.StreamableHttpTransport(f"{base}/mcp", headers=headers), mode=mode)


async def tool(client, name, sid="", **args):
    args.update({"session_id": sid} if sid else {})
    result = await client.call_tool(name, args, raise_on_error=False)
    return result.is_error, result.content[0].text, result.structured_content


async def mcp_start(client, url, opt):
    fields = {"failure_evidence": True} if opt else {}
    error, message, data = await tool(client, "start_session", driver="playwright", app=url, capabilities=CAPS, **fields)
    assert not error, message
    sid = re.search(r"session ([a-f0-9-]+)", message)[1]
    return sid, message, data


async def mcp_checkout(client, sid):
    for name, args in [("type_text", {"target": "css=#email", "text": "synthetic-input-265"}),
                       ("tap", {"target": "css=#pay"}),
                       ("check", {"present": ["Order placed"]})]:
        error, message, _ = await tool(client, name, sid, **args)
        assert not error, message
        show(f"MCP {name}", message.splitlines()[0])


def rest_before(repo, url):
    with server(repo, "serve", "before") as (base, pid), httpx.Client(base_url=base, headers=HEAD, timeout=30) as client:
        for mode in ("locator", "driver"):
            path, _ = rest_start(client, url, opt=False)
            rest_checkout(client, path)
            keyword, params = ("Launch App", ["http://127.0.0.1:1/synthetic-navigation-487"]) if mode == "driver" else ("Press Element", ["css=#synthetic-missing-840"])
            failed = rest_step(client, path, keyword, params)
            assert failed.is_error, failed.text
            show(f"REST {mode} failure", [failed.status_code, failed.json()])
            show("REST stop", client.delete(f"{path}/stop").status_code)
            checks = {name: client.get(path + name).status_code for name in ("/events", "/variables")}
            checks["/v1/failure-evidence/{ref}"] = client.get("/v1/failure-evidence/" + UNKNOWN).status_code
            show("REST after stop", checks)
        benchmark(client, url, False, "main")


async def mcp_before(repo, url):
    with server(repo, "mcp", "before") as (base, pid):
        async with mcp_client(base) as client:
            for mode in ("locator", "driver"):
                sid, _, _ = await mcp_start(client, url, opt=False)
                await mcp_checkout(client, sid)
                failed = await (tool(client, "launch_app", sid, app_identifier="http://127.0.0.1:1/synthetic-navigation-487") if mode == "driver"
                                else tool(client, "tap", sid, target="css=#synthetic-missing-840"))
                assert failed[0], failed
                show(f"MCP {mode} failure", failed)
                show("MCP stop", (await tool(client, "terminate_session", sid))[:2])
                show("MCP after stop observe", (await tool(client, "observe", sid))[:2])
                show("MCP after stop tools", [entry.name for entry in await client.list_tools() if "failure" in entry.name])


def benchmark(client, url, opt, label):
    path, _ = rest_start(client, url, opt)
    samples = []
    for index in range(85):
        start = time.perf_counter()
        reply = rest_step(client, path, "Assert Presence", ["css=#email"])
        reply.raise_for_status()
        if index >= 5:
            samples.append((time.perf_counter() - start) * 1000)
    client.delete(f"{path}/stop").raise_for_status()
    show("REST benchmark", {"mode": label, "samples": len(samples),
                            "median_ms": round(statistics.median(samples), 2), "p95_ms": round(sorted(samples)[75], 2)})


MISSING = "css=#synthetic-missing-840"
BAD_URL = "http://127.0.0.1:1/synthetic-navigation-487"
UNKNOWN = "0" * 32


def validate(record, code):
    assert set(record) == {"version", "omitted_steps", "steps"}
    assert record["version"] == 1
    steps = record["steps"]
    assert len(steps) <= 12
    for step in steps:
        assert set(step) == {"keyword", "status", "error_code", "attempts", "lookup_ms", "strategy"}
        assert set(step["lookup_ms"]) <= {"Text", "XPath", "OCR", "Image"}
        assert all(set(attempt) == {"status", "error_code"} for attempt in step["attempts"])
    assert "synthetic" not in json.dumps(record)
    assert steps[-1]["error_code"] == code and steps[-1]["status"] == "failed"
    assert all(step["status"] == "success" for step in steps[:-1])
    assert any(step["keyword"] == "enter_text" for step in steps)
    assert any(step["keyword"] == "press_element" for step in steps)


def rest_after(repo, url):
    endpoint = "/v1/failure-evidence/"
    with server(repo, "serve", "disabled") as (base, _), httpx.Client(base_url=base, headers=HEAD, timeout=60) as client:
        path, started = rest_start(client, url, True)
        assert "failure_evidence_ref" not in started
        assert rest_step(client, path, "Launch App", [BAD_URL]).is_error
        assert client.delete(path + "/stop").is_success
        show("REST operator off with opt-in", client.get(endpoint + UNKNOWN).status_code)
        benchmark(client, url, False, "branch off")
    with server(repo, "serve", "after", True) as (base, _), httpx.Client(base_url=base, headers=HEAD, timeout=60) as client:
        path, started = rest_start(client, url, False)
        assert "failure_evidence_ref" not in started
        assert rest_step(client, path, "Launch App", [BAD_URL]).is_error
        assert client.delete(path + "/stop").is_success
        show("REST enabled without opt-in", client.get(endpoint + UNKNOWN).status_code)
        path, started = rest_start(client, url, True)
        clean = started["failure_evidence_ref"]
        assert client.delete(path + "/stop").is_success
        assert client.get(endpoint + clean).status_code == 404
        show("REST clean stop", client.get(endpoint + clean).json())
        for name, keyword, params, code in (
            ("locator", "Press Element", [MISSING], "E0201"),
            ("driver", "Launch App", [BAD_URL], "E0102"),
        ):
            path, started = rest_start(client, url, True)
            ref = started["failure_evidence_ref"]
            rest_checkout(client, path)
            failed = rest_step(client, path, keyword, params)
            assert failed.json()["detail"]["code"] == code
            assert client.delete(path + "/stop").is_success
            with ThreadPoolExecutor(max_workers=6) as pool:
                own = list(pool.map(lambda _: client.get(endpoint + ref).json(), range(8)))
            assert all(record == own[0] for record in own)
            record = own[0]
            validate(record, code)
            assert record["steps"][2]["attempts"] == [
                {"status": "failed", "error_code": "E0201"},
                {"status": "success", "error_code": None},
            ]
            denied = client.get(endpoint + ref, headers=OTHER_HEAD)
            unknown = client.get(endpoint + UNKNOWN, headers=OTHER_HEAD)
            assert (denied.status_code, denied.content) == (404, unknown.content)
            show(f"REST {name} after stop", {"status": 200, "artifact": record, "bytes": len(client.get(endpoint + ref).content)})
            show(f"REST {name} other caller and unknown", [denied.status_code, denied.json(), unknown.status_code, unknown.json()])
        benchmark(client, url, True, "branch opted in")
    with server(repo, "serve", "restart", True) as (base, _):
        reply = httpx.get(base + endpoint + ref, headers=HEAD)
        assert reply.status_code == 404
        show("REST after restart", [reply.status_code, reply.json()])
    with server(repo, "serve", "bounds", True, store_args="limit=2, ttl=3") as (base, _):
        with httpx.Client(base_url=base, headers=HEAD, timeout=60) as client:
            refs = []
            for number in range(3):
                path, started = rest_start(client, url, True)
                refs.append(started["failure_evidence_ref"])
                assert rest_step(client, path, "Launch App", [BAD_URL]).is_error
                assert client.delete(path + "/stop").is_success
            statuses = [client.get(endpoint + ref).status_code for ref in refs]
            assert statuses == [404, 200, 200], statuses
            show("REST injected two-record capacity", statuses)
            time.sleep(3.1)
            statuses = [client.get(endpoint + ref).status_code for ref in refs]
            assert statuses == [404, 404, 404], statuses
            show("REST injected three-second TTL", statuses)


async def mcp_disabled(repo, url):
    with server(repo, "mcp", "mcp-off") as (base, _):
        async with mcp_client(base) as client:
            sid, start, _ = await mcp_start(client, url, True)
            assert "Failure evidence reference:" not in start
            failed = await tool(client, "launch_app", sid, app_identifier=BAD_URL)
            assert failed[0] and "E0102" in failed[1]
            assert not (await tool(client, "terminate_session", sid))[0]
            missing = await tool(client, "get_failure_evidence", ref=UNKNOWN)
            assert missing[0]
            show("MCP operator off with opt-in", missing)


async def mcp_after(repo, url):
    with server(repo, "mcp", "after", True) as (base, _):
        async with mcp_client(base) as client, mcp_client(base, OTHER_HEAD) as other, mcp_client(base) as same_token:
            sid, start, _ = await mcp_start(client, url, False)
            assert "Failure evidence reference:" not in start
            assert not (await tool(client, "terminate_session", sid))[0]
            sid, start, _ = await mcp_start(client, url, True)
            clean = re.search(r"Failure evidence reference: ([0-9a-f]{32})", start)[1]
            assert not (await tool(client, "terminate_session", sid))[0]
            assert (await tool(client, "get_failure_evidence", ref=clean))[0]
            for mode, code in [("locator", "E0201"), ("driver", "E0102")]:
                sid, start, _ = await mcp_start(client, url, True)
                ref = re.search(r"Failure evidence reference: ([0-9a-f]{32})", start)[1]
                await mcp_checkout(client, sid)
                failed = await (tool(client, "launch_app", sid, app_identifier=BAD_URL) if mode == "driver"
                                else tool(client, "tap", sid, target=MISSING))
                assert failed[0] and code in failed[1], failed
                show(f"MCP {mode} failure", failed)
                assert not (await tool(client, "terminate_session", sid))[0]
                own = await tool(client, "get_failure_evidence", ref=ref)
                assert not own[0], own
                validate(json.loads(own[1]), code)
                show(f"MCP {mode} after stop", own)
                reconnected = await tool(same_token, "get_failure_evidence", ref=ref)
                assert reconnected == own, reconnected
                show(f"MCP {mode} same named caller reconnected", not reconnected[0])
                for connection in (other,):
                    denied = await tool(connection, "get_failure_evidence", ref=ref)
                    assert denied == await tool(connection, "get_failure_evidence", ref=UNKNOWN)
                    assert denied[0]
                    show(f"MCP {mode} other connection", denied)


def screenshot_checkout(repo, url):
    with server(repo, "serve", "checkout-screen") as (base, _):
        with httpx.Client(base_url=base, headers=HEAD, timeout=60) as client:
            path, _ = rest_start(client, url, False)
            try:
                rest_checkout(client, path)
                reply = client.get(path + "/screenshot")
                reply.raise_for_status()
                png = base64.b64decode(reply.json()["data"]["result"])
                assert png.startswith(b"\x89PNG")
                (HERE / "screens").mkdir(exist_ok=True)
                (HERE / "screens" / "checkout-live.png").write_bytes(png)
            finally:
                client.delete(path + "/stop").raise_for_status()


async def mcp_legacy(repo, url):
    with server(repo, "mcp", "legacy", True) as (base, _):
        async with mcp_client(base, mode="legacy") as client, mcp_client(base, mode="legacy") as same_token:
            sid, start, _ = await mcp_start(client, url, True)
            ref = re.search(r"Failure evidence reference: ([0-9a-f]{32})", start)[1]
            failed = await tool(client, "launch_app", sid, app_identifier=BAD_URL)
            assert failed[0] and "E0102" in failed[1], failed
            assert not (await tool(client, "terminate_session", sid))[0]
            own = await tool(client, "get_failure_evidence", ref=ref)
            assert not own[0], own
            denied = await tool(same_token, "get_failure_evidence", ref=ref)
            assert denied == await tool(same_token, "get_failure_evidence", ref=UNKNOWN)
            show("Legacy MCP owner after stop", own)
            show("Legacy MCP different connection with same token", denied)
            connection = client.transport._session_id
            assert connection
            async with mcp_client(base, {**HEAD, "mcp-session-id": connection}, mode="2026-07-28") as modern:
                denied = await tool(modern, "get_failure_evidence", ref=ref)
                assert denied[0] and denied == await tool(modern, "get_failure_evidence", ref=UNKNOWN), denied
                show("Modern MCP cannot select a legacy owner using a transport header", denied)


async def mcp_cancellation(repo, url):
    with server(repo, "mcp", "cancel", True, {"OPTICS_MCP_CALL_TIMEOUT_S": "2"}, toolset="core") as (base, _):
        async with mcp_client(base) as client:
            sid, start, _ = await mcp_start(client, url, True)
            ref = re.search(r"Failure evidence reference: ([0-9a-f]{32})", start)[1]
            pending = asyncio.create_task(tool(client, "launch_app", sid, app=url + "/synthetic-hold"))
            try:
                assert await asyncio.to_thread(HOLD_ENTERED.wait, 8)
                pending.cancel()
                try:
                    await pending
                except asyncio.CancelledError:
                    show("MCP client cancelled live Chromium navigation", True)
                # Allow the server deadline to settle the cancelled request or set the existing busy flag.
                # A valid response before then can only arrive when the blocked driver releases the lock.
                busy = await tool(client, "observe", sid)
                assert busy[0] and ("busy" in busy[1] or "Did not finish" in busy[1]), busy
                show("MCP while driver still blocked", busy)
            finally:
                HOLD_RELEASE.set()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                observed = await tool(client, "observe", sid)
                if not observed[0]:
                    break
                await asyncio.sleep(0.05)
            assert not observed[0], observed
            assert not (await tool(client, "terminate_session", sid))[0]
            missing = await tool(client, "get_failure_evidence", ref=ref)
            assert missing == await tool(client, "get_failure_evidence", ref=UNKNOWN)
            show("MCP after driver settled and session stopped", missing)


if __name__ == "__main__":
    repo = Path(sys.argv[1]).resolve()
    with fixture() as url:
        if sys.argv[2:] == ["mcp-off"]:
            asyncio.run(mcp_disabled(repo, url))
        elif sys.argv[2:] == ["screenshot"]:
            screenshot_checkout(repo, url)
        elif sys.argv[2:] == ["legacy"]:
            asyncio.run(mcp_legacy(repo, url))
        elif sys.argv[2:] == ["cancellation"]:
            asyncio.run(mcp_cancellation(repo, url))
        elif sys.argv[2:] == ["after"]:
            rest_after(repo, url)
            asyncio.run(mcp_after(repo, url))
        else:
            rest_before(repo, url)
            asyncio.run(mcp_before(repo, url))
