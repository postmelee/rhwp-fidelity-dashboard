"""Measure a bounded sample of pinned Track shards with a single transferred build."""
import argparse
import json
import os
from pathlib import Path

import adapter
from build_handoff_canary import identity, install, observation, produce
from core import BACKENDS, HASH, SHA, canonical, digest, exact, integer, match, read_json, write_json
from indexed_print import read_snapshots, snapshot_sha, validate_snapshot
from receipt_archive import validate_stage
from receipt_cohort import contract
from track_cohort import tracked_config
from track_shards import prepare, verify


def sample(plan):
    pilot = [r for r in plan["shards"] if r["stage"] == "pilot"]
    short = [r for r in plan["shards"] if r["stage"] == "expanded" and r["reference_pages"] == 1]
    if len(pilot) != 1 or pilot[0]["reference_pages"] > 2 or len(short) < 2:
        raise ValueError("Trial requires the fixed pilot and two one-page expanded shards")
    return {f"{r['stage']}-{r['index']}": r for r in [*pilot, *short[:2]]}


def scope(inputs):
    intake = validate_snapshot(read_json(inputs / "intake.json"), tracked_config()["corpus_sha"])
    config = tracked_config(intake)
    config.update(engine_sha=match(SHA, os.environ["ENGINE_SHA"]), tag=os.environ["TRACK_TAG"])
    plan, manifests = prepare(config, snapshot_sha(intake), ["pilot", "expanded"], int(os.environ["PLAN_ATTEMPT"]), budget=1)
    return config, plan, manifests


def checked_workers(config, plan, manifests, records, build_sha, build_receipt):
    slots = sample(plan)
    results = {}
    for record in records:
        exact(record, "slot parent_sha256 manifest_sha256 receipt_sha256 runner_environment_sha256 numeric")
        slot = record["slot"]
        if slot not in slots or slot in results:
            raise ValueError("Duplicate or unscheduled shard")
        part = slots[slot]
        if (record["parent_sha256"] != digest(canonical(plan)) or record["manifest_sha256"] != part["manifest_sha256"]
                or record["receipt_sha256"] != match(HASH, build_receipt)):
            raise ValueError("Shard belongs to a different plan, document scope or build receipt")
        numeric = record["numeric"]
        attempt = integer(numeric["attempt"], int(os.environ["GITHUB_RUN_ATTEMPT"]))
        if attempt < plan["attempt"]:
            raise ValueError("Shard predates the plan")
        docs = manifests[part["stage"], part["index"]]["documents"]
        validate_stage(numeric, docs, part["stage"], identity(config, attempt))
        if (numeric["measurement"]["build_sha256"] != match(HASH, build_sha)
                or any(numeric["measurement"]["backends"][b]["status"] != "complete" for b in BACKENDS)):
            raise ValueError("Incomplete shard or different executable")
        for backend in numeric["measurement"]["backends"].values():
            if {r["id"] for r in backend["documents"] if r["status"] == "complete"} != set(part["documents"]):
                raise ValueError("Shard lacks complete scheduled documents")
        match(HASH, record["runner_environment_sha256"])
        results[slot] = record
    if results.keys() != slots.keys():
        raise ValueError("Missing trial shards")
    return results


def assemble(config, plan, manifests, records, build_sha, build_receipt):
    results = checked_workers(config, plan, manifests, records, build_sha, build_receipt)
    if len({r["runner_environment_sha256"] for r in results.values()}) != 1:
        raise ValueError("Different worker environments require separate observations")
    slots = sample(plan)
    return {"schema_version": 1, "kind": "bounded-track-trial", "parent_plan_sha256": digest(canonical(plan)),
            "target_documents": sum(len(r["documents"]) for r in plan["shards"]),
            "trial_documents": sum(len(r["documents"]) for r in slots.values()), "results": results}


def assemble_trial(config, plan, manifests, records, build_sha, build_receipt, remeasure):
    original = checked_workers(config, plan, manifests, records, build_sha, build_receipt)
    groups = {}
    for slot, row in original.items():
        groups.setdefault(row["runner_environment_sha256"], []).append(slot)
    results = dict(original)
    replaced = {}
    if len(groups) > 1:
        # The trial bounds the replay to three documents and four pages. Never transfer a score across runtimes.
        local = logged_runtime()
        for slot, row in original.items():
            if row["runner_environment_sha256"] != local:
                fresh = remeasure(slot)
                if fresh["slot"] != slot or fresh["runner_environment_sha256"] != local:
                    raise ValueError("Replay did not measure the selected shard in the collector runtime")
                replaced[slot] = row
                results[slot] = fresh
    report = assemble(config, plan, manifests, results.values(), build_sha, build_receipt)
    report.update(schema_version=2, original_environment_slots=groups, replaced_observations=replaced)
    return report


def logged_runtime():
    components = adapter.inventory_components()
    sha = digest(canonical(components))
    public = {key: value for key, value in components.items() if key != "installed_font_hashes"}
    public["installed_font_hashes"] = digest(canonical(components["installed_font_hashes"]))
    print("Worker inventory " + json.dumps({"sha256": sha, "components": public}, sort_keys=True), flush=True)
    return sha


def worker(config, plan, manifests, slot, repo, bundle, work):
    part = sample(plan)[slot]
    selected = manifests[part["stage"], part["index"]]
    pilot = contract(config)[1][:1]
    build = install(repo, bundle, pilot, config, os.environ["RECEIPT_SHA256"], int(os.environ["PRODUCER_ATTEMPT"]))
    runner_env = logged_runtime()
    corpus = work / "corpus"
    write_json(corpus / "manifest.json", selected)
    adapter.materialize(corpus, selected["documents"])
    from indexed_print import layout_source
    import pypdfium2
    by_id = {row["id"]: row for row in config["documents"]}
    for doc in selected["documents"]:
        source = by_id[doc["id"]]
        if source.get("reference_archive", "").startswith(("indexed-", "linked-print-", "preserved-input-print-v1")):
            if layout_source((corpus / doc["document"]["path"]).read_bytes(), source) != doc["compat"]:
                raise ValueError("Print layout lane differs from held input")
        with pypdfium2.PdfDocument(str(corpus / doc["golden"]["path"])) as reference:
            if len(reference) != doc["pages"]:
                raise ValueError("Independent PDF page count mismatch")
    result = adapter.run(repo, corpus, work / "result.json", config["engine_sha"],
                         prepared_build=build["build_sha256"], require_prepared=True)
    artifacts = {}
    for b in BACKENDS:
        for row in result["backends"][b]["documents"]:
            if row["scores"]:
                artifacts[b + "/" + row["id"]] = adapter.document_evidence(work / "private", b, row["id"])[0]
    measured = {"stage": part["stage"], **identity(config, int(os.environ["GITHUB_RUN_ATTEMPT"])),
                "measurement": result, "artifacts": artifacts}
    validate_stage(measured, selected["documents"], part["stage"], identity(config, measured["attempt"]))
    if any(result["backends"][b]["status"] != "complete" for b in BACKENDS):
        raise ValueError("Incomplete worker coverage")
    if part["stage"] == "pilot":
        repeated = observation(result, pilot, lambda b: artifacts[b + "/" + pilot[0]["id"]])
        if repeated != build["paired"]:
            raise ValueError("Pilot differs from producer clean execution")
    write_json(work / "worker.json", {"slot": slot, "parent_sha256": digest(canonical(plan)),
               "manifest_sha256": part["manifest_sha256"], "receipt_sha256": os.environ["RECEIPT_SHA256"],
               "runner_environment_sha256": runner_env, "numeric": measured})


def output(key, value):
    with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
        print(f"{key}={value}", file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "build", "worker", "inspect", "assemble", "runtime"])
    args = parser.parse_args()
    if args.action == "runtime":
        logged_runtime()
        return
    inputs = Path("track-input")
    if args.action == "plan":
        intake = read_snapshots(Path("ledger/receipt-intake"), tracked_config()["corpus_sha"])
        write_json(inputs / "intake.json", intake)
    config, plan, manifests = scope(inputs)
    if args.action == "plan":
        write_json(inputs / "plan.json", plan)
        slots = list(sample(plan))
        output("matrix", json.dumps(slots))
        output("last_slot", slots[-1])
        output("sha256", digest(canonical(plan)))
        return
    verify(read_json(inputs / "plan.json"), os.environ["PLAN_SHA256"], plan)
    repo, work, bundle = (Path(s).resolve() for s in ("upstream", "work", "transfer"))
    if args.action == "build":
        produce(repo, work, bundle, config, contract(config)[1][:1])
        output("build_sha256", read_json(bundle / "receipt.json")["build_sha256"])
    elif args.action == "worker":
        worker(config, plan, manifests, os.environ["SLOT"], repo, bundle, work)
    else:
        records = [read_json(p) for p in Path("shards").glob("*/worker.json")]
        build_sha = os.environ["BUILD_SHA256"]
        receipt = os.environ["RECEIPT_SHA256"]
        if args.action == "inspect":
            observed = checked_workers(config, plan, manifests, records, build_sha, receipt)
            mixed = len({row["runner_environment_sha256"] for row in observed.values()}) > 1
            output("mixed", str(mixed).lower())
            return

        def remeasure(slot):
            location = work / "replay" / slot
            worker(config, plan, manifests, slot, repo, bundle, location)
            return read_json(location / "worker.json")

        report = assemble_trial(config, plan, manifests, records, build_sha, receipt, remeasure)
        write_json(work / "trial.json", report)
        print(f"{report['trial_documents']} measured trial documents of {report['target_documents']} planned Track sources")


if __name__ == "__main__":
    main()
