"""Audit newer upstream Print registrations against a fixed dashboard inventory."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen


from core import SHA, match, read_json, read_public_asset, write_json
from corpus_inventory import REV

REGISTRY = "tests/fixtures/oracle_page_count_verified_references.json"
REVIEWED_NOTES = Path(__file__).resolve().parents[1] / "corpus/print-reference-notes.json"


def fetch(revision, name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != name:
        raise ValueError("Invalid upstream reference path")
    url = f"https://raw.githubusercontent.com/edwardkim/rhwp/{match(SHA, revision)}/{quote(name)}"
    with urlopen(url, timeout=60) as response:
        return read_public_asset(response, name)


def explicit_print(registered, evidence):
    """Return conditions only for an exact linked output in a known evidence format."""
    expected = (registered["pdf"], registered["pdf_sha256"], registered["pages"])
    source = registered["source_sha256"]
    if isinstance(evidence, dict) and isinstance(evidence.get("datasets"), dict):
        for dataset in evidence["datasets"].values():
            original = dataset.get("input", {})
            if original.get("sha256") != source:
                continue
            for print_record in (dataset.get("print", {}), dataset.get("archived_print", {})):
                if tuple(print_record.get(k) for k in ("path", "sha256", "pages")) == expected:
                    return print_record.get("engine"), print_record.get("compat")
    if isinstance(evidence, list):
        for row in evidence:
            output = row.get("output", {})
            if (row.get("input_sha256") == source
                    and tuple(row.get(k) for k in ("file", "sha256", "pages")) == expected
                    and output.get("input_preprocess") == "none"
                    and output.get("pdf_print_method") == 0
                    and output.get("pdf_output_mode") in {"hancom2020_pdf_driver_one_up", "frame_print_to_pdf_ex_one_up"}
                    and output.get("hancom_version")):
                return output["engine"], row["compat"]
    if isinstance(evidence, dict) and "official_print" in evidence:
        output = evidence["official_print"]
        if (evidence.get("input_sha256") == source
                and tuple(output.get(k) for k in ("path", "sha256", "pdf_page_count")) == expected
                and output.get("pdf_print_method") == 0
                and output.get("input_preprocess") == "none"
                and output.get("pdf_output_mode") == "hancom2020_pdf_driver_one_up"
                and output.get("hancom_version")):
            return output["engine"], "2022"
    return None


def reviewed_print_note(revision, registered, read):
    """Validate a specifically reviewed upstream text record without inferring its provenance."""
    reviews = read_json(REVIEWED_NOTES)
    entry = next((r for r in reviews["entries"]
                  if r.get("revision", reviews["revision"]) == revision
                  and r["registered"] == registered), None)
    if entry is None:
        return None
    note = read(revision, entry["note"])
    body = note.decode("utf-8")
    if not entry["markers"] or any(marker not in body for marker in entry["markers"]):
        raise ValueError("Reviewed Print details changed")
    return entry["hancom"], entry["compat"], {
        "print_note": entry["note"], "print_note_sha256": hashlib.sha256(note).hexdigest(),
    }


def acquisition_plan(worklist, ready, indexed=()):
    """Queue every path once, retaining aliases for evaluation before new Print."""
    known = {d["input"]: d["source_sha256"] for d in ready}
    indexed_paths = {doc["input"]: doc["source_sha256"] for doc in indexed}
    verified_hashes = set(known.values())
    reference_hashes = verified_hashes | set(indexed_paths.values())
    states = {
        "verified": "review_verified_pair_for_admission",
        "review_candidate": "review_existing_pdf",
        "needs_print_review": "check_local_print_preflight",
        "outside_resolver_scope": "check_other_reference_sources",
        "deferred_oracle": "review_deferral",
    }
    order = ("ready", "indexed_pending_intake", "review_verified_pair_for_admission", "review_same_bytes_reference",
             "review_existing_pdf", "review_print_table", "review_paired_files", "review_pdf_name_leads", "check_local_print_preflight", "check_other_reference_sources",
             "review_deferral", "review_other")
    queue = {state: [] for state in order}
    tasks = worklist["tasks"]
    if not len(tasks) == len({t["path"] for t in tasks}) == worklist["paths"]:
        raise ValueError("Acquisition denominator mismatch")
    for task in sorted(tasks, key=lambda t: t["path"]):
        path, sha = task["path"], task["source_sha256"]
        held_pair = task.get("paired_file_leads") or task.get("reproduction_leads") or task.get("archived_input_leads")
        if path in known:
            if known[path] != sha:
                raise ValueError("Ready Print no longer matches the source inventory")
            status = "ready"
        elif path in indexed_paths:
            if indexed_paths[path] != sha:
                raise ValueError("Indexed Print no longer matches the source inventory")
            status = "indexed_pending_intake"
        elif task["oracle_state"] == "verified":
            status = states["verified"]
        elif sha in reference_hashes:
            status = "review_same_bytes_reference"
        elif task["oracle_state"] == "review_candidate":
            # A resolver candidate can point at a different edition. Prefer records
            # bound to this exact source path and its bytes. Keep every candidate below.
            if any(lead.get("exact_path") is True for lead in task.get("print_table_leads", [])):
                status = "review_print_table"
            elif held_pair:
                status = "review_paired_files"
            else:
                status = "review_existing_pdf"
        elif task.get("print_table_leads") and task["oracle_state"] in {"needs_print_review", "outside_resolver_scope"}:
            status = "review_print_table"
        elif held_pair and task["oracle_state"] in {"needs_print_review", "outside_resolver_scope"}:
            status = "review_paired_files"
        elif task.get("visual_ledger_leads") and task["oracle_state"] in {"needs_print_review", "outside_resolver_scope"}:
            status = "review_existing_pdf"
        elif task.get("pdf_review_leads") and task["oracle_state"] in {"needs_print_review", "outside_resolver_scope"}:
            status = "review_pdf_name_leads"
        else:
            status = states.get(task["oracle_state"], "review_other")
        item = {"path": path, "source_sha256": sha,
                "source_blob": task["source_blob"], "pdf_candidates": task["pdf_candidates"]}
        item["oracle_state"] = task["oracle_state"]
        if "visual_deferrals" in task:
            item["visual_deferrals"] = task["visual_deferrals"]
        if task.get("reproduction_leads"):
            item["reproduction_leads"] = task["reproduction_leads"]
        if task.get("archived_input_leads"):
            item["archived_input_leads"] = task["archived_input_leads"]
        if task.get("paired_file_leads"):
            item["paired_file_leads"] = task["paired_file_leads"]
        if task.get("print_table_leads"):
            item["print_table_leads"] = task["print_table_leads"]
        if task.get("visual_ledger_leads"):
            item["visual_ledger_leads"] = task["visual_ledger_leads"]
        if task.get("pdf_review_leads") and (status == "review_pdf_name_leads" or task.get("visual_ledger_leads")):
            item["pdf_review_leads"] = task["pdf_review_leads"]
        queue[status].append(item)
    return {"paths": len(tasks), "counts": {state: len(queue[state]) for state in order},
            "ready_distinct_source_bytes": len(verified_hashes), "queue": queue}


def alias_evidence(worklist, acquisition, ready):
    """Identify which existing receipt could cover a byte-identical source path."""
    by_path = {row["path"]: row for row in worklist["tasks"]}
    pairs = []
    for row in acquisition["queue"]["review_same_bytes_reference"]:
        possible = []
        for item in ready:
            original = by_path[item["input"]]
            if (item["source_sha256"] != row["source_sha256"] or
                    original["source_blob"] != row["source_blob"]):
                continue
            possible.append({"path": item["input"], "pdf": item["pdf"],
                             "same_basename": PurePosixPath(item["input"]).name == PurePosixPath(row["path"]).name,
                             "pdf_sha256": item["pdf_sha256"], "pages": item["pages"],
                             "compat": item.get("compat", "2022"), "hancom": item["hancom"],
                             "reference_revision": item.get("reference_revision", REV)})
        if not possible:
            raise ValueError("Matching source bytes lack a pinned Git blob identity")
        recipes = {(p["pdf_sha256"], p["compat"], p["hancom"], p["pages"]) for p in possible}
        other = sorted({p["path"] for p in row["pdf_candidates"]} - {p["pdf"] for p in possible})
        state = "single_reference"
        if len(recipes) > 1:
            state = "conflicting_recipes"
        elif other:
            state = "existing_pdf_review"
        elif not any(ref["same_basename"] for ref in possible):
            state = "different_basename"
        pairs.append({"path": row["path"], "source_sha256": row["source_sha256"],
                      "source_blob": row["source_blob"], "status": state,
                      "references": possible, "other_pdf_candidates": other})
    return pairs


def audit(revision, worklist, intake=None):
    import pypdfium2
    from indexed_print import admit
    from track_cohort import tracked_config

    if worklist["revision"] != REV:
        raise ValueError("Wrong source inventory revision")
    tasks = {r["path"]: r for r in worklist["tasks"]}
    config = tracked_config(intake)
    tracked = config["documents"]
    known = {r["input"] for r in tracked}
    registry = json.loads(fetch(revision, REGISTRY))
    reports, admitted = [], []
    evidence_cache = {}
    for ref in registry["references"]:
        source = ref["sample"]
        path = tasks.get(source)
        detail = {"path": source, "pdf": ref["pdf"], "pages": ref["pages"]}
        reports.append(detail)
        if ref["provenance"] != "desktop_hancom_print":
            detail["status"] = "different_reference_type"
            continue
        if source in known:
            detail["status"] = "already_tracked"
            continue
        if path is None:
            detail["status"] = "outside_pinned_inventory"
            continue
        if path["source_sha256"] != ref["source_sha256"]:
            detail["status"] = "source_changed"
            continue
        evidence_path = ref["evidence"]
        try:
            if evidence_path not in evidence_cache:
                evidence_cache[evidence_path] = fetch(revision, evidence_path)
            evidence_raw = evidence_cache[evidence_path]
            conditions = explicit_print(ref, json.loads(evidence_raw)) if evidence_path.endswith(".json") else None
            note_data = {}
            if conditions is None:
                reviewed = reviewed_print_note(revision, ref, fetch)
                if reviewed:
                    hancom, compat, note_data = reviewed
                    conditions = hancom, compat
            if not conditions or not conditions[0] or conditions[1] not in ("2022", "2024"):
                detail["status"] = "print_conditions_review"
                continue
            pdf = fetch(revision, ref["pdf"])
            if hashlib.sha256(pdf).hexdigest() != ref["pdf_sha256"]:
                detail["status"] = "pdf_hash_mismatch"
                continue
            with pypdfium2.PdfDocument(pdf) as doc:
                if len(doc) != ref["pages"]:
                    detail["status"] = "pdf_page_count_mismatch"
                    continue
        except HTTPError as error:
            if error.code != 404:
                raise
            detail["status"] = "registered_file_missing"
            continue
        except ValueError:
            detail["status"] = "unsupported_evidence_or_asset"
            continue
        detail["status"] = "verified_for_measurement"
        admitted.append({"input": source, "id": "registered-" + hashlib.sha256(source.encode()).hexdigest()[:16],
                         "source_sha256": ref["source_sha256"], "pdf": ref["pdf"], "pdf_sha256": ref["pdf_sha256"],
                         "pages": ref["pages"], "reference_revision": revision, "reference_evidence": evidence_path,
                         "reference_evidence_sha256": hashlib.sha256(evidence_raw).hexdigest(),
                         "hancom": conditions[0], "compat": conditions[1], **note_data})
    ready = tracked + admitted
    indexed, index_status = admit(config, revision, fetch, tasks.get, allow_missing_index=True)
    acquisition = acquisition_plan(worklist, ready, indexed)
    return {"source_revision": REV, "reference_revision": revision, "registry": REGISTRY,
            "status_counts": dict(Counter(row["status"] for row in reports)),
            "rows": reports, "admitted": admitted,
            "index_status_counts": dict(index_status), "indexed_candidates": indexed,
            "acquisition": acquisition, "alias_review": alias_evidence(worklist, acquisition, ready + indexed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_revision")
    parser.add_argument("worklist", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--receipt-intake", type=Path, help="Validated receipt-intake directory from durable data")
    args = parser.parse_args()
    intake = None
    if args.receipt_intake:
        from indexed_print import read_snapshots
        intake = read_snapshots(args.receipt_intake, REV)
    report = audit(args.reference_revision, read_json(args.worklist), intake)
    write_json(args.output, report)
    print("Print registration audit:", report["status_counts"], flush=True)
    print("Indexed Print review:", report["index_status_counts"], flush=True)
    print("Acquisition queue:", report["acquisition"]["counts"], flush=True)
    for entry in report["admitted"][:20]:
        print("Verified reference:", json.dumps(entry, ensure_ascii=False, separators=(",", ":")), flush=True)
