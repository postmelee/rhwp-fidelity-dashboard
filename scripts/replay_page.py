"""Rerender one archived Hancom comparison page using a locally built rhwp checkout."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

import adapter
from cohort_shards import check_sources
from core import canonical, digest, write_json
from indexed_print import snapshot_sha, validate_snapshot
from receipt_archive import validate_archive
from receipt_cohort import contract, materialize
from track_cohort import archive_docs, tracked_config

DASHBOARD = "https://raw.githubusercontent.com/postmelee/rhwp-fidelity-dashboard"


def download(ref, path):
    with urlopen(f"{DASHBOARD}/{ref}/{path}", timeout=90) as response:
        raw = response.read(64 * 1024 * 1024 + 1)
    if len(raw) > 64 * 1024 * 1024:
        raise ValueError("Archive exceeds the supported size")
    return json.loads(raw)


def inputs(record, directory):
    producer = record["producer_sha"]
    base = download(producer, "corpus/receipt-cohort.json")
    base.update(tag=record["tag"], engine_sha=record["engine_sha"])
    if digest(canonical(base)) == record["cohort_sha256"]:
        config = base
    else:
        write_json(directory / "receipt-cohort.json", base)
        write_json(directory / "track-additions.json", download(producer, "corpus/track-additions.json"))
        intake = None
        if "intake_sha256" in record:
            sha = record["intake_sha256"]
            intake = validate_snapshot(download("data", f"receipt-intake/{sha}.json"), record["corpus_sha"])
            if snapshot_sha(intake) != sha:
                raise ValueError("Recorded Print intake digest differs")
        config = tracked_config(intake, config_path=directory / "receipt-cohort.json")
    if digest(canonical(config)) != record["cohort_sha256"] or archive_docs(config) != record["docs"]:
        raise ValueError("Archived producer configuration does not identify these documents")
    return config


def run(args):
    if not re.fullmatch(r"[1-9][0-9]{0,15}-[1-9][0-9]{0,5}", args.run):
        raise ValueError("Expected a numeric run ID and attempt")
    record = validate_archive(download("data", f"cohorts/{args.run}.json"))
    if args.run != f'{record["run_id"]}-{record["attempt"]}':
        raise ValueError("Run ID or attempt differs from the ledger")
    engine = args.engine.resolve()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=engine, text=True).strip()
    if head != record["engine_sha"]:
        raise ValueError(f'Engine checkout must be {record["engine_sha"]}')
    check_sources(engine, allow_generated=True)
    doc = next((item for item in record["docs"] if item["id"] == args.document), None)
    if doc is None or not 1 <= args.page <= doc["pages"]:
        raise ValueError("Document or reference page absent from this run")
    stage_name = "pilot" if doc == record["docs"][0] else "expanded"
    stage = record["stages"].get(stage_name)
    shards = record.get("shard_execution", {})
    shard = next((s for s in shards.get("stages", {}).get(stage_name, []) if doc["id"] in s["documents"]), None)
    if shard and shard["state"] == "observed_other_environment":
        stage = shards["other_environments"][shard["slot"]]["worker"]["numeric"]
    if not stage or (shard and shard["state"] == "missing_numeric_artifact"):
        raise ValueError("Stage or shard has no archived measurement identity")
    args.work.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="replay-", dir=args.work.resolve()))
    config = inputs(record, work)
    write_json(work / "manifest.json", download(stage["producer_sha"], "corpus/manifest.json"))
    _, docs = contract(config, font_corpus=work)
    selected = next(item for item in docs if item["id"] == args.document)
    corpus = work / "corpus"
    materialize(config, [selected], corpus)
    backend = args.backend
    build = adapter.build_identity(engine)
    products = ["target/release/rhwp"]
    if backend == "wasm":
        products.extend(["pkg/rhwp_bg.wasm", "pkg/rhwp.js"])
    product_hashes = {path: digest((engine / path).read_bytes()) for path in products}
    print(f"Rendering {doc['id']} page {args.page} with {backend} in {work}", flush=True)
    code, output, log = adapter.sweep_document(
        engine, corpus, work, backend, selected, smoke=False, page=args.page,
    )
    if code not in (0, 1):
        raise ValueError(f"Renderer exited {code}; see {log}")
    row = adapter.consume(output, selected, backend=backend, page=args.page)
    if row["status"] != "partial" or len(row["scores"]) != 1:
        raise ValueError(f"Renderer did not complete the selected reference page; see {log}")
    archived = next((item for item in stage["measurement"]["backends"][backend]["documents"]
                     if item["id"] == doc["id"]), None)
    archived_score = next((item["raw"] for item in archived["scores"]
                           if item["page"] == args.page), None) if archived else None
    result = {
        "engine_sha": head, "source_sha256": doc["source_sha256"], "pdf_sha256": doc["pdf_sha256"],
        "page": args.page, "backend": backend, "score": row["scores"][0]["raw"],
        "archived_score": archived_score, "rendered_pages": row["rendered_pages"],
        "reference_pages": row["pdf_pages"],
        "archived_build_sha256": stage["measurement"]["build_sha256"],
        "local_build_sha256": build, "local_products_sha256": product_hashes, "output": str(output),
    }
    write_json(work / "replay.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--document", required=True)
    parser.add_argument("--page", type=int, required=True)
    parser.add_argument("--backend", choices=("native", "wasm"), required=True)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    try:
        run(parser.parse_args())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Page replay failed: {error}\n")

