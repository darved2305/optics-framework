"""Render captured HTTP/MCP output and screenshot the report in Chromium."""
import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE / "screens"
OUT.mkdir(exist_ok=True)


def value(file, key):
    line = next(l for l in (HERE / file).read_text().splitlines() if l.startswith(key + " "))
    return json.loads(line[len(key) + 1:])


def item(tag, content):
    return f"<{tag}>{html.escape(content)}</{tag}>"


def record_view(record):
    rows = []
    for step in record["steps"]:
        attempts = " → ".join(a["error_code"] or "success" for a in step["attempts"])
        lookup = ", ".join(f"{name} {elapsed:g} ms" for name, elapsed in step["lookup_ms"].items())
        rows.append(f'<tr class="{step["status"]}">' + "".join(item("td", cell) for cell in (
            step["keyword"], step["status"], step["error_code"] or "—", attempts or "—", lookup or "—",
        )) + "</tr>")
    return ("<table><thead><tr><th>Keyword</th><th>Final status</th><th>Code</th><th>Attempts</th>"
            "<th>Lookup timings</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


CSS = """
* {box-sizing:border-box} body {margin:0;background:#0d1522;color:#edf3f9;font:17px system-ui;padding:40px 48px}
header {border-bottom:1px solid #35445a;padding-bottom:19px;margin-bottom:24px}
.kicker {color:#77ded1;font:700 13px system-ui;letter-spacing:2px;text-transform:uppercase}
h1 {font-size:36px;letter-spacing:-1px;margin:7px 0}
h2 {font-size:21px;margin:0 0 12px} h3 {font-size:17px;color:#99e0d6;margin:18px 0 8px}
p {color:#a9b7c9;margin:8px 0 0} article {background:#172336;border:1px solid #35445a;border-radius:12px;padding:20px;margin:0 0 16px}
pre {color:#cbd8e7;white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 Menlo, Consolas, monospace;margin:8px 0 0}
table {border-collapse:collapse;width:100%;font:15px/1.3 Menlo, Consolas, monospace}
th,td {text-align:left;border-bottom:1px solid #35445a;padding:8px 10px}
th {color:#afc1d6}.failed {color:#ffac98}.success {color:#daefe9}
"""


def rest_report():
    after_locator = value("after.jsonl", "REST locator after stop")
    after_driver = value("after.jsonl", "REST driver after stop")
    before = value("before.jsonl", "REST after stop")
    locator = value("before.jsonl", "REST locator failure")
    driver = value("before.jsonl", "REST driver failure")
    return f"""
<article><h2>Before · main d99226b</h2>
{item("pre", "During the run: HTTP " + str(locator[0]) + " " + locator[1]["detail"]["code"] +
      " for the locator, HTTP " + str(driver[0]) + " " + driver[1]["detail"]["code"] + " for navigation.")}
{item("pre", "After DELETE /stop → 200: " + json.dumps(before))}</article>
<article><h2>After · owner fetches the version 1 record after stop</h2>
<h3>HTTP {after_locator["status"]} · locator miss</h3>{record_view(after_locator["artifact"])}
<h3>HTTP {after_driver["status"]} · Chromium navigation refused</h3>{record_view(after_driver["artifact"])}
</article><article><h2>Another caller gets the same reply as an unknown reference</h2>
{item("pre", json.dumps(value("after.jsonl", "REST locator other caller and unknown")))}</article>
"""


def mcp_report():
    after_locator = value("after.jsonl", "MCP locator after stop")
    after_driver = value("after.jsonl", "MCP driver after stop")
    before_tools = value("before.jsonl", "MCP after stop tools")
    before_end = value("before.jsonl", "MCP after stop observe")[1].splitlines()[0]
    return f"""
<article><h2>Before · main d99226b</h2>
{item("pre", before_end)}
{item("pre", "Failure evidence tools in tools/list: " + json.dumps(before_tools))}</article>
<article><h2>After · get_failure_evidence returns the completed keyword sequence</h2>
<h3>Locator miss · is_error: {str(after_locator[0]).lower()}</h3>{record_view(json.loads(after_locator[1]))}
<h3>Navigation refused · is_error: {str(after_driver[0]).lower()}</h3>{record_view(json.loads(after_driver[1]))}
</article><article><h2>Another named caller</h2>
{item("pre", json.dumps(value("after.jsonl", "MCP locator other connection")))}</article>
"""


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1)
    for surface, content in (("REST", rest_report()), ("HTTP MCP", mcp_report())):
        page.set_content(f"""<!doctype html><meta charset=utf-8><style>{CSS}</style>
        <header><div class="kicker">Optics Framework / {surface}</div><h1>What survives session teardown</h1>
        <p>Actual responses from a Chromium checkout, rendered from the captured transcripts.</p></header>{content}""")
        page.screenshot(path=OUT / f"{surface.lower().replace(' ', '-')}-before-after.png", full_page=True)
    browser.close()
