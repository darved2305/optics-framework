"""Render a Chrome screenshot from the archived JUnit reports and benchmark."""
from html import escape
import json
from pathlib import Path
from statistics import median
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
CASES = [
    ("Write receipt", "Primary", "Healthy checkout"),
    ("Test Setup (Use backup)", "Backup", "Backup endpoint rejects a session request"),
    ("Check fresh browser", "Primary", "Healthy checkout with empty storage"),
]
LABELS = {"PASS": "Pass", "ERROR": "Startup error", "NOT_RUN": "Did not run"}


def verdicts(revision, runner):
    path = ROOT / "junit" / f"{revision}-{runner}.xml"
    return {case.get("name"): case for case in ElementTree.parse(path).iter("testcase")}


def pill(status):
    return f'<span class="pill {status.lower()}">{LABELS[status]}</span>'


original, updated = (verdicts(revision, "default") for revision in ("original", "updated"))
for revision, cases in (("original", original), ("updated", updated)):
    pytest_cases = verdicts(revision, "pytest")
    assert all(cases[name].get("status") == pytest_cases[name].get("status") for name, _, _ in CASES)

rows = "".join(
    f'<tr><td><strong>{escape(name)}</strong><small>{escape(purpose)}</small></td>'
    f'<td>{escape(device)}</td><td>{pill(original[name].get("status"))}</td>'
    f'<td>{pill(updated[name].get("status"))}</td></tr>'
    for name, device, purpose in CASES
)
samples = json.loads((ROOT / "benchmark.json").read_text())
before, after = ([sample for sample in samples if sample["revision"] == label] for label in ("before", "after"))
before_time, after_time = (median(sample["seconds"] for sample in group) for group in (before, after))
before_count, after_count = (group[0]["sessions"] for group in (before, after))
assert all(sample["sessions"] == count for group, count in ((before, before_count), (after, after_count)) for sample in group)
device = updated["Test Setup (Use backup)"].find("error").get("device")
assert device == "Backup" and all(sample["passed"] == 8 and sample["exit_code"] == 0 for sample in samples)
assert verdicts("updated", "pytest")["Test Setup (Use backup)"].find("error").get("device") == device
summary = f"""
<!doctype html><html lang="en"><meta charset="utf-8">
<title>Optics PR #2077 · Browser case isolation evidence</title>
<style>
* {{box-sizing:border-box}}
body {{margin:0; padding:42px 48px; background:#edf2f3; color:#132a30;
  font:16px/1.45 system-ui,sans-serif}}
main {{max-width:1084px; margin:auto}}
header {{margin-bottom:24px}}
h1 {{margin:0 0 5px; font-size:39px; letter-spacing:-1.65px; line-height:1.15}}
h2 {{margin:0 0 12px; font-size:19px}}
p {{margin:0; color:#41585e}}
.eyebrow {{margin:0 0 9px; color:#12685d; font-weight:750}}
.metrics {{display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:24px}}
.metric {{padding:17px 21px 16px; background:#0e3539; border:1px solid #19444a; border-radius:12px; color:white}}
.metric strong {{display:block; font-size:32px; letter-spacing:-1px; color:#b1f1d6; font-variant-numeric:tabular-nums}}
.metric span {{font-size:14px; color:#e0efed}}
.report {{background:white; border:1px solid #cddcdd; border-radius:12px; overflow:hidden}}
table {{width:100%; border-collapse:collapse; text-align:left}}
tr + tr, tbody {{border-top:1px solid #dce6e6}}
th,td {{padding:11px 15px; white-space:nowrap}}
th {{background:#f4f8f8; color:#41585e; font-size:13px; font-weight:660}}
small {{display:block; color:#4f6266; font-size:13px}}
.pill {{display:inline-block; font-size:13px; font-weight:750; padding:3px 9px; border-radius:5px}}
.pass {{background:#daf4e8; color:#105841}}
.error {{background:#fbe8e4; color:#993227}}
.not_run {{background:#edf0f2; color:#4a5a62}}
footer {{margin-top:13px; display:flex; gap:20px; justify-content:space-between}}
footer p {{font-size:13px}}
code {{color:#183e42; font-size:13px}}
</style>
<main>
<header>
  <div class="eyebrow">Optics Framework · PR #2077</div>
  <h1>Browser isolation by case</h1>
  <p>A ChromeDriver outage is confined to the case that needs the device.</p>
</header>
<div class="metrics">
  <div class="metric"><strong>{before_count} → {after_count}</strong><span>ChromeDriver session starts</span></div>
  <div class="metric"><strong>{before_time:.2f} s → {after_time:.2f} s</strong><span>Median suite time</span></div>
</div>
<h2>JUnit verdicts with one unavailable browser</h2>
<div class="report"><table>
<thead><tr><th>Case or hook</th><th>Device</th><th>Original PR</th><th>Updated PR</th></tr></thead>
<tbody>{rows}</tbody>
</table></div>
<footer><p>Default and pytest runner verdicts match · JUnit error device <code>{escape(device)}</code></p>
<p>4 paired runs · 8 passing cases · 4 Chrome devices</p></footer>
</main>
"""
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1180, "height": 650}, device_scale_factor=1.5)
    page.set_content(summary)
    page.screenshot(path=ROOT.parent / "screenshots" / "device-scope.png", full_page=True)
    browser.close()
