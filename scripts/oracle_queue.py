"""Classify the complete pinned inventory against upstream resolver and Print audits."""
import argparse
import csv
from functools import lru_cache
from bisect import bisect_left
from collections import Counter, defaultdict
import hashlib
import json
import posixpath
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile

from corpus_inventory import classify, ORACLE, RECEIPT, REV, inventory
from core import write_json


def additional_receipts(repo, audit):
    paths = subprocess.check_output(["git", "-C", repo, "ls-tree", "-rz", "--name-only", REV]).split(b"\0")
    bundles, extra = [], set()
    for raw in sorted(paths):
        if not raw.lower().endswith(b".json") or b"receipt" not in raw.rsplit(b"/", 1)[-1].lower():
            continue
        name = raw.decode()
        if name == RECEIPT:
            continue
        path = repo / name
        if path.is_symlink() or path.stat().st_size > 4_000_000:
            continue
        data = path.read_bytes()
        try:
            doc = json.loads(data)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("cases"), list):
            bundles.append({"path": name, "status": "different_schema"})
            continue
        try:
            checked = audit(repo, {"pairs": [], "unmatched": []}, doc)
        except ValueError:
            bundles.append({"path": name, "status": "unsupported_receipt"})
            continue
        for pair in checked["pairs"]:
            if pair["status"] == "verified":
                extra.add((pair["sample"], pair["pdf"]))
        bundles.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(), "counts": checked["statusCounts"]})
    return bundles, extra


def worklist(repo, rows, pairs, additional):
    """Attach the pinned bytes and upstream candidate paths to every review task."""
    def file_digest(path):
        # Git blob identity is shared by byte-identical paths.
        with (repo / path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    by_path = defaultdict(set)
    for source, pdf in additional:
        by_path[source].add(pdf)
    source_hashes = {}
    tasks = []
    for row in rows:
        path = row["path"]
        blob = row["blob"]
        if blob not in source_hashes:
            source_hashes[blob] = file_digest(path)
        candidates = {p["pdf"]: p["status"] for p in pairs[path]}
        for pdf in by_path[path]:
            if candidates.get(pdf) in {"mismatch", "unavailable"}:
                raise ValueError("Conflicting Print evidence for " + path)
            candidates[pdf] = "verified"
        tasks.append({"path": path, "source_blob": blob, "source_sha256": source_hashes[blob],
                      "oracle_state": "verified" if "verified" in candidates.values() else row["oracle_state"],
                      "visual_deferrals": row["visual_deferrals"],
                      "pdf_candidates": [{"path": pdf, "audit_status": status}
                                         for pdf, status in sorted(candidates.items())]})
    return {"revision": REV, "paths": len(tasks), "unique_blobs": len(source_hashes),
            "states": dict(Counter(task["oracle_state"] for task in tasks)), "tasks": tasks}


def add_print_table_leads(repo, report, table_paths, pdf_paths):
    """Keep archived job rows attached to matching bytes for later Print review."""
    by_digest = defaultdict(list)
    for task in report["tasks"]:
        by_digest[task["source_sha256"]].append(task)

    @lru_cache(maxsize=None)
    def pdf_identity(relative):
        path = repo / relative
        with path.open("rb") as stream:
            return str(path.stat().st_size), hashlib.file_digest(stream, "sha256").hexdigest()

    fields = {"input", "input_sha256", "input_integrity", "pdf", "pdf_sha256", "bytes",
              "pages", "job_id", "job_status", "print_method", "engine"}
    for table in sorted(table_paths):
        with (repo / table).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if not fields.issubset(reader.fieldnames or []):
                continue
            for row in reader:
                targets = by_digest.get(row["input_sha256"])
                if (not targets or row["input_integrity"] != "matched" or row["job_status"] != "succeeded"
                        or row["print_method"] != "0" or not row["job_id"] or not row["pdf"]):
                    continue
                # Only read regular PDFs known to the pinned tree.
                relative = PurePosixPath(row["pdf"])
                if relative.is_absolute() or ".." in relative.parts:
                    continue
                pdf = str(PurePosixPath(table).parent / relative)
                if pdf not in pdf_paths or pdf_identity(pdf) != (row["bytes"], row["pdf_sha256"]):
                    continue
                for task in targets:
                    task.setdefault("print_table_leads", []).append({
                        "table": table, "input": row["input"], "exact_path": row["input"] == task["path"],
                        "pdf": pdf, "pdf_sha256": row["pdf_sha256"], "job_id": row["job_id"],
                        "recorded_pages": row["pages"], "engine": row["engine"],
                    })


PAIRED_TABLES = {
    "mydocs/pr/assets/issue7375/final-20261108/incoming-inputs.tsv",
    "mydocs/pr/assets/s21_20261027/main-condition-index.tsv",
    "tests/fixtures/verified_exam_source_pages.tsv",
    "mydocs/pr/assets/issue7642/final_sweep_20261019/summary.tsv",
}


def add_paired_file_leads(repo, report, tables, pdf_paths):
    """Index exact held pairs from upstream page fixtures and whole-document sweeps."""
    tasks = {task["path"]: task for task in report["tasks"]}
    matches = defaultdict(lambda: defaultdict(set))
    relocated = defaultdict(set)

    @lru_cache(maxsize=None)
    def pdf_sha256(path):
        with (repo / path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    for table in sorted(tables):
        with (repo / table).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                pages = row.get("reference_pages", row.get("pages", ""))
                task = tasks.get(row["input"])
                pdf = row["pdf"]
                if (task is None or task["source_sha256"] != row["input_sha256"] or pdf not in pdf_paths
                        or pdf_sha256(pdf) != row["pdf_sha256"]
                        or not pages.isascii() or not pages.isdecimal() or int(pages) < 1):
                    continue
                identity = (pdf, row["pdf_sha256"], int(pages))
                matches[task["path"]][identity].add(table)
                if row.get("executed_input", row["input"]) != row["input"] or row.get("executed_pdf", pdf) != pdf:
                    relocated[(task["path"], identity)].add(table)
    for path, references in matches.items():
        tasks[path]["paired_file_leads"] = [
            {"pdf": pdf, "pdf_sha256": sha, "recorded_pages": pages, "tables": sorted(evidence),
             "relocated_execution_tables": sorted(relocated.get((path, (pdf, sha, pages)), set()))}
            for (pdf, sha, pages), evidence in sorted(references.items())
        ]


REPRODUCTION_DIR = PurePosixPath("mydocs/pr/assets/planet6897_20261103")


def add_reproduction_leads(repo, report, pdf_paths):
    """Join explicit source/PDF links to the companion per-file integrity table."""
    guide = REPRODUCTION_DIR / "visual-reproduction.md"
    hashes = REPRODUCTION_DIR / "input-integrity.tsv"
    with (repo / hashes).open(encoding="utf-8", newline="") as stream:
        records = defaultdict(list)
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["HEAD_content"] == "일치":
                records[row["path"]].append(row)

    tasks = {task["path"]: task for task in report["tasks"]}

    def entry(path, pr, role):
        rows = [row for row in records[path] if role in row["roles"].split(",")
                and pr in row["prs"].split(",")]
        return rows[0] if len(rows) == 1 else None

    @lru_cache(maxsize=None)
    def pdf_digest(path):
        with (repo / path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    for line in (repo / guide).read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != 7 or not re.fullmatch(r"PR #[0-9]+", cells[1]):
            continue
        links = [re.fullmatch(r"\[[^\]]+\]\(<([^>]+)>\)", cell) for cell in cells[2:4]]
        if not all(links):
            continue
        source, pdf = [posixpath.normpath(posixpath.join(str(REPRODUCTION_DIR), link[1])) for link in links]
        if source not in tasks or pdf not in pdf_paths:
            continue
        pr = cells[1][4:]
        original, reference = entry(source, pr, "input"), entry(pdf, pr, "pdf")
        if (not original or not reference or tasks[source]["source_sha256"] != original["sha256"]
                or pdf_digest(pdf) != reference["sha256"]):
            continue
        lead = {"pdf": pdf, "pdf_sha256": reference["sha256"], "pr": int(pr),
                "guide": str(guide), "integrity": str(hashes)}
        leads = tasks[source].setdefault("reproduction_leads", [])
        if lead not in leads:
            leads.append(lead)


def add_pr7200_reference_leads(repo, report, pdf_paths):
    """Read the final input/PDF digest tables, including the relocated width sources."""
    sample_dir = PurePosixPath("samples/stored-nested-content-flow")
    fixture_dir = PurePosixPath("tests/fixtures/pr7200_hancom_recomposed")
    tasks = {task["path"]: task for task in report["tasks"]}
    row_pattern = re.compile(
        r"\| `([^/`]+\.hwpx?)` / `([^/`]+\.pdf)` \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|"
    )
    for guide in (sample_dir / "README.md", fixture_dir / "README.md"):
        for line in (repo / guide).read_text(encoding="utf-8").splitlines():
            row = row_pattern.fullmatch(line.strip())
            if not row:
                continue
            name, pdf_name, source_hash, pdf_hash = row.groups()
            # The fixture guide identifies the width sources at their restored samples paths.
            root = sample_dir if guide.parent == fixture_dir and name.startswith("width-") else guide.parent
            task = tasks.get(str(root / name))
            pdf = str(PurePosixPath("pdf/pr7200") / pdf_name)
            if task is None or task["source_sha256"] != source_hash or pdf not in pdf_paths:
                continue
            with (repo / pdf).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != pdf_hash:
                    continue
            lead = {"pdf": pdf, "pdf_sha256": pdf_hash, "pr": 7200,
                    "guide": str(guide), "integrity": str(guide)}
            leads = task.setdefault("reproduction_leads", [])
            if lead not in leads:
                leads.append(lead)


def add_linked_print_tables(repo, report, guides, pdf_paths):
    """Find source/PDF digests on a single row of the pinned sample guides."""
    tasks = {task["path"]: task for task in report["tasks"]}
    header = ["대상", "원문", "Print PDF", "원문 SHA-256", "PDF SHA-256"]
    link = r"\[[^\]]+\]\(([^()]+)\)"
    digest = r"`([a-f0-9]{64})`"
    row_pattern = re.compile(r"\|[^|]+\|\s*" + r"\s*\|\s*".join([link, link, digest, digest]) + r"\s*\|")

    for guide in sorted(guides):
        in_table = False
        for line in (repo / guide).read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("|"):
                in_table = False
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if cells == header:
                in_table = True
                continue
            if not in_table or all(re.fullmatch("[-:]+", cell) for cell in cells):
                continue
            row = row_pattern.fullmatch(line)
            if not row:
                continue
            source, pdf, source_sha, pdf_sha = row.groups()
            parent = posixpath.dirname(guide)
            source = posixpath.normpath(posixpath.join(parent, source))
            pdf = posixpath.normpath(posixpath.join(parent, pdf))
            task = tasks.get(source)
            if task is None or task["source_sha256"] != source_sha or pdf not in pdf_paths:
                continue
            with (repo / pdf).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != pdf_sha:
                    continue
            lead = {"pdf": pdf, "pdf_sha256": pdf_sha, "guide": guide, "integrity": guide}
            leads = task.setdefault("reproduction_leads", [])
            if lead not in leads:
                leads.append(lead)


def add_documented_pdf_leads(repo, report, records, pdf_paths, evidence_files):
    """Retain reviewed upstream source-to-PDF links without admitting a Print pair."""
    tasks = {task["path"]: task for task in report["tasks"]}
    for record in records:
        source, pdf = record["source"], record["pdf"]
        task = tasks.get(source)
        if task is None or task["source_sha256"] != record["source_sha256"] or pdf not in pdf_paths:
            continue
        manifest = record.get("manifest")
        if record["guide"] not in evidence_files or (manifest and manifest not in evidence_files):
            continue
        guide = PurePosixPath(record["guide"])
        raw = (repo / guide).read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["guide_sha256"]:
            continue
        note = raw.decode("utf-8")
        link = posixpath.relpath(pdf, guide.parent)
        if PurePosixPath(source).name not in note or f"]({link})" not in note:
            continue
        if manifest:
            provenance = json.loads((repo / manifest).read_bytes())["provenance"]
            if (provenance["hwp"] != {"path": source, "sha256": task["source_sha256"]}
                    or provenance["pdf"] != {"path": pdf, "sha256": record["pdf_sha256"]}):
                continue
        elif source not in note or record["pdf_sha256"] not in note:
            continue
        with (repo / pdf).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != record["pdf_sha256"]:
                continue
        lead = {"pr": record["pr"], "pdf": pdf, "pdf_sha256": record["pdf_sha256"],
                "guide": str(guide), "integrity": manifest or str(guide)}
        leads = task.setdefault("reproduction_leads", [])
        if lead not in leads:
            leads.append(lead)


def add_visual_ledger_leads(repo, report, tables, pdf_paths):
    """Keep archived PDF links for review. The ledger omits the Print input digest."""
    tasks = {row["path"]: row for row in report["tasks"]}

    @lru_cache(maxsize=None)
    def pdf_digest(path):
        with (repo / path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    matches = defaultdict(set)
    for table in sorted(tables):
        with (repo / table).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                sample, pdf = row.get("sample"), row.get("pdf")
                status = row.get("convert_status")
                if (sample in tasks and pdf in pdf_paths and status in {"ok", "mcp2020-ok"}
                        and pdf_digest(pdf) == row.get("pdf_sha256")):
                    matches[sample].add((pdf, row["pdf_sha256"], table, status))
    for sample, leads in matches.items():
        tasks[sample]["visual_ledger_leads"] = [
            {"pdf": pdf, "pdf_sha256": sha, "table": table, "convert_status": status}
            for pdf, sha, table, status in sorted(leads)
        ]


def add_pdf_review_leads(repo, report):
    """Find naming leads anywhere in the pinned tree for paths without a resolver pair."""
    from archived_input_pairs import add_input_pairs
    from archived_print_leads import (add_archive_leads, add_downloaded_pdf_leads, add_markdown_job_leads,
                                      add_visual_sweep_job_leads)
    from oracle_resolver import format_allows, nfc, parse_oracle_suffix

    names = defaultdict(list)
    entries = subprocess.check_output(["git", "-C", repo, "ls-tree", "-rz", REV]).split(b"\0")
    tables, pdfs, paired_tables, archives = [], set(), set(), []
    sources, input_tables, evidence_files = set(), [], set()
    visual_ledgers = []
    for entry in entries:
        if not entry.lower().endswith((b".pdf", b".tsv", b".json", b".hwp", b".hwpx", b".md")):
            continue
        meta, path = entry.split(b"\t", 1)
        if meta.split()[0] not in {b"100644", b"100755"}:
            continue
        relative = path.decode()
        if relative.endswith((".md", ".json")):
            evidence_files.add(relative)
        if relative.lower().endswith((".hwp", ".hwpx")):
            sources.add(relative)
            continue
        if relative.startswith("mydocs/pr/assets/") and relative.endswith("/inputs.tsv"):
            input_tables.append(relative)
            continue
        if relative.endswith(".json"):
            name = PurePosixPath(relative).name.lower()
            if relative.startswith("mydocs/pr/assets/") and name.endswith("_validation.json"):
                archives.append(relative)
            elif relative.startswith(("mydocs/pr/assets/", "pdf/")) and any(k in name for k in ("print", "provenance", "receipt", "reference")):
                archives.append(relative)
            continue
        if relative.lower().endswith("/references.tsv"):
            tables.append(relative)
            continue
        if relative.startswith("mydocs/pr/assets/") and relative.endswith("_visual_evidence_ledger.tsv"):
            visual_ledgers.append(relative)
        if relative in PAIRED_TABLES:
            paired_tables.add(relative)
        if not relative.lower().endswith(".pdf"):
            continue
        pdfs.add(relative)
        names[nfc(Path(relative).name).lower()].append(relative)
    add_print_table_leads(repo, report, tables, pdfs)
    add_paired_file_leads(repo, report, paired_tables, pdfs)
    add_archive_leads(repo, report, archives, pdfs)
    job_guides = [p for p in evidence_files if p.startswith("mydocs/pr/assets/") and p.endswith("/evidence.md")]
    add_markdown_job_leads(repo, report, job_guides, pdfs)
    sweep_guides = [p for p in evidence_files if p.startswith("mydocs/pr/archives/") and p.endswith("_visual_sweep.md")]
    add_visual_sweep_job_leads(repo, report, sweep_guides, pdfs)
    add_downloaded_pdf_leads(repo, report, evidence_files, pdfs)
    add_visual_ledger_leads(repo, report, visual_ledgers, pdfs)
    add_reproduction_leads(repo, report, pdfs)
    add_pr7200_reference_leads(repo, report, pdfs)
    index = Path(__file__).resolve().parents[1] / "corpus" / "documented-pdf-leads.json"
    add_documented_pdf_leads(repo, report, json.loads(index.read_bytes()), pdfs, evidence_files)
    guides = [p for p in evidence_files if p.startswith("samples/") and p.endswith("/README.md")]
    add_linked_print_tables(repo, report, guides, pdfs)
    add_input_pairs(repo, report, input_tables, sources, pdfs)
    ordered = sorted(names)
    for task in report["tasks"]:
        if task["oracle_state"] not in {"needs_print_review", "outside_resolver_scope"}:
            continue
        source = Path(task["path"])
        prefix = nfc(source.stem).lower()
        leads = []
        for position in range(bisect_left(ordered, prefix), len(ordered)):
            name = ordered[position]
            if not name.startswith(prefix):
                break
            info = parse_oracle_suffix(source.stem, name)
            if info and format_allows(source.suffix[1:].lower(), info["fmt"]):
                leads.extend(names[name])
        if leads:
            task["pdf_review_leads"] = sorted(leads)


def main(repo, output, worklist_output=None):
    repo = repo.resolve()
    sha = subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()
    if sha != REV or subprocess.check_output(["git", "-C", repo, "status", "--porcelain"]):
        raise ValueError("A clean, complete pinned corpus checkout is required")
    sys.path.insert(0, str(repo / ORACLE))
    from audit_print_pairs import audit
    from oracle_resolver import build_manifest
    manifest = build_manifest(repo)
    audit_result = audit(repo, manifest, json.loads((repo / RECEIPT).read_bytes()))
    with tempfile.TemporaryDirectory() as temp:
        rows, summary = inventory(repo, Path(temp))
    pairs = defaultdict(list)
    for pair in audit_result["pairs"]:
        pairs[pair["sample"]].append(pair)
    unmatched = {entry["sample"] for entry in manifest["unmatched"]}
    items = []
    for row in rows:
        found = pairs[row["path"]]
        state = classify(row, found, unmatched)
        if state != row["oracle_state"]:
            raise ValueError("Path-only resolver projection differs from complete checkout")
        items.append({"path_sha256": hashlib.sha256(row["path"].encode()).hexdigest(),
                      "source_blob": row["blob"], "visual_deferrals": row["visual_deferrals"],
                      "resolver_scope": row["resolver_scope"],
                      "state": state,
                      "pairs": dict(Counter(p["status"] for p in found))})
    if len({i["path_sha256"] for i in items}) != summary["source_paths"]:
        raise ValueError("Inventory denominator mismatch")
    bundles, verified = additional_receipts(repo, audit)
    known = {(p["sample"], p["pdf"]) for p in audit_result["pairs"] if p["status"] == "verified"}
    extra = sorted(verified - known)
    print("Additional receipt discovery:", len(bundles), "files,", len(extra), "new verified pairs")
    counts = dict(Counter(i["state"] for i in items))
    write_json(output, {"source_revision": REV, "receipt_sha256": summary["receipt_sha256"],
                        "paths": summary["source_paths"], "unique_blobs": summary["unique_blobs"],
                        "additional_receipts": bundles, "additional_verified_pairs": extra,
                        "states": counts, "rows": items})
    if worklist_output:
        report = worklist(repo, rows, pairs, extra)
        add_pdf_review_leads(repo, report)
        write_json(worklist_output, report)
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--worklist", type=Path, help="Write a path-level Print review worklist")
    args = parser.parse_args()
    main(args.repo, args.output, args.worklist)
