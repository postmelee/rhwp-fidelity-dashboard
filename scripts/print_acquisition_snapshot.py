"""Export Print acquisition decisions for an explicitly versioned source inventory."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from core import HASH, SHA, read_json, write_json


def export(inventory, registered, delta, out):
    revision = inventory["source_revision"]
    reference = registered["reference_revision"]
    baseline = registered["source_revision"]
    if (not all(SHA.fullmatch(x) for x in (revision, reference, baseline, delta["head"]))
            or delta["base"] != baseline or delta["head"] != revision):
        raise ValueError("Audit inputs must describe the same corpus revisions")
    statuses = {}

    def add(row, state):
        path = row["path"]
        if path in statuses or not HASH.fullmatch(row["source_sha256"]):
            raise ValueError("Duplicate source path or missing content hash")
        statuses[path] = state, row["source_blob"], row["source_sha256"]

    acquisition = registered["acquisition"]
    for state, group in acquisition["queue"].items():
        if len(group) != acquisition["counts"][state]:
            raise ValueError("Published worklist counts disagree")
        for row in group:
            add(row, state)
    for row in delta["changes"]:
        if row["state"] != "added":
            raise ValueError("Use a new full audit when an existing source changed")
        add(row, "new_" + row["decision"])

    output = []
    for row in sorted(inventory["rows"], key=lambda item: item["path"]):
        name = row["path"]
        state, blob, sha = statuses.pop(name)
        if blob != row["blob"]:
            raise ValueError("Inventory and audit disagree about source bytes")
        output.append((name, blob, sha, state))
    if statuses or len(output) != inventory["source_paths"]:
        raise ValueError("Missing inventory or worklist entries")

    out.mkdir(parents=True, exist_ok=True)
    with (out / "print-acquisition.tsv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("path", "git_blob", "source_sha256", "state"))
        writer.writerows(output)
    write_json(out / "print-acquisition.json",
               {"source_revision": revision, "base_revision": baseline,
                "reference_revision": reference, "paths": len(output),
                "state_counts": dict(Counter(row[3] for row in output))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inventory", "registered", "delta", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    export(read_json(args.inventory), read_json(args.registered),
           read_json(args.delta), args.output)
