"""Export the frozen historical candidate set and reconcile later admissions."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from core import read_json


def export(baseline, current, admitted, destination):
    if baseline["source_revision"] != current["source_revision"]:
        raise ValueError("Candidate reports must use the same source inventory")
    previous = {row["path"]: row for row in baseline["rows"]}
    pending = {row["path"]: row for row in current["rows"]}
    if (len(previous) != baseline["paths"] or len(pending) != current["paths"]
            or not pending.keys() <= previous.keys()
            or any(pending[path]["source_sha256"] != previous[path]["source_sha256"] for path in pending)):
        raise ValueError("Candidate reports do not describe the same historical path set")
    registrations = {(doc["input"], doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["pages"])
                     for doc in admitted["documents"]}

    rows = []
    counts = Counter()
    for path, item in sorted(previous.items()):
        source = item["source_sha256"]
        if path in pending:
            item = pending[path]
        candidates = sorted(item["candidates"], key=lambda row: row["pdf"])
        if not candidates or len({row["pdf"] for row in candidates}) != len(candidates):
            raise ValueError(f"Missing or duplicate PDF candidates for {path}")
        registered = [(path, source, p["pdf"], p["sha256"], p["pages"]) in registrations
                      for p in candidates]
        if path not in pending and not any(registered):
            raise ValueError(f"Disappeared pending source has no matching admitted pair: {path}")
        path_state = "admitted" if any(registered) else item["decision"]
        counts[path_state] += 1
        for candidate, is_registered in zip(candidates, registered, strict=True):
            evidence = set()
            for claim in candidate["claims"]:
                evidence.update(claim.get("tables", []))
                evidence.update(claim[field] for field in ("table", "guide") if claim.get(field))
            rows.append((path, source, candidate["pdf"], candidate["sha256"], candidate["pages"],
                         path_state, "admitted" if is_registered else candidate["state"],
                         ", ".join(sorted(evidence)) or "-"))
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("source_path", "source_sha256", "pdf_candidate", "pdf_sha256", "pages",
                         "path_status", "pair_status", "evidence_paths"))
        writer.writerows(rows)
    return counts, len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "current", "admitted", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(*export(read_json(args.baseline), read_json(args.current), read_json(args.admitted), args.output))
