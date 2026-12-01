"""Audit every held PDF candidate against the pinned corpus in one pass."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import re
import subprocess
from pathlib import Path, PurePosixPath

from core import digest, read_json, write_json


REVIEW_STATES = (
    "review_existing_pdf", "review_paired_files", "review_print_table",
    "review_pdf_name_leads", "review_same_bytes_reference", "review_verified_pair_for_admission",
)
LEADS = (
    "paired_file_leads", "archived_input_leads", "reproduction_leads",
    "print_table_leads", "visual_ledger_leads",
)


def expected_pages(value):
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,8}", value):
        return int(value)
    return None


def candidate_leads(item, alias):
    result = defaultdict(list)
    for record in item["pdf_candidates"]:
        result[record["path"]].append(dict(record, kind="resolver"))
    for name in LEADS:
        for record in item.get(name, []):
            result[record["pdf"]].append(dict(record, kind=name))
    for path in item.get("pdf_review_leads", []):
        result[path].append({"kind": "filename"})
    if alias:
        for record in alias["references"]:
            result[record["pdf"]].append(dict(record, kind="alias", recorded_pages=record["pages"]))
    return result


def grade_candidate(path, claims, inspect):
    actual = inspect(path)
    if actual["state"] != "readable":
        return {"pdf": path, **actual, "claims": claims}
    claims = [dict(claim, hash_matches=claim["pdf_sha256"] == actual["sha256"]
                   if claim.get("pdf_sha256") else None,
                   pages_match=pages == actual["pages"] if (pages := expected_pages(claim.get("recorded_pages")))
                   else None) for claim in claims]
    matching = [claim for claim in claims if claim["hash_matches"] is True
                and claim["pages_match"] is not False]
    if any(claim["hash_matches"] is False or claim["pages_match"] is False
           or claim.get("audit_status") == "mismatch" for claim in claims):
        state = "reference_mismatch"
    elif any(claim.get("audit_status") == "verified" for claim in claims):
        state = "verified_pair_needs_intake"
    elif any(claim.get("job_id") and claim.get("exact_path") is not False
             and claim["pages_match"] is True for claim in matching):
        state = "review_print_job"
    elif matching:
        state = "review_print_origin"
    else:
        state = "need_pair_evidence"
    return {"pdf": path, "sha256": actual["sha256"], "pages": actual["pages"],
            "state": state, "claims": claims}


def audit(report, inspect):
    queue = report["acquisition"]["queue"]
    aliases = {row["path"]: row for row in report["alias_review"]}
    results = []
    for state in REVIEW_STATES:
        for item in queue.get(state, []):
            path = item["path"]
            alias = aliases.get(path)
            pairs = [grade_candidate(pdf, claims, inspect)
                     for pdf, claims in sorted(candidate_leads(item, alias).items())]
            states = {pair["state"] for pair in pairs}
            plausible = {pair["sha256"] for pair in pairs
                         if pair["state"] in {"review_print_job", "verified_pair_needs_intake"}}
            decision = next((name for name in (
                "verified_pair_needs_intake", "review_print_job", "reference_mismatch",
                "review_print_origin", "need_pair_evidence", "unreadable_pdf", "missing_pdf",
            ) if name in states), "no_held_pdf")
            if len(plausible) > 1 or alias and alias["status"] == "conflicting_recipes":
                decision = "competing_references"
            elif alias and not plausible:
                decision = "review_alias"
            results.append({"path": path, "source_sha256": item["source_sha256"], "queue_state": state,
                            "decision": decision, "alias_status": alias["status"] if alias else None,
                            "candidates": pairs})
    if len(results) != len({row["path"] for row in results}):
        raise ValueError("Candidate review contains duplicate source paths")
    return {"source_revision": report["source_revision"], "reference_revision": report["reference_revision"],
            "paths": len(results), "pdf_paths": len({c["pdf"] for row in results for c in row["candidates"]}),
            "decisions": dict(Counter(row["decision"] for row in results)), "rows": results}


def pinned_pdf_reader(repo, revision):
    import pypdfium2

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a pinned corpus commit")
    files = {}
    for entry in git("ls-tree", "-rz", revision).split(b"\0"):
        if not entry.lower().endswith(b".pdf"):
            continue
        metadata, path = entry.split(b"\t", 1)
        mode, kind, blob = metadata.split()
        if mode in {b"100644", b"100755"} and kind == b"blob":
            files[path.decode()] = blob.decode()

    @lru_cache(maxsize=None)
    def inspect_blob(blob):
        data = git("cat-file", "blob", blob)
        sha = digest(data)
        try:
            with pypdfium2.PdfDocument(data) as pdf:
                pages = len(pdf)
        except (ValueError, pypdfium2.PdfiumError):
            return {"state": "unreadable_pdf", "sha256": sha}
        return {"state": "readable", "sha256": sha, "pages": pages}

    def inspect(path):
        if not isinstance(path, str) or PurePosixPath(path).suffix.lower() != ".pdf" or path not in files:
            return {"state": "missing_pdf"}
        return inspect_blob(files[path])

    return inspect


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("registered", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = read_json(args.registered)
    result = audit(report, pinned_pdf_reader(args.upstream, report["source_revision"]))
    write_json(args.output, result)
    print("Existing Print candidate review", result["paths"], "paths,", result["pdf_paths"], "PDFs",
          result["decisions"], flush=True)
