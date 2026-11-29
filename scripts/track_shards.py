"""Plan exact document manifests for independent Track measurement workers."""
import argparse
import os
from pathlib import Path

from cohort_checkpoint_index import DEFAULT_PAGE_BUDGET
from cohort_shards import partitions
from core import BACKENDS, HASH, SHA, canonical, digest, integer, match, read_json, write_json
from indexed_print import snapshot_sha, validate_snapshot
from receipt_archive import STAGES
from receipt_cohort import contract, stage_identity
from track_cohort import tracked_config


def prepare(config, intake_sha, stages, attempt, budget=DEFAULT_PAGE_BUDGET):
    if stages != [stage for stage in STAGES if stage in stages] or integer(attempt) < 1 or integer(budget) < 1:
        raise ValueError("Invalid Track shard plan scope")
    _, documents = contract(config)
    if len({doc["id"] for doc in documents}) != len(documents):
        raise ValueError("Duplicate document across Track stages")
    if not documents or any(integer(doc["pages"]) == 0 for doc in documents):
        raise ValueError("Expected a nonempty Track cohort with positive reference page counts")
    identity = stage_identity(config)
    identity["attempt"] = attempt  # A rerun of a consumer still reads the original planning attempt.
    plan = {"schema_version": 1, **identity, "tag": config["tag"], "corpus_sha": config["corpus_sha"],
            "intake_sha256": match(HASH, intake_sha), "backends": list(BACKENDS),
            "page_budget": budget, "scheduled_stages": stages, "shards": []}
    manifests = {}
    for stage, eligible in (("pilot", documents[:1]), ("expanded", documents[1:])):
        if stage not in stages:
            continue
        for number, group in enumerate(partitions(eligible, budget)):
            manifest = {"schema_version": 1, "documents": group}
            plan["shards"].append({"stage": stage, "index": number, "documents": [d["id"] for d in group],
                                   "reference_pages": sum(d["pages"] for d in group),
                                   "manifest_sha256": digest(canonical(manifest))})
            manifests[stage, number] = manifest
    return plan, manifests


def verify(saved, trusted_sha, expected):
    if digest(canonical(saved)) != match(HASH, trusted_sha) or digest(canonical(expected)) != trusted_sha:
        raise ValueError("Track shard plan differs from its producer or expected scope")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "verify"))
    parser.add_argument("intake", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--shard", type=int, help="Extract this zero-based shard of the named stage")
    parser.add_argument("--output", type=Path, help="Write the verified corpus manifest here")
    args = parser.parse_args()
    extraction = (args.stage, args.shard, args.output)
    if any(v is not None for v in extraction) and (args.action != "verify" or None in extraction):
        parser.error("use --stage, --shard and --output together when verifying")
    base = tracked_config()
    intake = validate_snapshot(read_json(args.intake), base["corpus_sha"])
    intake_sha = snapshot_sha(intake)
    if intake_sha != os.environ["INTAKE_SHA256"]:
        raise ValueError("Track receipt snapshot does not match the planning job")
    config = tracked_config(intake)
    config.update(engine_sha=match(SHA, os.environ["ENGINE_SHA"]), tag=os.environ["TRACK_TAG"])
    stages = []
    for stage in STAGES:
        scheduled = os.environ["MEASURE_" + stage.upper()]
        if scheduled not in ("true", "false"):
            raise ValueError("Invalid Track stage selection")
        if scheduled == "true":
            stages.append(stage)
    plan, manifests = prepare(config, intake_sha, stages, int(os.environ["PLAN_ATTEMPT"]))
    if args.action == "plan":
        write_json(args.plan, plan)
        with open(os.environ["GITHUB_OUTPUT"], "a") as outputs:
            print("sha256=" + digest(canonical(plan)), file=outputs)
    else:
        verify(read_json(args.plan), os.environ["SHARD_PLAN_SHA256"], plan)
        if args.shard is not None:
            if (args.stage, args.shard) not in manifests:
                parser.error("shard is outside the scheduled scope")
            write_json(args.output, manifests[args.stage, args.shard])
    print(f"{len(manifests)} planned Track shards, "
          f"{sum(len(m['documents']) for m in manifests.values())} scheduled documents")


if __name__ == "__main__":
    main()
