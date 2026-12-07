"""Report incomplete coverage and the largest paired page score gaps on this worker."""
import hashlib
import struct
import sys
from pathlib import Path

from core import BACKENDS, CANVAS_INVALID_STYLE, HASH, KEY, STATES, integer, match, read_json, safe_file


def ranked_pages(backends):
    docs = {b: {r["id"]: r for r in backends[b]["documents"] if r["status"] == "complete"}
            for b in BACKENDS}
    ranked = []
    for key in docs["native"].keys() & docs["wasm"].keys():
        match(KEY, key)
        native, wasm = docs["native"][key], docs["wasm"][key]
        counts = {r[field] for r in (native, wasm) for field in ("pdf_pages", "rendered_pages")}
        if len(counts) != 1 or native["pdf_pages"] is None:
            continue
        scores = [{s["page"]: s["raw"] for s in r["scores"]} for r in (native, wasm)]
        expected = set(range(1, native["pdf_pages"] + 1))
        if not expected or any(s.keys() != expected for s in scores):
            continue
        n, w = scores
        page = min(expected, key=lambda p: (-abs(n[p] - w[p]), min(n[p], w[p]), p))
        gap = abs(n[page] - w[page])
        if gap:
            ranked.append((gap, key, page, n[page], w[page]))
    return sorted(ranked, key=lambda row: (-row[0], row[1]))[:3]


def checked_file(root, relative, expected, *, png=False):
    path = safe_file(root, relative)
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != match(HASH, expected):
        raise ValueError("digest mismatch")
    if png:
        with path.open("rb") as stream:
            header = stream.read(24)
        if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
            raise ValueError("invalid PNG header")
        width, height = struct.unpack(">II", header[16:])
        if not width or not height:
            raise ValueError("invalid PNG dimensions")
        return f"{width}×{height} {actual}"
    return actual


def page_inputs(root, backend, key, page, score, evidence):
    prefix = f"{backend}/full/{key}/{key}/"
    for name, field in (("silhouette.tsv", "tsv_sha256"), ("run_manifest.json", "run_manifest_sha256")):
        checked_file(root, prefix + name, evidence[field])
    data = read_json(safe_file(root, prefix + f"silhouette-metrics/p{page:06}.json"))
    inputs = data["inputs"]
    if inputs["page"] != page or data["details"]["silhouette_raw_match_percent"] != score:
        raise ValueError("page score mismatch")
    rendered = checked_file(root, prefix + f"rhwp_png/rhwp_{page:03}.png", inputs["rhwp_sha256"], png=True)
    reference = checked_file(root, prefix + f"pdf_png/pdf-{page:03}.png", inputs["pdf_sha256"], png=True)
    return rendered, reference


def report(work):
    measured = read_json(work / "worker.json")["numeric"]
    backends = measured["measurement"]["backends"]
    for backend in BACKENDS:
        for row in backends[backend]["documents"]:
            if row["status"] == "complete":
                continue
            key = match(KEY, row["id"])
            status = row["status"]
            if status not in STATES:
                raise ValueError("Invalid coverage status")
            reference, rendered = (integer(row[field]) if row[field] is not None else "unknown"
                                   for field in ("pdf_pages", "rendered_pages"))
            code = row.get("failure_code")
            reason = f" reason={CANVAS_INVALID_STYLE}" if code == CANVAS_INVALID_STYLE else ""
            print(f"Incomplete coverage: {backend}/{key} status={status} "
                  f"reference_pages={reference} rendered_pages={rendered} compared_pages={len(row['scores'])}{reason}",
                  file=sys.stderr)
    pages = ranked_pages(backends)
    print("### Paired Print page diagnostics")
    if not pages:
        print("\nNo differing scores on complete, page-count-matched document pairs.")
        return
    print("\nLargest raw score gaps, one page per document, up to three documents in this shard.\n")
    print("| Document | Page | Backend | Raw score (%) | Render PNG (px, SHA-256) | Reference PNG (px, SHA-256) |")
    print("|---|---:|---|---:|---|---|")
    for _, key, page, native, wasm in pages:
        for backend, score in (("native", native), ("wasm", wasm)):
            try:
                evidence = measured["artifacts"][backend + "/" + key]
                rendered, reference = page_inputs(work / "private", backend, key, page, score, evidence)
            except (OSError, ValueError, KeyError, TypeError):
                rendered = reference = "unavailable"
            print(f"| `{key}` | {page} | {backend} | {score} | `{rendered}` | `{reference}` |")


if __name__ == "__main__":
    report(Path(sys.argv[1]))
