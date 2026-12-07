"""Presentation of validated immutable records; never combines separate attempts."""
import html
import json
from pathlib import Path
import os
import re
from core import coverage
from presentation import LABELS, number, paired_pages

EVIDENCE_REV = "c198dc3ef167df9b84b6825606e98f618fb628f7"
SITE = Path(__file__).with_name("site")
REPO = "https://github.com/postmelee/rhwp-fidelity-dashboard"
UPSTREAM = "https://github.com/edwardkim/rhwp"
TABS = (
    ("overview", "Overview"),
    ("renderers", "Renderer comparison"),
    ("documents", "Documents & pages"),
    ("history", "Run history"),
    ("methods", "Method & sources"),
)
esc = html.escape


def table(title, headers, rows, *, cards=False, row_ids=None):
    head = "".join(
        f'<th scope="col"><button type="button" class="sort" hidden>{esc(h)}</button>'
        f'<span>{esc(h)}</span></th>' for h in headers
    )
    def value_cell(h, value):
        content = esc(str(value))
        if h == "Skia minus Canvas2D (points)" and value != "unavailable":
            delta = float(value)
            side = "positive" if delta >= 0 else "negative"
            content += (f'<span class="gap-track {side}" aria-hidden="true">'
                        f'<i style="width:{min(abs(delta), 100) / 2:.5f}%"></i></span>')
        return f'<td data-label="{esc(h)}">{content}</td>'

    body = "".join(
        (f'<tr id="{esc(row_ids[index])}">' if row_ids is not None else '<tr>') +
        ''.join(value_cell(h, value) for h, value in zip(headers, row)) + '</tr>'
        for index, row in enumerate(rows)
    )
    if not body:
        body = f'<tr><td colspan="{len(headers)}">No rows</td></tr>'
    return (
        f'<div class="scroll" tabindex="0" role="region" aria-label="{esc(title)}">'
        f'<table class="{"page-grid" if cards else "metric-grid"}"><caption>{esc(title)}</caption><thead><tr>{head}</tr></thead>'
        f'<tbody>{body}</tbody></table></div>'
    )


def label(record):
    if record is None:
        return "Unavailable"
    return (f'{esc(record["source_ref"])} · <code>{record["upstream_sha"][:12]}</code> · '
            f'{esc(record["status"])} · {esc(record["resolved_at"])}')


def record_key(record):
    return f'{record["run_id"]}-{record["attempt"]}'


def run_link(record):
    return f'<a href="#run-{record_key(record)}">{label(record)}</a>'


def status_text(record, evidence):
    job = evidence.get("checkout_contract_job")
    if job:
        return (
            'Checkout contract failed · Scores unavailable · '
            f'<a href="{REPO}/actions/runs/{record["run_id"]}/job/{job}">Measurement log</a>'
        )
    return {
        "complete": "Measurement complete",
        "partial": "Partial measurement",
        "failed": "Measurement failed · no scores",
        "empty": "Empty corpus",
    }.get(record["status"], "Unmeasured")


def publication_text(record, evidence):
    job = evidence.get("pages_job")
    if not job:
        return "Unknown · no audited publish job"
    status = {
        "success": "Published · publish job succeeded",
        "failure": "Pages publish job failed",
    }.get(evidence["pages_result"], "Publish job " + evidence["pages_result"])
    return f'<a href="{REPO}/actions/runs/{record["run_id"]}/job/{job}">{esc(status)}</a>'


def metric_list(items):
    rows = "".join(f"<dt>{esc(key)}</dt><dd>{esc(value)}</dd>" for key, value in items)
    return f'<dl class="metrics">{rows}</dl>'


def decision_card(title, status, items, href, link_text):
    return (
        f'<article class="decision"><h3>{esc(title)}</h3>'
        f'<span class="badge">{esc(status)}</span>{metric_list(items)}'
        f'<a href="{esc(href)}">{esc(link_text)}</a></article>'
    )


def release_panel(sha, tag, attempts, docs):
    last = attempts[-1] if attempts else None
    complete = next((r for r in reversed(attempts) if r["status"] == "complete"), None)
    record = complete or last
    pairs = paired_pages(record, docs) if record else []
    measured = sorted((r for r in pairs if r[4] is not None), key=lambda r: -abs(r[4]))
    target = sum(d["pages"] for d in docs)
    state = {"complete": "Smoke complete", "partial": "Partial measurement",
             "failed": "Attempt failed", "empty": "Empty corpus"}
    heading = state.get(record["status"], "Unavailable") if record else "Unmeasured"
    compare = "#compare-" + record_key(record) if record else "#renderers"
    document = "#document-" + record_key(record) if record else "#documents"
    passing = sum(min(r[2], r[3]) >= 90 for r in measured)
    comparison = [
        ("Paired pages / target", f"{len(measured)}/{target}"),
        ("Both ≥90% / paired pages", f"{passing}/{len(measured)}" if measured else "Unmeasured"),
    ]
    wasm_pages = sum(len(doc["scores"]) for doc in record["measurement"]["backends"]["wasm"]["documents"]) if record else 0
    cards = [
        decision_card("Hancom Print fidelity", heading, comparison, compare, "Renderer scores"),
        decision_card("Browser renderers", "CanvasKit unmeasured", [
            ("WASM Canvas2D pages", f"{wasm_pages}/{target}"),
            ("Skia fidelity protocol", "Native CLI"),
        ], compare, "Backend coverage"),
        decision_card("Canvas tree output parity", "Render Diff unlinked", [
            ("Tree A", "PageRenderTree"), ("Tree B", "PageLayerTree"),
        ], "#methods", "Render Diff source"),
    ]
    source = f'<p>Measurement evidence: {run_link(record)}</p>' if record else ""
    if record:
        counts = []
        for key, name in (("wasm", "Canvas2D"), ("native", "Native Skia")):
            known, equal = page_count_evidence(record["measurement"]["backends"][key])
            counts.append(f"{name} {equal}/{known}" if known else f"{name} unavailable")
        source += ('<h4>Hancom page-count agreement</h4>'
                   f'<p>Matching / known documents · {" · ".join(counts)}</p>')
    if last and last != record:
        source += f'<p>Most recent attempt: {run_link(last)}</p>'
    body = (f'<h3 class="release-title">{esc(tag)} · {heading}{" (smoke scope)" if not record else ""}</h3>'
            f'<div class="cards decisions">{"".join(cards)}</div>{source}')
    if measured:
        body += '<h4>Lowest page silhouette vs Hancom (%)</h4>'
        for name, index in (("Canvas2D", 2), ("Native Skia", 3)):
            value = min(row[index] for row in measured)
            body += (f'<div class="score-line"><span>{name}</span>'
                     f'<meter aria-label="{name} lowest paired page" min="0" max="100" value="{value}"></meter>'
                     f'<strong>{number(value)}%</strong></div>')
        names = {d["id"]: Path(d.get("document", {}).get("source", d["id"])).name for d in docs}
        rows = [(names[key], page, number(w), number(n), f"{delta:+.5f}") for key,page,w,n,delta in measured[:5]]
        body += table("Largest differences against the same Hancom page", [
            "Document", "Page", "Canvas2D", "Native Skia", "Skia minus Canvas2D (points)",
        ], rows, cards=True)
        body += f'<p>Equal scores / paired pages · {sum(r[4] == 0 for r in measured)}/{len(measured)} · <a href="{document}">All page results</a></p>'
    return f'<div class="release-view" id="release-{esc(sha)}">{body}</div>'


def release_groups(records, release):
    groups = {release["sha"]: []}
    tags = {release["sha"]: release["tag"]}
    stable = {release["sha"]}
    for record in records:
        sha = record["upstream_sha"]
        groups.setdefault(sha, []).append(record)
        if record["source_kind"] == "stable-release":
            stable.add(sha)
        if sha != release["sha"] and (sha not in tags or record["source_kind"] == "stable-release"):
            tags[sha] = record["source_ref"]

    def order(sha):
        version = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tags[sha])
        return (sha == release["sha"], sha in stable, tuple(map(int, version.groups())) if version else (),
                groups[sha][-1]["resolved_at"] if groups[sha] else "", sha)

    ordered = sorted(groups, key=order, reverse=True)
    return [(sha, tags[sha] if sha in stable else "Manual · " + tags[sha], groups[sha]) for sha in ordered]


def release_picker(groups):
    options = "".join(f'<option value="release-{esc(sha)}">{esc(tag)} · {esc(sha[:8])}</option>'
                      for sha, tag, _ in groups)
    return (f'<label class="release-picker" hidden>Measurement revision '
            f'<select id="release-picker">{options}</select></label>')


def inventory_section(snapshot):
    items = [
        ("HWP / HWPX paths", f'{snapshot["source_paths"]:,}'),
        ("Distinct Git blobs", f'{snapshot["unique_blobs"]:,}'),
        ("Sources verified in audited Print receipt", str(snapshot["receipt_verified_sources"])),
    ]
    revision = snapshot["source_revision"]
    totals = [(root, counts["hwp"], counts["hwpx"]) for root, counts in snapshot["by_root"].items()]
    return (f'<h3>Corpus inventory</h3>{metric_list(items)}'
            f'<details><summary>Inventory by directory</summary>'
            f'{table("Source paths", ["Directory", "HWP", "HWPX"], totals, cards=True)}'
            f'<p><a href="{UPSTREAM}/tree/{revision}">Corpus revision · {revision[:12]}</a> · '
            f'<a href="{UPSTREAM}/blob/{revision}/{esc(snapshot["receipt_file"])}">Audited Print receipt</a></p>'
            '</details>')


def overview(records, docs, release, groups):
    latest_complete = next((r for r in reversed(records) if r["status"] == "complete"), None)
    latest_note = "Unmeasured" if latest_complete is None else run_link(latest_complete)
    if latest_complete and latest_complete["upstream_sha"] != release["sha"]:
        latest_note += f' · <a href="#release-{latest_complete["upstream_sha"]}">Release overview</a>'
    scope = (f'<p class="scope"><strong>Smoke scope</strong> · {len(docs)} approved documents · '
             f'{sum(d["pages"] for d in docs)} target pages</p>')
    return (scope + f'<p>Stable release observed {esc(release["observed_on"])} UTC: '
            f'<a href="{UPSTREAM}/releases/tag/{esc(release["tag"])}">{esc(release["tag"])}</a></p>'
            f'<p>Last recorded complete: {latest_note}</p>'
            + "".join(release_panel(sha, tag, attempts, docs) for sha, tag, attempts in groups))


def page_count_evidence(backend):
    known = [d for d in backend["documents"]
             if d["pdf_pages"] is not None and d["rendered_pages"] is not None]
    return len(known), sum(d["pdf_pages"] == d["rendered_pages"] for d in known)


def renderer_tables(record, docs):
    summary = []
    for key in ("wasm", "native"):
        backend = record["measurement"]["backends"][key]
        totals = coverage(backend, docs)
        known, equal = page_count_evidence(backend)
        rate = f"{equal}/{known} ({100*equal/known:.1f}%)" if known else "unavailable"
        summary.append([
            LABELS[key], backend["status"], f'{totals["measured_docs"]}/{len(docs)}',
            totals["failed_docs"], totals["skipped_docs"],
            f'{totals["measured_pages"]}/{totals["target_pages"]}',
            totals["failed_pages"], totals["skipped_pages"], totals["unmeasured_pages"], rate,
            len(docs)-known, number(totals["min"]), number(totals["p10"]),
            number(totals["median"]), totals["below90"] if totals["measured_pages"] else "unavailable",
            ("yes" if backend["quality_alert"] else "no") if totals["measured_pages"] else "unavailable",
        ])
    metrics = ["Backend", "Status", "Docs complete/target", "Docs failed", "Docs skipped",
               "Pages measured/target", "Pages failed", "Pages skipped", "Pages unmeasured",
               "Page-count equal/known docs", "Count unknown docs", "Lowest silhouette (%)",
               "P10 (%)", "Median (%)", "Pages below 90%", "Quality alert"]
    rows = list(zip(metrics, *summary))
    return table("Backend coverage and silhouette", ["Metric", *[LABELS[k] for k in ("wasm", "native")]], rows[1:])


def document_table(record, docs):
    backends = record["measurement"]["backends"]
    names = {d["id"]: Path(d.get("document", {}).get("source", d["id"])).name for d in docs}
    expected_pages = {d["id"]: d["pages"] for d in docs}
    results = {key: {d["id"]: d for d in backends[key]["documents"]} for key in ("wasm", "native")}
    pairs = sorted(paired_pages(record, docs), key=lambda row: (row[4] is None, -abs(row[4] or 0)))
    rows = []
    for doc_id, page, _, _, delta in pairs:
        values = []
        for key in ("wasm", "native"):
            result = results[key].get(doc_id)
            if result is None:
                values.append("unavailable")
                continue
            score = next((entry["raw"] for entry in result["scores"] if entry["page"] == page), None)
            if delta is None:
                rendered = result["rendered_pages"]
                expected = expected_pages[doc_id]
                values.append(f'{number(score)} · {result["status"]} · {rendered if rendered is not None else "?"}/{expected} pages')
            else:
                values.append(number(score))
        rows.append((names[doc_id], page, *values, f"{delta:+.5f}" if delta is not None else "unavailable"))
    return table("Document and page details", [
        "Document", "Page", "Canvas2D vs Hancom (%)", "Native Skia vs Hancom (%)", "Skia minus Canvas2D (points)",
    ], rows, cards=True)


def run_views(groups, docs, prefix, render):
    parts = []
    for sha, tag, attempts in groups:
        if not attempts:
            parts.append(f'<p data-release="{sha}" data-preferred="true">{esc(tag)} · Unmeasured</p>')
            continue
        preferred = next((r for r in reversed(attempts) if r["status"] == "complete"), attempts[-1])
        for record in reversed(attempts):
            key = record_key(record)
            current = record is preferred
            parts.append(
                f'<details id="{prefix}-{key}" data-release="{sha}" data-preferred="{str(current).lower()}"'
                f'{" open" if current else ""}><summary>{label(record)}</summary>'
                f'<p><a href="#run-{key}">Attempt {key} and provenance</a></p>{render(record, docs)}'
                + (f'<p><a href="#document-{key}">Document and page details</a></p>' if prefix == "compare" else "")
                + '</details>'
            )
    return "".join(parts)


def history_view(records, observations):
    if not records:
        return '<p>Recorded attempts · 0</p>'
    parts = [
        '<label for="filter" hidden>Measurement status</label> '
        '<select id="filter" hidden><option value="">All</option>'
        '<option value="complete">Complete</option><option value="partial">Partial</option>'
        '<option value="failed">Failed</option><option value="empty">Empty</option></select>'
        '<label hidden><input type="checkbox" id="all-history"> Show all releases</label>'
        '<p id="filter-result" role="status"></p>'
    ]
    for record in reversed(records):
        key = record_key(record)
        audit = observations.get((record["run_id"], record["attempt"]), {})
        fields = {
            "Engine SHA": record["upstream_sha"], "Measurement revision": record["dashboard_sha"],
            "Source": record["source_kind"], "Protocol": record["protocol"],
            "Corpus SHA-256": record["corpus_sha256"], "Font SHA-256": record["font_sha256"],
            "Adapter SHA-256": record["adapter_sha256"],
            "Environment SHA-256": record["measurement"]["environment_sha256"],
            "Build SHA-256": record["measurement"]["build_sha256"],
        }
        hashes = "".join(f'<dt>{name}</dt><dd><code>{esc(value or "unavailable")}</code></dd>'
                         for name, value in fields.items())
        parts.append(
            f'<details class="history-run" id="run-{key}" data-release="{record["upstream_sha"]}" data-status="{record["status"]}">'
            f'<summary>{label(record)}</summary><dl class="outcomes">'
            f'<dt>Measurement</dt><dd>{status_text(record, audit)}</dd>'
            f'<dt>Publication</dt><dd>{publication_text(record, audit)}</dd></dl>'
            f'<p><a href="#compare-{key}">Renderer comparison</a> · '
            f'<a href="#document-{key}">Documents &amp; pages</a> · '
            f'<a href="records/{key}.json">Numeric record {key}</a> · '
            f'<a href="{REPO}/actions/runs/{record["run_id"]}/attempts/{record["attempt"]}">Actions attempt</a> · '
            f'<a href="{REPO}/blob/{record["dashboard_sha"]}/corpus/manifest.json">Exact corpus contract</a></p>'
            f'<h3>Reproduction and provenance</h3><dl>{hashes}</dl></details>'
        )
    return "".join(parts)


def methods():
    revision = os.environ.get("GITHUB_SHA", "")
    if re.fullmatch(r"[0-9a-f]{40}", revision):
        revision_label = f'<a href="{REPO}/commit/{revision}"><code>{revision}</code></a>'
    else:
        revision_label = "Unavailable (local build)"
    contract = metric_list([
        ("Reference", "Independent Hancom Print PDF"),
        ("Score", "Raw silhouette overlap · %"),
        ("Raster / ink / dilation", "96 dpi · min(R,G,B) < 232 · 2 px"),
        ("P10", "Nearest-rank 10th percentile"),
        ("Page pair", "Same attempt · complete documents · matching counts"),
        ("Score gap", "Native Skia − WASM Canvas2D · percentage points"),
        ("Runtime / fonts", "Native CLI / browser WASM · backend-specific font selection"),
        ("Quality alerts", "Below 90% · page-count mismatch"),
        ("Inventory coverage", "Source paths paired on both backends for the selected revision / all inventoried source paths"),
        ("Print readiness", "Paths with an accepted Print reference / all inventoried source paths"),
        ("Smoke check", "Four fixed contributor documents · completion within this check"),
        ("History", "Release, devel and smoke attempts with their original measurement timestamps"),
        ("Publication evidence", "Audited job per attempt · unknown otherwise"),
        ("PR evidence", "Measurements for the tested tree, backends and pages recorded by the PR"),
    ])
    return f"""
{contract}
<p>Page build revision: {revision_label}</p>
<h3>PR Visual Sweep</h3>
<ul>
  <li><a href="{UPSTREAM}/pull/9024">rhwp #9024</a> · HWPX · Candidate · 763 pages per backend</li>
  <li><a href="https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/original/head/hwpx-native.tsv">Native TSV</a> · <a href="https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/original/head/hwpx-wasm.tsv">WASM TSV</a> · <a href="https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/README.md">Measurement record</a></li>
</ul>
<h3>Upstream evidence</h3>
<ul>
  <li><a href="{UPSTREAM}/blob/{EVIDENCE_REV}/.github/workflows/oracle-public-advisory.yml">Oracle Public Advisory</a> · Page counts · Match / mismatch / error / unpaired</li>
  <li><a href="{UPSTREAM}/blob/{EVIDENCE_REV}/mydocs/manual/verification/visual_verification_governance.md">Visual review policy</a> · Comparable base/head drop &gt;2 pp · Human review</li>
  <li><a href="{UPSTREAM}/blob/{EVIDENCE_REV}/mydocs/pr/assets/visual-protected-baseline/final.tsv">Protected page floors (TSV)</a> · Historical thresholds · Per page / backend · Two decimals</li>
  <li><a href="{UPSTREAM}/blob/{EVIDENCE_REV}/tools/fidelity_compare/README.md">Document structure checks</a> · Missing / misplaced text candidates</li>
</ul>
<h3>Sources</h3>
<ul>
  <li><a href="{REPO}/blob/main/docs/METHODOLOGY.md">Measurement methodology</a></li>
  <li><a href="{REPO}/blob/main/docs/CORPUS.md">Corpus scopes and reference approvals</a></li>
  <li><a href="cohort-runs.json">Release and devel measurements</a></li>
  <li><a href="corpus-index.html">All source paths and their measurement status</a></li>
  <li><a href="{REPO}/tree/data/records">Smoke runs</a></li>
  <li><a href="{UPSTREAM}/blob/197ce19e99438c2cba452c654ae1af504dab85ec/rhwp-studio/e2e/canvas-render-diff.test.mjs">Upstream Canvas tree comparison and pixel tolerances</a></li>
  <li><a href="summary.json">Machine-readable current snapshot</a></li>
</ul>
"""


def historical_pr_pages(out):
    rows = json.loads((SITE / "pr-9024-pages.json").read_text())
    by_gap = sorted(rows, key=lambda row: (-abs(round(row[1] - row[2], 2)), row[0]))
    headers = ["Page", "Native Skia (%)", "WASM Canvas2D (%)", "Skia minus Canvas2D (pp)"]
    body = "".join(
        "<tr>" + "".join(f'<td data-label="{header}">{value}</td>' for header, value in zip(
            headers, [p, f"{native:.2f}", f"{wasm:.2f}", f"{native - wasm:+.2f}"])) + "</tr>"
        for p, native, wasm in by_gap
    )
    labels = "".join(f'<th scope="col">{header}</th>' for header in headers)
    source = f"{UPSTREAM}/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/"
    (out / "pr-9024.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>rhwp PR #9024 · HWPX pages</title><link rel="stylesheet" href="dashboard.css"></head>
<body><main><a href="index.html#renderers">Renderer comparison</a><h1>PR #9024 · HWPX</h1>
<p>Historical PR measurement · 763 paired pages · Hancom Print · 96 DPI</p>
<p>Supplied font files · Native 75 / WASM 71 · Different font sets</p>
<p>Reference PDF · Local-only · <a href="{source}input-commit-audit.json">Input hashes</a></p>
<p><a href="{source}original/head/hwpx-native.tsv">Native TSV</a> ·
<a href="{source}original/head/hwpx-wasm.tsv">WASM TSV</a> ·
<a href="{source}visual-provenance.json">TSV provenance</a> ·
<a href="{source}producer.json">Measured build</a> · <a href="{UPSTREAM}/pull/9024">PR</a></p>
<div class="scroll"><table class="page-grid"><caption>Raw silhouette · Absolute score gap ↓</caption>
<thead><tr>{labels}</tr></thead><tbody>{body}</tbody></table></div></main></body></html>
""", encoding="utf-8")


def transition_scope(out, report):
    corpus = out / "corpus-index.json"
    if not corpus.is_file():
        return ""
    inventory = json.loads(corpus.read_bytes())
    by_blob = {}
    checks = {r["sampleId"]: r for r in report["readiness"]}
    for row in report["rows"]:
        if row["backend"] == "canvaskit-default":
            identity = row["comparisonIdentity"]
            sample = identity["sampleId"]
            by_blob.setdefault(report["input_blobs"][sample], []).append({
                "sample": sample, "page": identity["page"] + 1, "profile": identity["profile"],
                "active_backend": checks[sample]["activeBackend"], "surface": checks[sample]["surfaceBackend"],
                "passed": checks[sample]["passed"]})
    rows = []
    for path in inventory["rows"]:
        screen = by_blob.get(path["blob"], [])
        blockers = ["no_same_revision_canvaskit_print_comparison", "no_studio_edit_save_reopen_evidence"]
        if not screen:
            blockers.append("no_screen_capture_for_input")
        elif not all(r["passed"] for r in screen):
            blockers.append("studio_readiness_gate_failed")
        else:
            blockers.append("screen_evidence_limited_to_listed_pages")
        if not path["receipt_verified"]:
            blockers.append("no_verified_print_pair_in_audited_receipts")
        rows.append({"path_sha256": path["path_sha256"], "blob": path["blob"], "screen": screen,
                     "blockers": blockers})
    payload = {"engine_sha": report["source_sha"], "tree": report["tree"], "corpus_sha": inventory["source_revision"],
               "run": report["run"], "job": report["job"], "attempt": report["attempt"], "rows": rows}
    (out / "canvaskit-scope.json").write_text(json.dumps(payload, separators=(",", ":")))
    observed = sum(bool(row["screen"]) for row in rows)
    return (f'<p>At this revision, {observed:,} of {len(rows):,} inventory paths match tested input bytes. '
            '<a href="canvaskit-scope.json">Per-path tested pages and outstanding transition checks</a></p>')


def studio_screen_evidence(out):
    report = json.loads((SITE / "studio-screen.json").read_text())
    observed = {row["comparisonIdentity"]["sampleId"]: row for row in report["rows"]
                if row["backend"] == "canvaskit-default"}
    rows = []
    for check in report["readiness"]:
        sample = check["sampleId"]
        row = observed[sample]
        timings = row["timings"]
        rows.append([sample, row["comparisonIdentity"]["page"] + 1,
                     row["comparisonIdentity"]["backend"], check["surfaceBackend"],
                     check["backendFallbackReason"] or check["surfaceFallbackReason"] or "None recorded",
                     f'{timings["documentLoadAndInitialRenderMs"]:.1f}',
                     f'{timings["warmReplayMs"]:.1f}', "Pass" if check["passed"] else ", ".join(check["blockers"])])
    source = f'https://github.com/edwardkim/rhwp/actions/runs/{report["run"]}/job/{report["job"]}'
    return ('<h3>Studio browser checks · screen</h3>'
            f'<p>devel <code>{report["source_sha"][:12]}</code> · {esc(report["browser"])} · '
            'first page of eight representative documents. Editing, saving and round-trip behavior have no coverage in this report.</p>'
            + table("CanvasKit observed in Studio", ["Document", "Page", "Backend", "Surface", "Fallback",
                    "Cold load and render (ms)", "Warm replay (ms)", "Readiness budget"], rows, cards=True)
            + f'<p><a href="{source}">Producer job</a> · <a href="studio-screen.json">Canvas2D and CanvasKit capture records</a></p>'
            + transition_scope(out, report))


def preferred_cohort(runs, sha, tag):
    matching = [run for run in runs if run["engine_sha"] == sha and run["tag"] == tag]
    preferred = max(matching, key=lambda run: (
        run.get("all_worker_environments_paired_docs", run["paired_docs"]),
        run.get("all_worker_environments_paired_pages", run["paired_pages"]),
        run["run_id"], run["attempt"],
    ), default=None)
    latest = max(matching, key=lambda run: (run["run_id"], run["attempt"]), default=None)
    return preferred, latest


def corpus_measurement_panel(inventory, groups, runs, *, view="renderers", print_readiness=None):
    total = inventory["source_paths"]
    sections = []
    for sha, tag, _ in groups:
        run, latest = preferred_cohort(runs, sha, tag)
        paired = run.get("all_worker_environments_paired_docs", run["paired_docs"]) if run else 0
        primary_label = " · primary worker environment" if run and run.get("multiple_worker_environments") else ""
        run_key = f'{run["run_id"]}-{run["attempt"]}' if run else None
        inventory_url = f"corpus-index.html?run={run_key}" if run_key else "corpus-index.html"
        target = (f'{run["documents"]:,} paths · {run["target_pages"]:,} reference pages'
                  if run else "No archived corpus run")
        rows = []
        for backend, title in (("native", "Native Skia"), ("wasm", "WASM Canvas2D")):
            values = run["by_backend"][backend] if run else {}
            scores = [f"{values[k]:.5f}" if values.get(k) is not None else "Unmeasured"
                      for k in ("median", "p10", "min")]
            rows.append([title, values.get("measured_docs", 0), values.get("measured_pages", 0), *scores])
        if view == "renderers":
            rows.extend([[title, 0, 0, "Unmeasured", "Unmeasured", "Unmeasured"]
                         for title in ("WASM CanvasKit", "Render IR output")])
        score_link = f'<a class="action primary" href="cohort-{run_key}.html">Document and page scores</a>' if run_key else ""
        paired_pages = ""
        if run:
            archived_pages = run.get("all_worker_environments_paired_pages", run["paired_pages"])
            paired_pages = (f'<small>{archived_pages:,} paired pages · '
                            f'<a href="cohort-{run_key}.html">Run {run_key}</a></small>')
        cloud_note = ""
        if run and (cloud_paired := run.get("separate_cloud_print_paired_docs")):
            cloud_pages = run["separate_cloud_print_paired_pages"]
            cloud_note = (f'<p><a href="cloud-print.html#revision-{esc(sha)}">Cloud Print on this revision</a> · '
                          f'{cloud_paired:,} additional paths, {cloud_pages:,} paired pages in a separate execution environment.</p>')
        unique_card = ""
        export_note = ""
        measurement_label = "Measured by both renderers"
        if view == "overview" and run and "unique_paired_docs" in run:
            unique = run["unique_paired_docs"]
            measurement_label = "Archived run coverage"
            unique_card = ('<div class="coverage-card coverage-unique"><span>Unique measured paths across execution environments</span>'
                           f'<strong>{unique:,} / {total:,} ({100 * unique / max(total, 1):.2f}%)</strong>'
                           f'<small>{run["unique_paired_pages"]:,} pages compared to independent Print by both renderers</small></div>')
        if view == "overview" and run and run.get("paired_pdf_export_docs"):
            export_note = (f'<p><a href="cohort-{run_key}.html#pdf-export-provenance">PDF Save As in the archived run</a> · '
                           f'{run["paired_pdf_export_docs"]:,} paired paths, {run["paired_pdf_export_pages"]:,} pages '
                           'excluded from independent Print coverage.</p>')
        if run and run.get("paired_pdf_export_docs"):
            measurement_label = "Archived run coverage"
        measurement_card = (f'<div class="coverage-card coverage-main"><span>{measurement_label}</span>'
                            f'<strong>{100 * paired / max(total, 1):.2f}%</strong>'
                            f'<progress aria-label="Completed by both renderers" value="{paired}" max="{max(total, 1)}"></progress>'
                            f'<small>{paired:,} / {total:,} source paths</small>')
        if view == "overview" and print_readiness is not None:
            ready = print_readiness["ready_paths"]
            paired_ready = run.get("all_worker_environments_current_ready_paths_paired_here",
                                   run["current_ready_paths_paired_here"]) if run else 0
            if run:
                targeted = run.get("current_ready_paths_targeted_here")
                if targeted is None:
                    gaps = f'<small>Ready paths without paired results: {ready - paired_ready:,}</small>'
                else:
                    gaps = (f'<small><a href="{inventory_url}&amp;coverage=outside">'
                            f'Ready paths outside this run’s input set: {ready - targeted:,}</a></small>'
                            f'<small><a href="{inventory_url}&amp;coverage=incomplete">'
                            f'Targeted paths without complete paired results: {targeted - paired_ready:,}</a></small>')
            else:
                gaps = '<small>No archived measurement for this selection.</small>'
            absent = print_readiness["paths_without_admitted_print_pair"]
            awaiting_url = f"{inventory_url}&amp;coverage=awaiting" if run_key else "corpus-index.html?coverage=awaiting"
            coverage = ('<div class="coverage-grid">' + measurement_card + paired_pages + '</div>'
                        f'<div class="coverage-card"><span>Print references ready now</span><strong>{ready:,}</strong>'
                        f'<small>{ready:,} / {total:,} source paths · {print_readiness["ready_reference_pages"]:,} reference pages</small>'
                        f'{gaps}</div>'
                        f'<div class="coverage-card"><span>Without an admitted Print pair</span><strong>{absent:,}</strong>'
                        f'<small><a href="{awaiting_url}">Browse paths awaiting a Print pair</a></small></div></div>'
                        f'<p>Archived run target · {target}</p>')
        else:
            coverage = ('<div class="coverage-grid">' + measurement_card + '</div>'
                        f'<div class="coverage-card"><span>Paths without a paired result</span><strong>{total - paired:,}</strong>'
                        '<small>Includes paths outside this archived run and incomplete results</small></div>'
                        f'<div class="coverage-card"><span>Measurement target</span><b>{target}</b>'
                        + paired_pages + '</div></div>')
        if view == "overview":
            if latest is not run:
                latest_key = f'{latest["run_id"]}-{latest["attempt"]}'
                latest_paired = latest.get("all_worker_environments_paired_docs", latest["paired_docs"])
                latest_pages = latest.get("all_worker_environments_paired_pages", latest["paired_pages"])
                coverage += (f'<p>Showing the archived run with the most fully paired paths for this revision. '
                             f'<a href="cohort-{latest_key}.html">Latest archived run {latest_key}</a> '
                             f'has {latest_paired:,} paired paths and {latest_pages:,} paired pages.</p>')
            print_check = "No fully paired documents to evaluate."
            scored = run["paired_docs"] if run else 0
            if scored:
                passed = run["docs_at_or_above_90"]
                print_check = (f'<strong>{passed:,}/{scored:,} ({100 * passed / scored:.1f}%)</strong> '
                               'fully measured documents scored at least 90% silhouette on every page '
                               'in both renderers. ')
                if (low := run["lowest_below_90"]) is not None:
                    minimum = f'{low["score"]:.5f}%'
                    renderer = {"native": "Native Skia", "wasm": "WASM Canvas2D"}[low["backend"]]
                    href = f'cohort-{run_key}.html#page-{esc(low["document"])}-{low["page"]}'
                    print_check += (f'{scored - passed:,} had a page below 90%. '
                                    f'<a href="{href}">Lowest page ({renderer}, {minimum})</a>')
            check_label = "Archived whole-document score check" if export_note else "Whole-document Print check"
            coverage += f'<h4>{check_label}{primary_label}</h4><p>{print_check}</p>'
        actions = f'<div class="actions">{score_link}<a class="action" href="{inventory_url}">Browse corpus paths</a></div>'
        if view == "documents":
            sections.append(f'<section class="surface" data-release="{sha}" data-preferred="true">'
                            f'<div class="surface-heading"><h3>Browse results</h3>'
                            f'<span class="revision-label">{esc(tag)} · {esc(sha[:8])}</span></div>'
                            f'<p>{target}</p>{actions}</section>')
            continue
        sections.append(f'<section class="surface" data-release="{sha}" data-preferred="true"><div class="surface-heading">'
                        f'<h3>Hancom Print fidelity</h3><span class="revision-label">{esc(tag)} · {esc(sha[:8])}</span></div>'
                        + unique_card + coverage + export_note + cloud_note + actions + table("Fidelity among scored pages · 96 DPI silhouette" + primary_label,
                                          ["Output path", "Completed paths", "Scored pages", "Median (%)",
                                           "P10 (%)", "Minimum (%)"], rows, cards=True)
                        + '</section>')
    return "".join(sections)


def revision_summary(release, runs, total):
    stable, _ = preferred_cohort(runs, release["sha"], release["tag"])
    latest_devel = next((r for r in reversed(runs) if r["tag"] == "devel"), None)
    devel, _ = preferred_cohort(runs, latest_devel["engine_sha"], "devel") if latest_devel else (None, None)
    cards = []
    for label, run in (("Current stable release", stable), ("Latest archived devel", devel)):
        if not run:
            continue
        sha, tag = run["engine_sha"], run["tag"]
        paired = run.get("all_worker_environments_paired_docs", run["paired_docs"])
        key = f'{run["run_id"]}-{run["attempt"]}'
        cards.append(f'<a class="revision-card" data-revision-overview href="cohort-{key}.html" '
                     f'data-revision="{esc(sha)}"><span>{label}</span><b>{esc(tag)} · {esc(sha[:8])}</b>'
                     f'<strong>{paired:,}/{total:,} <small>archived paired paths</small></strong></a>')
    return '<div class="revision-grid">' + "".join(cards) + '</div>' if cards else ""


def render_site(out, records, docs, inventory, cohort_panel="", pr_panel="", *, print_readiness=None):
    snapshot = json.loads((SITE / "evidence.json").read_text())
    if os.environ.get("REFRESH_RELEASE") == "1":
        from datetime import datetime, timezone
        from pipeline import stable_releases, resolve_ref
        try:
            releases = stable_releases()
            if releases:
                tag = releases[-1]["tag_name"]
                sha, _ = resolve_ref(tag)
                snapshot["release"] = {"sha": sha, "tag": tag, "observed_on": datetime.now(timezone.utc).date().isoformat()}
        except (OSError, ValueError, KeyError):
            print("Release lookup unavailable; displaying dated observation.")
    observations = {(e["run_id"], e["attempt"]): e for e in snapshot["attempts"]}
    groups = release_groups(records, snapshot["release"])
    cohort_file = out / "cohort-runs.json"
    cohort_runs = json.loads(cohort_file.read_bytes()) if cohort_file.is_file() else []
    cohort_runs = [run for run in cohort_runs if run["corpus_sha"] == inventory["source_revision"]]
    if cohort_runs:
        known = {sha for sha, _, _ in groups}
        for run in reversed(cohort_runs):
            if run["engine_sha"] not in known:
                groups.append((run["engine_sha"], run["tag"], []))
                known.add(run["engine_sha"])
    summary = revision_summary(snapshot["release"], cohort_runs, inventory["source_paths"])
    whole = corpus_measurement_panel(inventory, groups, cohort_runs, view="overview", print_readiness=print_readiness)
    comparison = corpus_measurement_panel(inventory, groups, cohort_runs)
    documents = corpus_measurement_panel(inventory, groups, cohort_runs, view="documents")
    historical_pr_pages(out)
    history_link = ('<p><a href="source-inventories.html">Compare upstream source inventories</a></p>'
                    if (out / "source-inventories.html").is_file() else "")
    devel_history = ('<p><a href="devel-history.html">Devel commits and unmeasured revisions</a></p>'
                     if (out / "devel-history.html").is_file() else "")
    panes = {
        "overview": summary + whole + '<div id="receipt-run-state" aria-live="polite">View the <a href="https://github.com/postmelee/rhwp-fidelity-dashboard/actions/workflows/track-cohort.yml">corpus measurement workflow</a>.</div>' + '<div class="surface inventory-summary">' + inventory_section(inventory) + history_link + '</div>' + overview(records, docs, snapshot["release"], groups),
        "renderers": (comparison + '<h3>Smoke regression · four-document suite</h3>' + run_views(groups, docs, "compare", renderer_tables)
                      + studio_screen_evidence(out)),
        "documents": (documents + '<p>Default order · Absolute score gap ↓ &nbsp;|&nbsp; Gap scale · −100 to +100 pp</p>'
                      + run_views(groups, docs, "document", document_table)),
        "history": devel_history + cohort_panel + history_view(records, observations) + pr_panel + '<p><a href="pr-9024.html">Historical PR #9024 · 763 paired HWPX pages</a></p>',
        "methods": methods() + "".join(
            f'<p data-release="{sha}" data-preferred="true">Selected revision · {esc(tag)} · '
            + (run_link(next((r for r in reversed(attempts) if r["status"] == "complete"), attempts[-1]))
               if attempts else "No recorded attempt") + "</p>" for sha, tag, attempts in groups
        ),
    }
    nav = "".join(f'<a id="tab-{key}" href="#{key}">{esc(title)}</a>' for key, title in TABS)
    sections = "".join(
        f'<section id="{key}" aria-labelledby="heading-{key}"><h2 id="heading-{key}">'
        f'{esc(title)}</h2>{panes[key]}</section>' for key, title in TABS
    )
    (out / "index.html").write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>rhwp fidelity dashboard</title>
<link rel="stylesheet" href="dashboard.css">
<script src="dashboard.js" defer></script><script src="receipt-status.js" defer></script>
</head>
<body class="dashboard">
<a class="skip" href="#overview">Skip to dashboard content</a>
<aside class="sidebar">
<a class="brand" href="#overview"><b>rhwp</b></a>
<nav aria-label="Dashboard views">{nav}</nav>
</aside>
<header class="masthead"><div><h1>Fidelity dashboard</h1><p>Renderer fidelity against Hancom Print PDF</p></div>{release_picker(groups)}</header>
<main id="content">{sections}</main>
<footer>Public data · Numeric results &amp; approved metadata</footer>
</body>
</html>
""", encoding="utf-8")
    for asset in ("dashboard.css", "dashboard.js", "studio-screen.json"):
        (out / asset).write_bytes((SITE / asset).read_bytes())
