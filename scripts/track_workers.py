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
    if len(pilot) != 1 or len(short) < 2:
        raise ValueError("Trial requires the fixed pilot and two one-page expanded shards")
    return {f"{r['stage']}-{r['index']}": r for r in [*pilot, *short[:2]]}


def scope(inputs, full):
    name = "track-intake.json" if full else "intake.json"
    intake = validate_snapshot(read_json(inputs / name), tracked_config()["corpus_sha"])
    config = tracked_config(intake)
    config.update(engine_sha=match(SHA, os.environ["ENGINE_SHA"]), tag=os.environ["TRACK_TAG"])
    if full:
        # This initial rollout consumes fresh, two-stage Track plans only.
        plan, manifests = prepare(config, snapshot_sha(intake), ["pilot", "expanded"], int(os.environ["PLAN_ATTEMPT"]))
    else:
        plan, manifests = prepare(config, snapshot_sha(intake), ["pilot", "expanded"], int(os.environ["PLAN_ATTEMPT"]), budget=1)
    return config, plan, manifests


def scheduled(plan, full=False):
    if full:
        return {f"{r['stage']}-{r['index']}": r for r in plan["shards"]}
    return sample(plan)


def complete(numeric):
    return all(backend["status"] == "complete" for backend in numeric["measurement"]["backends"].values())


def assemble(config, plan, manifests, records, build_sha, build_receipt, full=False, allow_missing=False, origins=None):
    slots = scheduled(plan, full)
    attempts = {}
    for record in records:
        exact(record, "slot parent_sha256 manifest_sha256 receipt_sha256 runner_environment_sha256 numeric")
        slot = record["slot"]
        if slot not in slots:
            raise ValueError("Unscheduled shard")
        part = slots[slot]
        if (record["parent_sha256"] != digest(canonical(plan)) or record["manifest_sha256"] != part["manifest_sha256"]
                or record["receipt_sha256"] != match(HASH, build_receipt)):
            raise ValueError("Shard belongs to a different plan, document scope or build receipt")
        numeric = record["numeric"]
        attempt = integer(numeric["attempt"], int(os.environ["GITHUB_RUN_ATTEMPT"]))
        history = attempts.setdefault(slot, {})
        if attempt < plan["attempt"] or attempt in history:
            raise ValueError("Duplicate shard or attempt predating the plan")
        docs = manifests[part["stage"], part["index"]]["documents"]
        validate_stage(numeric, docs, part["stage"], identity(config, attempt))
        if numeric["measurement"]["build_sha256"] != match(HASH, build_sha):
            raise ValueError("Shard was measured with a different executable")
        match(HASH, record["runner_environment_sha256"])
        history[attempt] = record
    results = {}
    for slot, history in attempts.items():
        latest = max(history)
        if any(complete(item["numeric"]) for n, item in history.items() if n != latest):
            raise ValueError("A complete shard was executed more than once")
        results[slot] = history[latest]
    environments = {item["runner_environment_sha256"] for item in results.values()}
    if len(environments) > 1:
        raise ValueError("Different worker environments")
    if not (full and allow_missing) and (results.keys() != slots.keys() or not all(
            complete(r["numeric"]) for r in results.values())):
        raise ValueError("Missing or incomplete shards")
    if full:
        from track_worker_archive import project
        stages, sources = project(results, identity(config, int(os.environ["GITHUB_RUN_ATTEMPT"])), plan, build_sha)
        for group in sources.values():
            for source in group:
                if source["state"] == "observed":
                    source["upload"] = origins[source["slot"], source["attempt"]]
        execution = {"plan_sha256": digest(canonical(plan)), "plan_attempt": plan["attempt"], "page_budget": plan["page_budget"],
                     "receipt_sha256": build_receipt, "build_sha256": build_sha,
                     "runner_environment_sha256": next(iter(environments), None), "stages": sources}
        return {"stages": stages, "shard_execution": execution}
    return {"schema_version": 1, "kind": "bounded-track-trial", "parent_plan_sha256": digest(canonical(plan)),
            "target_documents": sum(len(r["documents"]) for r in plan["shards"]),
            "trial_documents": sum(len(r["documents"]) for r in slots.values()), "results": results}


def worker(config, plan, manifests, slot, repo, bundle, work, full=False):
    part = scheduled(plan, full)[slot]
    selected = manifests[part["stage"], part["index"]]
    pilot = contract(config)[1][:1]
    build = install(repo, bundle, pilot, config, os.environ["RECEIPT_SHA256"], int(os.environ["PRODUCER_ATTEMPT"]))
    runner_env = adapter.inventory()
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
    if result["build_sha256"] != build["build_sha256"] or result["environment_sha256"] is None:
        raise ValueError("Worker could not observe the confirmed runtime and build")
    if not full and not complete(measured):
        raise ValueError("Incomplete worker coverage")
    if part["stage"] == "pilot" and complete(measured):
        repeated = observation(result, pilot, lambda b: artifacts[b + "/" + pilot[0]["id"]])
        if repeated != build["paired"]:
            raise ValueError("Pilot differs from producer clean execution")
    write_json(work / "worker.json", {"slot": slot, "parent_sha256": digest(canonical(plan)),
               "manifest_sha256": part["manifest_sha256"], "receipt_sha256": os.environ["RECEIPT_SHA256"],
               "runner_environment_sha256": runner_env, "numeric": measured})
    output("complete", str(complete(measured)).lower())


def output(key, value):
    with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
        print(f"{key}={value}", file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "build", "worker", "assemble"])
    args = parser.parse_args()
    inputs = Path("track-input")
    full = os.environ.get("TRACK_FULL_PLAN") == "true"
    if args.action == "plan" and not full:
        intake = read_snapshots(Path("ledger/receipt-intake"), tracked_config()["corpus_sha"])
        write_json(inputs / "intake.json", intake)
    config, plan, manifests = scope(inputs, full)
    if full:
        verify(read_json(inputs / "track-shards.json"), os.environ["PLAN_SHA256"], plan)
    if args.action == "plan":
        if not full:
            write_json(inputs / "plan.json", plan)
        slots = list(scheduled(plan, full))
        if not slots or len(slots) > 256:
            raise ValueError("Selected shards exceed the Actions matrix capacity")
        output("matrix", json.dumps(slots))
        output("last_slot", slots[-1])
        output("sha256", digest(canonical(plan)))
        return
    if not full:
        verify(read_json(inputs / "plan.json"), os.environ["PLAN_SHA256"], plan)
    repo, work, bundle = (Path(s).resolve() for s in ("upstream", "work", "transfer"))
    if args.action == "build":
        produce(repo, work, bundle, config, contract(config)[1][:1])
        output("build_sha256", read_json(bundle / "receipt.json")["build_sha256"])
    elif args.action == "worker":
        worker(config, plan, manifests, os.environ["SLOT"], repo, bundle, work, full)
    else:
        origins = None
        if full:
            from track_worker_jobs import read_workers
            records, origins = read_workers(plan, os.environ["PLAN_SHA256"], scheduled(plan, True),
                                           int(os.environ["GITHUB_RUN_ATTEMPT"]))
        else:
            records = []
            for path in Path("shards").glob("*/worker.json"):
                record = read_json(path)
                expected = f"trial-shard-{os.environ['PLAN_SHA256']}-{record['slot']}-{record['numeric']['attempt']}"
                if path.parent.name != expected:
                    raise ValueError("Artifact and worker attempt disagree")
                records.append(record)
        report = assemble(config, plan, manifests, records, os.environ["BUILD_SHA256"], os.environ["RECEIPT_SHA256"],
                          full, os.environ.get("MATRIX_RESULT") in ("failure", "cancelled"), origins)
        if full:
            for stage, value in report["stages"].items():
                write_json(work / "numeric" / (stage + ".json"), value)
            write_json(work / "numeric/shard-execution.json", report["shard_execution"])
            return
        write_json(work / "trial.json", report)
        print(f"{report['trial_documents']} measured trial documents of {report['target_documents']} planned Track sources")


if __name__ == "__main__":
    main()
