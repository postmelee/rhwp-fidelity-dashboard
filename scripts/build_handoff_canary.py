"""Exercise one paired Print document on two independent runners with the same build."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

import adapter
from core import BACKENDS, HASH, canonical, digest, match, read_json, safe_file, safe_path, validate_measurement, write_json
from receipt_cohort import contract, measure, stage_identity, verify_receipt

PRODUCTS = {"native": "target/release/rhwp", "wasm": "pkg/rhwp_bg.wasm", "javascript": "pkg/rhwp.js"}


def file_sha(path):
    import hashlib
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def observation(measurement, documents, get_evidence):
    validate_measurement(measurement, documents)
    observed = {}
    for backend in BACKENDS:
        result = measurement["backends"][backend]
        if result["status"] != "complete" or len(result["documents"]) != 1:
            raise ValueError("Build canary requires one fully measured document per backend")
        row = result["documents"][0]
        if row["status"] != "complete" or row["pdf_pages"] != row["rendered_pages"]:
            raise ValueError("Build canary has incomplete or mismatched pages")
        observed[backend] = {"document": row, "tsv_sha256": match(HASH, get_evidence(backend)["tsv_sha256"])}
    return observed


def identity(config, plan_attempt):
    value = stage_identity(config)
    value["attempt"] = plan_attempt
    return value


def produce(repo, work, bundle, config, docs):
    measure(repo, work, "pilot", config)
    pilot = read_json(work / "numeric/pilot.json")
    original = pilot["measurement"]
    record = {"schema_version": 1, "source": stage_identity(config),
              "manifest_sha256": digest(canonical(docs)), "build_sha256": original["build_sha256"],
              "producer_environment_sha256": original["environment_sha256"],
              "paired": observation(original, docs, lambda b: pilot["artifacts"][b + "/" + docs[0]["id"]]),
              "products": {}}
    if not record["build_sha256"] or adapter.build_identity(repo) != record["build_sha256"]:
        raise ValueError("Producer outputs differ from its measured build")
    bundle.mkdir(parents=True)
    for name, relative in PRODUCTS.items():
        shutil.copyfile(safe_file(repo, relative), bundle / name)
        record["products"][name] = file_sha(bundle / name)
    write_json(bundle / "receipt.json", record)
    with open(os.environ["GITHUB_OUTPUT"], "a") as outputs:
        print("receipt=" + digest(canonical(record)), file=outputs)
        print("attempt=" + str(record["source"]["attempt"]), file=outputs)


def install(repo, bundle, docs, config, trusted, attempt):
    record = read_json(bundle / "receipt.json")
    if (digest(canonical(record)) != match(HASH, trusted)
            or record["schema_version"] != 1 or record["source"] != identity(config, attempt)
            or record["manifest_sha256"] != digest(canonical(docs)) or set(record["products"]) != set(PRODUCTS)):
        raise ValueError("Build receipt differs from the selected producer or document")
    files = {name: safe_file(bundle, name) for name in PRODUCTS}
    if any(file_sha(path) != record["products"][name] for name, path in files.items()):
        raise ValueError("Transferred engine files differ from the measured build")
    for name, relative in PRODUCTS.items():
        dest = safe_path(repo, relative)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(files[name], dest)
    (repo / PRODUCTS["native"]).chmod(0o755)
    # build_identity also covers Cargo.lock and the Studio npm lockfile in this checkout.
    if adapter.build_identity(repo) != record["build_sha256"]:
        raise ValueError("Consumer checkout and installed build differ from the producer")
    return record


def consume(repo, work, bundle, config, docs):
    record = install(repo, bundle, docs, config, os.environ["RECEIPT_SHA256"], int(os.environ["PRODUCER_ATTEMPT"]))
    verify_receipt(config)
    corpus = work / "corpus"
    write_json(corpus / "manifest.json", {"schema_version": 1, "documents": docs})
    result = adapter.run(repo, corpus, work / "result.json", config["engine_sha"],
                         prepared_build=record["build_sha256"], require_prepared=True)
    observed = observation(result, docs, lambda b: adapter.document_evidence(work / "private", b, docs[0]["id"])[0])
    if result["build_sha256"] != record["build_sha256"] or observed != record["paired"]:
        raise ValueError("Consumer observed different build, pages, scores or Visual Sweep TSV")
    report = {"budget": {"documents": 1, "reference_pages": docs[0]["pages"]}, "source": record["source"],
              "consumer_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]), "receipt_sha256": os.environ["RECEIPT_SHA256"],
              "build_sha256": result["build_sha256"], "producer_environment_sha256": record["producer_environment_sha256"],
              "consumer_environment_sha256": result["environment_sha256"], "paired": observed}
    write_json(work / "canary.json", report)
    print("Matched per-page observations and upstream TSV bytes for both backends in a fresh runner.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("produce", "consume"))
    parser.add_argument("repo", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    repo = args.repo.resolve()
    config, docs = contract()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    if sha != config["engine_sha"]:
        raise ValueError("Build canary needs the exact pinned receipt-cohort engine")
    action = produce if args.action == "produce" else consume
    action(repo, args.work.resolve(), args.bundle.resolve(), config, docs[:1])


if __name__ == "__main__":
    main()
