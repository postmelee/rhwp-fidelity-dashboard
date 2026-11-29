"""Index and reconstruct verified numeric document shards from a durable Track record."""
import argparse
from pathlib import Path

from cohort_shards import partitions
from core import BACKENDS, canonical, digest, read_json, write_json
from receipt_archive import STAGES, validate_archive

DEFAULT_PAGE_BUDGET = 128
SOURCE_FIELDS = ("run_id", "attempt", "producer_sha", "engine_sha", "cohort_sha256", "protocol")
RUN_FIELDS = (*SOURCE_FIELDS, "tag", "corpus_sha", "receipt_sha256")


def build_checkpoints(record):
    """Partition one validated durable archive without changing score or provenance data."""
    validate_archive(record)
    index = {"schema_version": 1, "page_budget": DEFAULT_PAGE_BUDGET,
             "archive_sha256": digest(canonical(record)), "target": {k: record[k] for k in RUN_FIELDS},
             "stages": {}}
    if "intake_sha256" in record:
        index["target"]["intake_sha256"] = record["intake_sha256"]
    checkpoints = {}
    for name in STAGES:
        stage = record["stages"].get(name)
        target = record["docs"][:1] if name == "pilot" else record["docs"][1:]
        stage_index = {"source": None, "shards": []}
        index["stages"][name] = stage_index
        rows = {backend: {} for backend in BACKENDS}
        artifacts = {}
        if stage is not None:
            measurement = stage["measurement"]
            stage_index["source"] = {**{k: stage[k] for k in SOURCE_FIELDS},
                                     **{k: measurement[k] for k in ("build_sha256", "environment_sha256")},
                                     "stage_sha256": digest(canonical(stage))}
            rows = {backend: {d["id"]: d for d in measurement["backends"][backend]["documents"]}
                    for backend in BACKENDS}
            artifacts = stage["artifacts"]
        for number, group in enumerate(partitions(target, DEFAULT_PAGE_BUDGET)):
            observed = {b: [rows[b][d["id"]] for d in group if d["id"] in rows[b]] for b in BACKENDS}
            measured_pages = {b: sum(len(row["scores"]) for row in observed[b]) for b in BACKENDS}
            complete = {b: sum(row["status"] == "complete" and row["pdf_pages"] == row["rendered_pages"]
                               for row in observed[b]) for b in BACKENDS}
            mismatches = {b: sum(row["pdf_pages"] is not None and row["rendered_pages"] is not None
                                  and row["pdf_pages"] != row["rendered_pages"] for row in observed[b])
                          for b in BACKENDS}
            failed = {b: sum(row["status"] == "failed" for row in observed[b]) for b in BACKENDS}
            ready = all(complete[b] == len(group) for b in BACKENDS)
            state = "complete" if ready else "partial" if any(measured_pages.values()) else (
                "failed" if any(failed.values()) else "pending")
            shard_hash = None
            if stage is not None:
                evidence = {f"{b}/{d['id']}": artifacts[f"{b}/{d['id']}"] for b in BACKENDS for d in group
                            if f"{b}/{d['id']}" in artifacts}
                checkpoint = {"schema_version": 1, "archive_sha256": index["archive_sha256"],
                              "stage": name, "shard": number, "source": stage_index["source"],
                              "documents": group, "backend_documents": observed, "artifacts": evidence}
                if record.get("schema_version") == 4 and name in record["shard_execution"]["stages"]:
                    ids = {d["id"] for d in group}
                    checkpoint["execution_shards"] = [worker for worker in record["shard_execution"]["stages"][name]
                                                      if ids.intersection(worker["documents"])]
                checkpoints[name, number] = checkpoint
                shard_hash = digest(canonical(checkpoint))
            stage_index["shards"].append({"index": number, "documents": [d["id"] for d in group],
                                          "reference_pages": sum(d["pages"] for d in group),
                                          "measured_pages": measured_pages, "complete_documents": complete,
                                          "failed_documents": failed, "page_count_mismatches": mismatches,
                                          "state": state,
                                          "checkpoint_sha256": shard_hash})
    return index, checkpoints


def extract(record, index, stage, number):
    expected, checkpoints = build_checkpoints(record)
    if index != expected:
        raise ValueError("Checkpoint index does not match the immutable archive")
    descriptor = next((row for row in expected["stages"][stage]["shards"] if row["index"] == number), None)
    if descriptor is None or descriptor["state"] != "complete":
        raise ValueError("Requested shard does not have complete paired observations")
    return checkpoints[stage, number]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--index", type=Path, help="Published index to validate before extracting a checkpoint")
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--shard", type=int)
    args = parser.parse_args()
    record = read_json(args.archive)
    if args.index is not None:
        if args.stage is None or args.shard is None or args.shard < 0:
            parser.error("extracting a shard requires --stage and a nonnegative --shard")
        value = extract(record, read_json(args.index), args.stage, args.shard)
    else:
        if args.stage is not None or args.shard is not None:
            parser.error("extracting a shard requires --index")
        value, _ = build_checkpoints(record)
    write_json(args.output, value)


if __name__ == "__main__":
    main()
