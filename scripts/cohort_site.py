"""Build release-scoped receipt coverage without mixing smoke runs or PR scores."""
import html
from collections import defaultdict
from pathlib import Path

from core import BACKENDS, CANVAS_INVALID_STYLE, canonical, coverage, digest, read_json, stats, write_json
from pdf_export_provenance import pdf_export_origin
from receipt_archive import validate_archive
from receipt_cohort import contract

esc = html.escape


def summarize(record, current_inputs=None):
    rows = {b: [] for b in BACKENDS}
    for stage in record["stages"].values():
        for b in BACKENDS:
            rows[b].extend(stage["measurement"]["backends"][b]["documents"])
    by_id = {b: {r["id"]: r for r in rows[b]} for b in BACKENDS}
    counts = {b: coverage({"documents": rows[b]}, record["docs"]) for b in BACKENDS}
    paired_docs = 0
    paired_paths = {}
    paired_pdf_exports = {}
    current_ready_targeted = 0
    current_ready_paired = 0
    all_pages_above_floor = 0
    lowest = None
    paired_pages = 0
    details = []
    for doc in record["docs"]:
        key = doc["id"]
        pair = [by_id[b].get(key, {}) for b in BACKENDS]
        status = [r.get("status", "unavailable") for r in pair]
        matches = all(r.get("pdf_pages") == r.get("rendered_pages") == doc["pages"] for r in pair)
        complete_pair = status == ["complete", "complete"] and matches
        paired_docs += int(complete_pair)
        scores = [{p["page"]: p["raw"] for p in r.get("scores", [])} for r in pair]
        ready = current_inputs.get(doc["path_sha256"]) if current_inputs is not None else None
        if ready and all(ready[k] == doc[k] for k in ("source_sha256", "pdf_sha256", "pages")):
            current_ready_targeted += 1
            current_ready_paired += int(complete_pair)
        if complete_pair:
            path = doc["path_sha256"]
            origin = pdf_export_origin(path, doc["source_sha256"], doc["pdf_sha256"])
            if origin:
                paired_pdf_exports[key] = (doc["pages"], origin)
            else:
                paired_paths[path] = (doc["source_sha256"], doc["pages"])
            score, page_number, backend = min((score, page_number, backend)
                                              for backend, page_scores in zip(BACKENDS, scores)
                                              for page_number, score in page_scores.items())
            if score >= 90:
                all_pages_above_floor += 1
            elif lowest is None or score < lowest["score"]:
                lowest = {"document": key, "page": page_number, "backend": backend, "score": score}
        status_text = " / ".join(status)
        if pair[1].get("failure_code") == CANVAS_INVALID_STYLE:
            status_text += " (Canvas text measurement rejected a style)"
        for page in range(1, doc["pages"] + 1):
            n, w = (s.get(page) for s in scores)
            paired = matches and n is not None and w is not None
            paired_pages += int(paired)
            details.append({"document": key, "page": page, "native": n, "wasm": w,
                            "delta": n - w if paired else None, "status": status_text,
                            "page_counts": [r.get("rendered_pages") for r in pair] + [doc["pages"]],
                            "path_sha256": doc["path_sha256"]})
    summary = {"by_backend": counts, "paired_docs": paired_docs, "paired_pages": paired_pages,
               "docs_at_or_above_90": all_pages_above_floor, "lowest_below_90": lowest, "pages": details,
               "paired_paths": paired_paths, "paired_pdf_exports": paired_pdf_exports}
    if current_inputs is not None:
        summary["current_ready_paths_targeted_here"] = current_ready_targeted
        summary["current_ready_paths_paired_here"] = current_ready_paired
    return summary


def other_worker_coverage(record, current_inputs=None):
    execution = record["shard_execution"]
    docs = {doc["id"]: doc for doc in record["docs"]}
    coverage_by_slot = {}
    for sources in execution["stages"].values():
        for source in sources:
            if source["state"] != "observed_other_environment":
                continue
            slot = source["slot"]
            numeric = execution["other_environments"][slot]["worker"]["numeric"]
            coverage_by_slot[slot] = summarize(
                {"docs": [docs[key] for key in source["documents"]], "stages": {slot: numeric}}, current_inputs)
    return coverage_by_slot


def page(title, body, script="", *, section="documents", section_label="Documents & pages"):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
<link rel="stylesheet" href="dashboard.css">{script}</head><body><main>
<a id="dashboard-return" href="index.html#{esc(section)}">{esc(section_label)}</a><h1>{esc(title)}</h1>{body}</main></body></html>"""


def family_table(record, config, details):
    from preview_presentation import table
    if record["cohort_sha256"] != digest(canonical(config)):
        return ""
    families = {
        "issue8573": "Table and picture anchors (#8573)",
        "issue8664": "Zero-size paragraph (#8664)",
        "issue8665": "Title pagination (#8665)",
        "issue8678": "Chart value axes (#8678)",
        "issue8680": "Wingdings symbols (#8680)",
        "issue8690": "Lines in split table cells (#8690)",
    }
    members = {d["id"]: families.get(Path(d["input"]).parent.name, "Unclassified") for d in config["documents"]}
    grouped = {}
    for row in details:
        grouped.setdefault(members[row["document"]], []).append(row)
    rows = []
    for name, pages in sorted(grouped.items()):
        paired = [r for r in pages if r["delta"] is not None]
        values = [stats([r[b] for r in paired])["median"] for b in BACKENDS]
        rows.append([name, len({r["document"] for r in pages}), f"{len(paired)}/{len(pages)}",
                     *[f"{v:.5f}" if v is not None else "Unmeasured" for v in values]])
    return table("Upstream fixture families · median on paired pages", ["Case family", "Documents",
                 "Paired / target pages", "Native Skia (%)", "WASM Canvas2D (%)"], rows, cards=True)


def additional_cloud_coverage(record, packet):
    if packet is None or packet["inventory_revision"] != record["corpus_sha"]:
        return {}
    targeted = {doc["path_sha256"] for doc in record["docs"]}
    pages_by_path = {}
    for case in packet["cases"]:
        if case["engine_sha"] != record["engine_sha"] or case["measurement"]["protocol"] != record["protocol"]:
            continue
        path = digest(case["source"].encode("utf-8"))
        if path not in targeted and not pdf_export_origin(path, case["source_sha256"], case["pdf_sha256"]):
            pages_by_path.setdefault(path, set()).add(case["print"]["pages"])
    unambiguous = [next(iter(pages)) for pages in pages_by_path.values() if len(pages) == 1]
    if not unambiguous:
        return {}
    return {"separate_cloud_print_paired_docs": len(unambiguous),
            "separate_cloud_print_paired_pages": sum(unambiguous)}


def add_revision_coverage(archive, paired, packet, inventory_revision):
    if packet and packet["inventory_revision"] == inventory_revision:
        for case in packet["cases"]:
            if "evidence" in case:
                key = (case["engine_sha"], inventory_revision, case["measurement"]["protocol"])
                path = digest(case["source"].encode("utf-8"))
                if not pdf_export_origin(path, case["source_sha256"], case["pdf_sha256"]):
                    paired[key][path].add((case["source_sha256"], case["print"]["pages"]))
    totals = {}
    for (engine, corpus, protocol), paths in paired.items():
        if corpus == inventory_revision:
            pages = [next(iter(proofs))[1] for proofs in paths.values() if len(proofs) == 1]
            totals[engine, corpus, protocol] = {"unique_paired_docs": len(pages), "unique_paired_pages": sum(pages)}
    for run in archive:
        run.update(totals.get((run["engine_sha"], run["corpus_sha"], run["protocol"]), {}))


def build(folder, out, inventory, current_inputs=None, *, cloud_print=None):
    from cohort_checkpoint_index import build_checkpoints

    config, docs = contract()
    archive = []
    paired = defaultdict(lambda: defaultdict(set))
    records = []
    for source in folder.glob("*.json"):
        record = validate_archive(read_json(source))
        records.append(record)
        run_key = f'{record["run_id"]}-{record["attempt"]}'
        if source.stem != run_key:
            raise ValueError("Mislabeled archived measurement")
        intake_link = ""
        if "intake_sha256" in record:
            intake_hash = record["intake_sha256"]
            from indexed_print import snapshot_sha, validate_snapshot
            intake = validate_snapshot(read_json(folder.parent / "receipt-intake" / (intake_hash + ".json")),
                                       record["corpus_sha"])
            if snapshot_sha(intake) != intake_hash:
                raise ValueError("Archived indexed Print snapshot hash changed")
            intake_link = ('<p><a href="https://github.com/postmelee/rhwp-fidelity-dashboard/blob/data/'
                           f'receipt-intake/{intake_hash}.json">Pinned indexed Print intake</a></p>')
        ready_for_run = current_inputs
        if current_inputs is not None and record["corpus_sha"] != inventory["source_revision"]:
            ready_for_run = {}
        summary = summarize(record, ready_for_run)
        name = "cohorts/" + run_key + ".json"
        write_json(out / name, record)
        checkpoint_path = "cohort-checkpoints/" + run_key + ".json"
        checkpoint_index, _ = build_checkpoints(record)
        write_json(out / checkpoint_path, checkpoint_index)
        headline = {k: v for k, v in summary.items() if k not in {"pages", "paired_paths", "paired_pdf_exports"}}
        other_workers = record.get("shard_execution", {}).get("other_environments", {})
        observed = other_worker_coverage(record, ready_for_run) if other_workers else {}
        key = (record["engine_sha"], record["corpus_sha"], record["protocol"])
        eligible = paired[key]
        pdf_exports = {}
        for part in (summary, *observed.values()):
            for path, identity in part["paired_paths"].items():
                eligible[path].add(identity)
            pdf_exports.update(part["paired_pdf_exports"])
        if pdf_exports:
            headline["paired_pdf_export_docs"] = len(pdf_exports)
            headline["paired_pdf_export_pages"] = sum(pages for pages, _ in pdf_exports.values())
        if "shard_execution" in record:
            headline["multiple_worker_environments"] = bool(other_workers)
            keys = ["paired_docs", "paired_pages"]
            if ready_for_run is not None:
                keys.append("current_ready_paths_paired_here")
            for key in keys:
                headline["all_worker_environments_" + key] = summary[key] + sum(item[key] for item in observed.values())
        archive.append({"tag": record["tag"], "engine_sha": record["engine_sha"], "corpus_sha": record["corpus_sha"],
                        "protocol": record["protocol"],
                        "documents": len(record["docs"]), "target_pages": sum(d["pages"] for d in record["docs"]),
                        "run_id": record["run_id"], "attempt": record["attempt"],
                        "record": name, **headline, **additional_cloud_coverage(record, cloud_print)})
        from preview_presentation import table
        def shown(score):
            return "Unmeasured" if score is None else f"{score:.5f}"
        alternate_pages = {(r["document"], r["page"]): r for part in observed.values() for r in part["pages"]}
        display_pages = [alternate_pages.get((r["document"], r["page"]), r) for r in summary["pages"]]
        ordered = sorted(display_pages, key=lambda r: min((v for v in (r["native"], r["wasm"]) if v is not None), default=-1))
        rows = [[r["document"], r["page"], shown(r["native"]), shown(r["wasm"]), shown(r["delta"]),
                 " / ".join("?" if p is None else str(p) for p in r["page_counts"]), r["status"]] for r in ordered]
        scope_header = []
        if other_workers:
            scope_header = ["Worker environment"]
            planned = {doc: src for group in record["shard_execution"]["stages"].values() for src in group
                       for doc in src["documents"]}
            for row in rows:
                source = planned[row[0]]
                if source["state"] == "observed_other_environment":
                    row.append(other_workers[source["slot"]]["worker"]["runner_environment_sha256"][:12])
                elif source["state"] == "observed":
                    row.append(record["shard_execution"]["runner_environment_sha256"][:12])
                else:
                    row.append("Unmeasured")
        caption = table("Reference pages · lowest score first", ["Document", "Page", "Native Skia (%)",
            "WASM Canvas2D (%)", "Native minus WASM (pp)", "Native / WASM / PDF pages", "Native / WASM status", *scope_header],
            rows, cards=True, row_ids=[f"page-{r['document']}-{r['page']}" for r in ordered])
        stats = table("Page-weighted silhouette (%)" + (" · primary worker environment" if other_workers else ""), ["Renderer", "Measured pages", "Median", "P10", "Minimum", "Below 90", "Page count mismatches"],
                      [[label, x["measured_pages"], shown(x["median"]), shown(x["p10"]), shown(x["min"]),
                        x["below90"], x["page_count_mismatch"]] for label, x in zip(("Native Skia", "WASM Canvas2D"), (summary["by_backend"][b] for b in BACKENDS))], cards=True)
        links = "".join(
            f'<p>{esc(stage)} · Reused from {esc(s["tag"])} · '
            f'<a href="https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/{s["run_id"]}/attempts/{s["attempt"]}">'
            f'original run {s["run_id"]}, attempt {s["attempt"]}</a></p>'
            for stage, s in record.get("stage_sources", {}).items())
        if other_workers:
            all_docs = headline["all_worker_environments_paired_docs"]
            all_pages = headline["all_worker_environments_paired_pages"]
            links += (f'<p>Paired across all recorded worker environments · {all_docs}/{len(record["docs"])} documents · '
                      f'{all_pages}/{len(rows)} reference pages. Aggregate score statistics use the primary environment. Each page identifies its worker environment.</p>')
            links += table("Shards measured under a different worker environment",
                           ["Shard", "Paired documents", "Paired pages", "Worker runtime SHA-256", "Attempt", "Job"],
                           [[slot, observed[slot]["paired_docs"], observed[slot]["paired_pages"],
                             item["worker"]["runner_environment_sha256"], item["worker"]["numeric"]["attempt"],
                             item["upload"]["job_id"]] for slot, item in sorted(other_workers.items())], cards=True)
        if pdf_exports:
            links += '<p id="pdf-export-provenance">The archived scores include PDF Save As exports. These pairs are excluded from independent Print coverage.</p>'
            links += "<ul>" + "".join(
                f'<li><a href="#page-{esc(doc)}-1">{esc(doc)} · {pages:,} pages</a> · '
                f'<a href="{esc(origin, quote=True)}">Archived conversion script</a></li>'
                for doc, (pages, origin) in sorted(pdf_exports.items())) + "</ul>"
        primary_label = "Primary worker environment · " if other_workers else ""
        registry = "tests/fixtures/oracle_page_count_verified_references.json"
        registry_url = f'https://github.com/edwardkim/rhwp/blob/{record["corpus_sha"]}/{registry}'
        tag = esc(record["tag"])
        reference_label = "Archived PDF references" if pdf_exports else "Hancom Print"
        body = (f'<p>{("Development branch" if tag == "devel" else "Release")} {tag} · <code>{record["engine_sha"][:12]}</code> · {reference_label} · 96 DPI · 2 px</p>'
                f'<p>{primary_label}Paired documents {summary["paired_docs"]}/{len(record["docs"])} · '
                f'Paired pages {summary["paired_pages"]}/{len(rows)}. Matching page counts required for score differences.</p>'
                f'<p><a id="cohort-record" href="{name}">Numeric record and producer hashes</a> · '
                f'<a href="{checkpoint_path}">Verified numeric shard index</a> · '
                f'<a href="https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/{record["run_id"]}/attempts/{record["attempt"]}">Measurement run</a> · '
                f'<a href="https://github.com/edwardkim/rhwp/blob/{record["corpus_sha"]}/{config["receipt"]}">Print receipts</a> · <a href="{registry_url}">Registered reference provenance</a></p>'
                '<p>Each renderer is compared to its Hancom PDF. Direct backend pixel parity and the original Print font environment are unmeasured.</p>' +
                intake_link + links + stats + family_table(record, config, summary["pages"]) +
                '<div class="filters"><label>Find a document <input type="search" id="query"></label> '
                '<label><input type="checkbox" id="problems"> Failures, missing scores or page count mismatches</label>'
                '<label><input type="checkbox" id="native-lower"> Native Skia scores below Canvas2D</label> '
                '<label> Sort <select id="order"><option value="low">Lowest score</option><option value="gap">Largest gap</option>'
                '<option value="page">Document and page</option></select></label></div><p id="count" aria-live="polite"></p>'
                '<article id="page-handoff" aria-labelledby="page-handoff-title" hidden>'
                '<h2 id="page-handoff-title" tabindex="-1"></h2>'
                '<label for="page-handoff-data">Reproduction details</label>'
                '<textarea id="page-handoff-data" readonly rows="8" style="display:block;width:100%"></textarea>'
                '<button id="copy-page-handoff" type="button" disabled>Copy reproduction details</button>'
                ' <a id="page-permalink">Page permalink</a>'
                '<p id="page-handoff-status" role="status"></p></article>' + caption)
        (out / ("cohort-" + run_key + ".html")).write_text(page("Print measurement · " + tag, body,
            '<script src="cohort.js" defer></script>', section=f'documents?release={record["engine_sha"]}'))
    add_revision_coverage(archive, paired, cloud_print, inventory.get("source_revision"))
    archive.sort(key=lambda r: (r["run_id"], r["attempt"]))
    (out / "cohort.js").write_bytes((Path(__file__).with_name("site") / "cohort.js").read_bytes())
    (out / "receipt-status.js").write_bytes((Path(__file__).with_name("site") / "receipt-status.js").read_bytes())
    write_json(out / "cohort-runs.json", archive)
    overview = ('<h3>Receipt-backed measurements</h3>'
                f'<p>Original receipt bundle · {esc(config["tag"])} · {len(docs)} documents · {sum(d["pages"] for d in docs)} reference pages</p>')
    for r in reversed(archive):
        key = f'{r["run_id"]}-{r["attempt"]}'
        paired_docs = r.get("all_worker_environments_paired_docs", r["paired_docs"])
        paired_pages = r.get("all_worker_environments_paired_pages", r["paired_pages"])
        overview += (f'<p><a href="cohort-{key}.html">{esc(r["tag"])} · {paired_docs}/{r["documents"]} paired documents · '
                     f'{paired_pages}/{r["target_pages"]} paired pages</a> · Run {key}</p>')
    if not archive:
        overview += '<p>No archived receipt-backed release measurements.</p>'
    from corpus_index import build as build_index
    overview += build_index(out, inventory, sorted(records, key=lambda r: (r["run_id"], r["attempt"])), current_inputs)
    return archive, overview
