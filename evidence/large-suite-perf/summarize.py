"""Render medians and min–max ranges from the recorded trials."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

MIB = 1024 * 1024
METRICS = [
    ("wall s", lambda row: row["wall"]),
    ("startup s", lambda row: row["startup"]),
    ("planning s", lambda row: row["planning"]),
    ("execution s", lambda row: row["execution"]),
    ("JUnit/JSON s", lambda row: row.get("junit_json", 0)),
    ("HTML s", lambda row: row.get("html", 0)),
    ("Parent MiB", lambda row: row["process_peak_rss_bytes"] / MIB),
    ("Tree MiB", lambda row: row["sampled_tree_rss_bytes"] / MIB),
    ("XML MiB", lambda row: row["bytes"]["xml"] / MIB),
    ("JSON MiB", lambda row: row["bytes"]["json"] / MIB),
    ("HTML MiB", lambda row: row["bytes"]["report"] / MIB),
    ("JPEG MiB", lambda row: row["bytes"]["jpg"] / MIB),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    columns = ["Run", "Source", "n", *(name for name, _ in METRICS)]
    print("| " + " | ".join(columns) + " |")
    print("|" + "---|" * len(columns))
    for run in args.runs:
        groups = defaultdict(list)
        for row in json.loads((run / "results.json").read_text()):
            groups[row["label"]].append(row)
        for label, rows in groups.items():
            cells = [run.name, label, str(len(rows))]
            for _, metric in METRICS:
                values = [metric(row) for row in rows]
                cells.append(f"{median(values):.3f} ({min(values):.3f}–{max(values):.3f})")
            print("| " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
