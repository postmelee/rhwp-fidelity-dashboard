"""Export one numeric status per source path at the pinned inventory revision."""
import os
from statistics import median
from pathlib import Path

from cohort_site import page
from core import digest, read_json, write_json
from corpus_inventory import ROOTS
from pdf_export_provenance import pdf_export_origin


def print_pair(doc):
    return {"source_sha256": doc["source_sha256"], "pdf_sha256": doc["pdf_sha256"], "pages": doc["pages"]}


def ordinal_page_matches(rendered, pdf, scores):
    """Summarize same-number comparisons without assigning an absent page or aligning content."""
    common = min(rendered, pdf)
    compared = []
    unscored = []
    cursor = 1
    for page in sorted({row["page"] for row in scores if 1 <= row["page"] <= common}):
        if cursor < page:
            unscored.append([cursor, page - 1])
        if compared and compared[-1][1] == page - 1:
            compared[-1][1] = page
        else:
            compared.append([page, page])
        cursor = page + 1
    if cursor <= common:
        unscored.append([cursor, common])
    return {"compared": compared, "unscored_common": unscored,
            "missing_rendered": [[common + 1, pdf]] if pdf > rendered else [],
            "extra_rendered": [[common + 1, rendered]] if rendered > pdf else []}


def scores_for_run(record, current_inputs=None):
    measured = {}
    stages = list(record["stages"].values())
    for item in record.get("shard_execution", {}).get("other_environments", {}).values():
        stages.append(item["worker"]["numeric"])
    for stage in stages:
        for backend, result in stage["measurement"]["backends"].items():
            for item in result["documents"]:
                measured.setdefault(item["id"], {})[backend] = item
    scores = {}
    for doc in record["docs"]:
        pair = measured.get(doc["id"], {})
        native, wasm = pair.get("native", {}), pair.get("wasm", {})
        states = [data.get("status", "unmeasured") for data in (native, wasm)]
        mismatches = {}
        for backend, result in pair.items():
            rendered, pdf = result.get("rendered_pages"), result.get("pdf_pages")
            if rendered is None or pdf is None or rendered == pdf:
                continue
            matches = ordinal_page_matches(rendered, pdf, result["scores"])
            unscored = matches["unscored_common"] + matches["missing_rendered"]
            first = next((start for start, _ in unscored if start <= doc["pages"]), None)
            mismatches[backend] = {"rendered": rendered, "pdf": pdf, "first_unscored": first,
                                   "ordinal_page_ranges": matches}
        if not pair:
            status = "Unmeasured"
        elif mismatches:
            status = "Page count mismatch"
        elif states != ["complete", "complete"]:
            status = "Incomplete"
        elif any(data.get("pdf_pages") != doc["pages"] or data.get("rendered_pages") != doc["pages"]
                 for data in (native, wasm)):
            status = "Page count mismatch"
        else:
            status = "Paired"
        values = {}
        for backend, data in (("native", native), ("wasm", wasm)):
            valid = (data.get("status") == "complete" and data.get("scores")
                     and data.get("pdf_pages") == data.get("rendered_pages") == doc["pages"])
            values[backend] = median(p["raw"] for p in data["scores"]) if valid else None
        run_pair = print_pair(doc)
        path_id = doc["path_sha256"]
        current = current_inputs.get(path_id) if current_inputs is not None else None
        if current and run_pair["source_sha256"] != current["source_sha256"]:
            status = "Different source in selected run"
            values = {"native": None, "wasm": None}
            relation = "different_source"
        elif pdf_export_origin(path_id, doc["source_sha256"], doc["pdf_sha256"]):
            status = "Archived PDF Save As"
            relation = "pdf_save_as"
        elif current and run_pair != print_pair(current):
            relation = "different_print_pair"
        else:
            relation = None
        scores[path_id] = {"id": doc["id"], "page_median_percent": values, "status": status,
                           "backend_status": states, "run_print_pair": run_pair,
                           "run_print_pair_difference": relation}
        if mismatches and relation != "different_source":
            scores[path_id]["page_count_mismatches"] = mismatches
    return scores


def inventory_rows(inventory):
    path = os.environ.get("DASHBOARD_INVENTORY_ROWS")
    if not path:
        return None
    source = read_json(path)
    rows = source["rows"]
    if source["source_revision"] != inventory["source_revision"] or len(rows) != inventory["source_paths"]:
        raise ValueError("Wrong corpus inventory")
    return rows


def print_readiness(folder, inventory):
    from indexed_print import read_snapshots
    from track_cohort import archive_docs, tracked_config

    rows = inventory_rows(inventory)
    if rows is None:
        return None, None
    revision = inventory["source_revision"]
    admitted = read_snapshots(folder, revision)
    config = tracked_config(admitted)
    paths = {row["path"] for row in rows}
    if (config["corpus_sha"] != revision or len(paths) != len(rows)
            or {d["input"] for d in config["documents"]} - paths):
        raise ValueError("Print readiness differs from the fixed corpus inventory")
    current_inputs = {d["path_sha256"]: d for d in archive_docs(config)}
    return {"source_revision": revision, "ready_paths": len(current_inputs),
            "ready_reference_pages": sum(d["pages"] for d in current_inputs.values()),
            "paths_without_admitted_print_pair": len(paths) - len(current_inputs)}, current_inputs


def build(out, inventory, archive, current_inputs=None):
    rows = inventory_rows(inventory)
    if rows is None:
        return ""
    revision = inventory["source_revision"]
    # Bind scores to one archived run and prefer a scored run for the unfiltered view.
    newest = None
    scopes = []
    selected = {}
    for record in archive:
        if record["corpus_sha"] != revision:
            continue
        key = f'{record["run_id"]}-{record["attempt"]}'
        scores = scores_for_run(record, current_inputs)
        write_json(out / "measured-paths" / (key + ".json"), scores)
        scopes.append({"key": key, "tag": record["tag"], "sha": record["engine_sha"]})
        if newest is None or any(any(v is not None for v in row["page_median_percent"].values())
                                 for row in scores.values()):
            newest, selected = record, scores
    output = []
    for row in rows:
        name = row["path"]
        key = digest(name.encode())
        receipt = any(p["status"] == "verified" for p in row["receipt_pairs"])
        score = selected.get(key, {})
        states = score.get("backend_status", ["unmeasured", "unmeasured"])
        state = score.get("status", "Unmeasured")
        current = current_inputs.get(key) if current_inputs is not None else None
        fidelity = score.get("page_median_percent", {"native": None, "wasm": None})
        output.append({"page_median_percent": fidelity,"path_sha256": key, "id": score.get("id"), "root": next(r for r in ROOTS if name.startswith(r + "/")),
                       "oracle_state": row.get("oracle_state", "unaudited"),
                       "format": name.rsplit(".", 1)[1].lower(), "blob": row["blob"],
                       "paths_with_same_blob": row["paths_with_same_blob"], "resolver_scope": row["resolver_scope"],
                       "page_count_baseline": row["page_count_baseline"], "receipt_verified": receipt,
                       "current_document_id": current["id"] if current else None,
                       "current_print_pair": print_pair(current) if current else None,
                       "run_print_pair": score.get("run_print_pair"),
                       "run_print_pair_difference": score.get("run_print_pair_difference"),
                       "general_regression_deferred": row["general_regression_deferred"],
                       "visual_deferrals": row["visual_deferrals"], "status": state, "backend_status": states})
        if score.get("page_count_mismatches"):
            output[-1]["page_count_mismatches"] = score["page_count_mismatches"]
    if len({r["path_sha256"] for r in output}) != len(rows) or len({r["blob"] for r in output}) != inventory["unique_blobs"]:
        raise ValueError("Corpus identity count mismatch")
    output.sort(key=lambda r: (r["run_print_pair"] is None, r["current_print_pair"] is None,
                               r["id"] or r["current_document_id"] or r["path_sha256"]))
    statuses = {}
    for r in output:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    write_json(out / "corpus-index.json", {"source_revision": revision,
               "run_id": newest["run_id"] if newest else None, "attempt": newest["attempt"] if newest else None,
               "current_print_available": current_inputs is not None,
               "status_counts": statuses, "runs": scopes, "rows": output})
    (out / "corpus-index.js").write_bytes((Path(__file__).with_name("site") / "corpus-index.js").read_bytes())
    pair_ledger = ('<p><a href="historical-print-candidates.tsv" download>Download the historical Print candidate ledger</a>'
                   ' · 2,228 source paths. Each row includes the candidate PDF and its verification status.</p>'
                   if (out / "historical-print-candidates.tsv").is_file() else "")
    report = out / "print-acquisition.json"
    if report.is_file():
        scope = read_json(report)
        count = f'{scope["paths"]:,}'
        revision_label = scope["source_revision"][:12]
        pair_ledger += (f'<p><a href="print-acquisition.tsv" download>Print acquisition status for all {count} paths</a>'
                        f' · rhwp {revision_label} · <a href="print-acquisition.json">Snapshot counts</a></p>')
    body = (f'<p>Inventory {revision[:12]} · {len(rows):,} paths · {inventory["unique_blobs"]:,} unique Git blobs</p>'
            '<p>Current Print readiness comes from the admitted corpus. Scores and PDF hashes come from the selected run.</p>'
            + pair_ledger + '<div class="filters"><label>Measured revision and run <select id="run"></select></label> '
            '<label>Find document ID, hash or upstream path <input type="search" id="query"></label> '
            '<label>Print coverage <select id="coverage"><option value="">All</option>'
            '<option value="outside">Ready · outside this run</option>'
            '<option value="incomplete">Targeted · incomplete pair</option>'
            '<option value="awaiting">Awaiting a Print pair</option></select></label> '
            '<label>Status <select id="state"><option value="">All</option></select></label></div>'
            '<p id="count" aria-live="polite">Loading inventory…</p>'
            '<button id="prev" type="button">Previous</button> <button id="next" type="button">Next</button>'
            '<div class="scroll"><table class="page-grid"><caption>Source paths</caption><thead><tr>'
            + "".join(f'<th scope="col">{h}</th>' for h in ("Path ID", "Root", "Format", "Aliases", "Run status", "Native Skia median (%)", "Canvas2D median (%)", "Current Print reference", "Selected run PDF", "Resolver", "Deferred axes"))
            + '</tr></thead><tbody></tbody></table></div><p><a href="corpus-index.json">Complete inventory JSON</a></p>')
    (out / "corpus-index.html").write_text(page("Corpus inventory", body, '<script src="corpus-index.js" defer></script>'))
    paired = statuses.get("Paired", 0)
    percent = 100 * paired / len(rows) if rows else 0
    tag = newest["tag"] if newest else "Unmeasured"
    return f'<p>{tag} · <a href="corpus-index.html">Browse all {len(rows):,} source paths</a> · Paired in this run {paired:,}/{len(rows):,} ({percent:.2f}%)</p>'
