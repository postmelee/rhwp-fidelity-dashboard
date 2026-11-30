"""Prepare source identities for local Hancom Print review from the acquisition queue."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path, PurePosixPath

from core import SHA, digest, match, write_json
from corpus_inventory import REV, git, sources
from indexed_print import SUPPORTED_LAYOUT, save_version_metadata


def inspect_save_layout(data, suffix):
    try:
        version, major = save_version_metadata(data, suffix)
    except ValueError:
        if data.startswith(b"HWP Document File V3.00"):
            return {"saved_layout": None, "layout_review": "legacy_hwp3"}
        if suffix == ".hwp" and data.startswith(b"PK\x03\x04"):
            return {"saved_layout": None, "layout_review": "zip_with_hwp_suffix"}
        if suffix == ".hwpx" and data.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
            return {"saved_layout": None, "layout_review": "ole_with_hwpx_suffix"}
        return {"saved_layout": None, "layout_review": "unreadable_save_metadata"}
    if major in SUPPORTED_LAYOUT:
        return {"saved_layout": SUPPORTED_LAYOUT[major]}
    if major:
        result = {"saved_layout": None, "layout_review": "unmapped_save_version"}
        if len(major) <= 3:
            result["saved_major"] = major
        return result
    reason = "unrecognized_save_version" if version else "missing_save_version"
    return {"saved_layout": None, "layout_review": reason}


def source_plan(report, tree, read_blob):
    if report["source_revision"] != REV:
        raise ValueError("Wrong source inventory revision")
    reference = match(SHA, report["reference_revision"])
    acquisition = report["acquisition"]
    queued = acquisition["queue"]["check_local_print_preflight"]
    if len(queued) != acquisition["counts"]["check_local_print_preflight"]:
        raise ValueError("Source preflight queue count mismatch")

    groups = defaultdict(list)
    seen = set()
    for row in queued:
        path = row["path"]
        if path in seen or row["pdf_candidates"]:
            raise ValueError("Duplicate source or existing PDF in the preflight queue")
        seen.add(path)
        blob, mode = tree[path]
        if blob != row["source_blob"] or mode not in {"100644", "100755"}:
            raise ValueError("Source path does not identify the recorded file")
        groups[blob].append(row)

    documents = []
    for blob, aliases in sorted(groups.items()):
        data = read_blob(blob)
        sha = digest(data)
        paths = []
        for row in sorted(aliases, key=lambda item: item["path"]):
            if row["source_sha256"] != sha:
                raise ValueError("Source file differs from the acquisition queue")
            path = row["path"]
            suffix = PurePosixPath(path).suffix.lower()
            paths.append({"path": path, "format": suffix[1:], **inspect_save_layout(data, suffix)})
        documents.append({"source_blob": blob, "source_sha256": sha, "bytes": len(data),
                          "paths": paths})
    documents.sort(key=lambda doc: (doc["bytes"], doc["source_blob"]))
    layouts = Counter(path["saved_layout"] or "undetermined"
                      for doc in documents for path in doc["paths"])
    reasons = Counter(path["layout_review"] for doc in documents for path in doc["paths"]
                      if path["saved_layout"] is None)
    return {"source_revision": REV, "reference_revision": reference,
            "inventory_paths": acquisition["paths"], "queued_paths": len(seen),
            "unique_sources": len(documents), "paths_by_saved_layout": dict(layouts),
            "layout_review_counts": dict(reasons), "sources": documents}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("registered_print", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.registered_print.read_bytes()
    result = source_plan(json.loads(raw), sources(args.upstream),
                         lambda blob: git(args.upstream, "cat-file", "blob", blob))
    result["registered_print_sha256"] = digest(raw)
    write_json(args.output, result)
    print(f"{result['queued_paths']} source paths, {result['unique_sources']} distinct blobs",
          result["paths_by_saved_layout"])
