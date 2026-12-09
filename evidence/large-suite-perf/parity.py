"""Compare report semantics and check that every HTML attachment has the right owner."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote
import xml.etree.ElementTree as ET  # nosec B405

from bs4 import BeautifulSoup

CAPTURE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d{6}-")
LOG_TIMEOUT = re.compile(r"(with rule: .*? and timeout: )\d+(?:\.\d+)?s")
XML_TIMES = {"time", "timestamp", "starttime", "endtime", "elapsed"}
UUID = re.compile(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}")


def xml(path):
    identities = {}

    def node(element):
        attributes = {key: value for key, value in element.attrib.items() if key not in XML_TIMES}
        if UUID.fullmatch(attributes.get("id", "")):
            key = attributes["id"]
            attributes["id"] = identities.setdefault(key, len(identities))
        text = element.text if element.text and element.text.strip() else None
        if element.tag == "log" and text:
            text = LOG_TIMEOUT.sub(r"\1<remaining>s", text)
        return element.tag, attributes, text, [node(child) for child in element]
    return node(ET.parse(path).getroot())  # nosec B314


def events(path):  # NOSONAR
    identities = {}
    events = json.loads(path.read_text())
    for event in events:
        for field in ("timestamp", "start_time", "end_time", "elapsed"):
            event.pop(field, None)
        for field in ("entity_id", "parent_id", "session_id"):
            if UUID.fullmatch(event.get(field) or ""):
                event[field] = identities.setdefault(event[field], len(identities))
        if UUID.fullmatch(event.get("extra", {}).get("session_id", "")):
            key = event["extra"]["session_id"]
            event["extra"]["session_id"] = identities.setdefault(key, len(identities))
        extra = event.get("extra") or {}
        if "lookup_times" in extra:
            extra["lookup_times"] = list(json.loads(extra["lookup_times"]))
        if event.get("logs"):
            event["logs"] = [LOG_TIMEOUT.sub(r"\1<remaining>s", line) for line in event["logs"]]
    return events


def html(path):  # NOSONAR
    page = BeautifulSoup(path.read_text(), "html.parser")
    matrix = page.select_one("table.matrix")
    captures = {}
    for file in path.parent.rglob("*-failure_*.jpg"):
        digest = hashlib.sha256(file.read_bytes()).digest()
        captures.setdefault(digest, []).append(file.relative_to(path.parent))
    detail_owners = {}
    rows = []
    for row in matrix.select("tbody tr"):
        heading = row.find("th")
        if heading:
            cells = [(cell.select_one(".pill").get_text(strip=True) if cell.select_one(".pill") else None,
                      cell.small.get_text(strip=True) if cell.small else None)
                     for cell in row.find_all("td", recursive=False)]
            for button in row.select("button[aria-controls]"):
                detail_owners[button["aria-controls"]] = heading.get_text()
            rows.append((heading.get_text(), cells))
        else:
            owner = detail_owners[row["id"]]
            device = row.select_one("p b").get_text()
            suffix = f"failure_{owner}_{device}"
            links = []
            for link in row.select("a"):
                artifact = Path(unquote(link["href"]))
                assert (path.parent / artifact).is_file(), (device, owner, artifact)  # nosec B101
                assert artifact.parent == Path(device), (artifact, device)  # nosec B101
                assert CAPTURE_TIME.sub("", artifact.stem) == suffix, (artifact, owner)  # nosec B101
                assert "Fixture Marker" in (path.parent / artifact).read_text()  # nosec B101
                links.append((artifact.parent.as_posix(), CAPTURE_TIME.sub("", artifact.name), link.get_text()))
            images = []
            for image in row.select("img"):
                data = base64.b64decode(image["src"].split(",", 1)[-1])
                digest = hashlib.sha256(data).digest()
                assert any(candidate.parent == Path(device) and CAPTURE_TIME.sub("", candidate.stem) == suffix  # nosec B101
                           for candidate in captures.get(digest, [])), (device, owner)
                images.append(image["alt"])
            assert bool(links) == bool(images), (device, owner, links, images)  # nosec B101
            if row.select_one("p .pill.fail"):
                assert links, (device, owner)  # nosec B101
                assert images, (device, owner)  # nosec B101
            rows.append((row["id"], row.p.get_text(), links, images))
    timeline = [[bar["title"].rsplit(" ", 1)[0] for bar in lane.select(".bar")] for lane in page.select(".lane")]
    return ([element.get_text() for element in page.select("header .stat")],
            [heading.get_text() for heading in matrix.select("thead th")], rows, timeline)


def compare(left, right):
    for name, reader in (("junit_output.xml", xml), ("logs.json", events), ("report.html", html)):
        expected = {p.relative_to(left) for p in left.rglob(name)}
        actual = {p.relative_to(right) for p in right.rglob(name)}
        assert expected == actual, (expected, actual)  # nosec B101
        for file in sorted(expected):
            before, after = reader(left / file), reader(right / file)
            if before != after:
                for index, pair in enumerate(zip(before, after)):
                    if pair[0] != pair[1]:
                        print(f"{file}: first top-level difference at {index}\n{repr(pair[0])[:5000]}\n{repr(pair[1])[:5000]}")
                        break
                raise AssertionError(f"{file} differs")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    records = json.loads((args.run / "results.json").read_text())
    groups = {}
    for record in records:
        folder = Path(record["folder"])
        groups.setdefault(folder.name.split("-", 1)[0], []).append(folder / "project" / "execution_output")
    for folders in groups.values():
        for candidate in folders[1:]:
            compare(folders[0], candidate)
        print(f"{folders[0].parents[1].name}: normalized JUnit, JSON and HTML parity passed", flush=True)


if __name__ == "__main__":
    main()
