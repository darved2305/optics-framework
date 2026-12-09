"""Check split scheduling, worker attribution and attachments on both revisions."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET  # nosec B405

from parity import LOG_TIMEOUT, XML_TIMES, html


def signature(element, device):
    attrs = {key: value for key, value in element.attrib.items()
             if key not in XML_TIMES | {"id", "classname"}}
    if "device" in attrs:
        assert attrs.pop("device") == device  # nosec B101
    text = element.text if element.text and element.text.strip() else None
    if text:
        text = LOG_TIMEOUT.sub(r"\1<remaining>s", text)
        text = re.sub(r"\nDevice: " + device + r"$", "", text)
    children = [signature(child, device) for child in element]
    return element.tag, attrs, text, children


def check(report):
    combined = {}
    root = ET.parse(report / "junit_output.xml").getroot()  # nosec B314
    for suite in root.findall("testsuite"):
        device = suite.get("device")
        assert device in ("ChromeA", "ChromeB")  # nosec B101
        worker = ET.parse(report / device / "junit_output.xml").getroot()  # nosec B314
        root_cases = suite.findall("testcase")
        child_cases = list(worker.iter("testcase"))
        root_order = [(c.get("name"), c.get("status")) for c in root_cases]
        child_order = [(c.get("name"), c.get("status")) for c in child_cases]
        assert root_order == child_order, (device, root_order, child_order)  # nosec B101
        if not root_order:
            continue
        assert root_order[0] == ("Suite Setup", "PASS")  # nosec B101
        assert root_order[-1] == ("Suite Teardown", "PASS")  # nosec B101
        test_names = [case.get("name") for case in root_cases if case.get("kind") == "test"]
        assert test_names == sorted(test_names), (device, test_names)  # nosec B101
        wrapped_order = [
            name for test in test_names for name in (f"Setup ({test})", test, f"Teardown ({test})")
        ]
        assert [name for name, _ in root_order[1:-1]] == wrapped_order  # nosec B101
        for case in root_cases:
            if case.get("kind") != "test":
                continue
            name = case.get("name")
            assert name not in combined, name  # nosec B101
            combined[name] = signature(case, device)
    html(report / "report.html")
    return combined


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("size", type=int)
    args = parser.parse_args()
    records = json.loads((args.run / "results.json").read_text())
    reports = [Path(record["folder"]) / "project" / "execution_output" for record in records]
    before, after = [check(path) for path in reports]
    assert before == after, "Case or step result differs between main and branch"  # nosec B101
    assert sorted(before) == [f"Case {index:05}" for index in range(1, args.size + 1)]  # nosec B101
    print(f"Split parity passed for {args.size} cases, preserving per-device ordering and attachment ownership")


if __name__ == "__main__":
    main()
