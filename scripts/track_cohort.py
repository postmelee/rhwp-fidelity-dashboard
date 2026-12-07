"""Select one upstream revision and archive only this run's observed results."""
import argparse
import os
from pathlib import Path

from core import HASH, KEY, PROTOCOL, SHA, canonical, digest, match, read_json, write_json
from indexed_print import admit, pinned_blob_lookup, read_snapshots, receipt_identity, snapshot, snapshot_sha, validate_snapshot
from registered_print_queue import fetch
from pipeline import api, ledger_repository, resolve_ref, stable_releases
from pdf_export_provenance import pdf_export_origin
from receipt_archive import STAGES, persist_records, validate_archive
from receipt_cohort import CONFIG, contract, measure
from track_checkpoint import recover
from stable_preflight import CONTRACT, READ_ERRORS, StablePreflight, error_status, reports, validate as validate_preflight


def measurement_complete(record):
    stages = record["stages"]
    if stages.keys() != set(STAGES):
        return False

    execution = record.get("shard_execution")
    for name, stage in stages.items():
        if execution is None or name not in execution["stages"]:
            if any(row["status"] != "complete" for row in stage["measurement"]["backends"].values()):
                return False
            continue

        # validate_archive has already checked the planned membership and each worker receipt.
        for source in execution["stages"][name]:
            state = source["state"]
            if state == "observed":
                backends = source["backends"]
            elif state == "observed_other_environment":
                worker = execution["other_environments"][source["slot"]]["worker"]
                backends = worker["numeric"]["measurement"]["backends"]
            else:
                return False
            if any(row["status"] != "complete" for row in backends.values()):
                return False
    return True


def select(previous, candidates, config, retry_devel=False, preflight=None):
    attempts = {}
    for record in previous:
        key = (record["tag"], record["engine_sha"], record["cohort_sha256"])
        attempts.setdefault(key, []).append(record)
    retry = None
    for name, sha in candidates:
        match(KEY, name.replace(".", "-"))
        target = dict(config, tag=name, engine_sha=match(SHA, sha))
        records = attempts.get((name, sha, digest(canonical(target))), [])
        if any(measurement_complete(record) for record in records) or (
                name == "devel" and records and not retry_devel):
            continue
        if preflight is not None and not preflight.allows(name, sha):
            continue
        if not records:
            return name, sha
        if len(records) < 3 and retry is None:
            retry = name, sha
    return retry or ("", "")


def select_stable(previous, tags, config, resolve=resolve_ref, preflight=None):
    if not tags:
        raise ValueError("No stable release")
    def candidates(names):
        for name in names:
            if preflight is not None and preflight.blocked_status:
                break
            sha = preflight.resolve(name, resolve) if preflight is not None else resolve(name)[0]
            if sha:
                yield name, sha

    # Finish the current stable release before opening the historical backlog.
    selected = select(previous, candidates(tags[-1:]), config, preflight=preflight)
    return selected if selected[0] else select(previous, candidates(tags[:-1]), config, preflight=preflight)


def archive_docs(config):
    return [{**{k: d[k] for k in ("id", "pages", "source_sha256", "pdf_sha256")},
             "path_sha256": digest(d["input"].encode())} for d in config["documents"]]


def release_sources(config, previous, locks):
    # A reviewed target lock pins independent release expectations. Missing evidence
    # leaves the stage scheduled for a fresh measurement.
    links = {}
    if config["tag"] == "devel":
        return links
    by_run = {(r["run_id"], r["attempt"]): r for r in previous}
    for stage, lock in locks.get(config["tag"], {}).items():
        if stage not in STAGES:
            raise ValueError("Unknown release stage")
        prior = by_run.get((lock["run_id"], lock["attempt"]))
        if (not prior or stage not in prior["stages"] or stage in prior.get("stage_sources", {})
                or any(prior[k] != config[k] for k in ("engine_sha", "corpus_sha", "receipt_sha256"))
                or prior["protocol"] != PROTOCOL):
            continue
        # The pilot consumes only the first document. For an append-only
        # expansion, reconstruct and verify the entire original contract.
        original = dict(config, tag=prior["tag"])
        if stage == "pilot" and len(prior["docs"]) < len(config["documents"]):
            original["documents"] = config["documents"][:len(prior["docs"])]
        if prior["docs"] != archive_docs(original) or prior["cohort_sha256"] != digest(canonical(original)):
            continue
        value = prior["stages"][stage]
        data = value["measurement"]
        docs = prior["docs"][:1] if stage == "pilot" else prior["docs"][1:]
        if any(b["status"] != "complete" or any(d["pdf_pages"] != d["rendered_pages"] for d in b["documents"])
               for b in data["backends"].values()):
            continue
        fonts = {name: evidence["font_supply_sha256"] for name, evidence in value["artifacts"].items()}
        if not fonts or not all(fonts.values()):
            continue
        scope = {"docs": docs, "backends": sorted(data["backends"]), "profile": "print", "dpi": 96,
                 "protocol": PROTOCOL, "font_supply": fonts, "engine_sha": prior["engine_sha"],
                 "producer_sha": prior["producer_sha"], "corpus_sha": prior["corpus_sha"],
                 "receipt_sha256": prior["receipt_sha256"]}
        fingerprint = digest(canonical(scope))
        if (lock["build_sha256"] != data["build_sha256"] or lock["environment_sha256"] != data["environment_sha256"]
                or lock["scope_sha256"] != fingerprint or lock["stage_sha256"] != digest(canonical(value))):
            continue
        links[stage] = (value, {**{k: prior[k] for k in ("run_id", "attempt", "tag", "producer_sha", "cohort_sha256")},
                                "stage_sha256": lock["stage_sha256"], "scope_sha256": fingerprint})
    return links


def target_locks():
    path = CONFIG.with_name("release-stage-locks.json")
    return read_json(path) if path.is_file() else {}


def tracked_config(intake=None, *, config_path=None):
    path = config_path or CONFIG
    config = read_json(path)
    extra = read_json(path.with_name("track-additions.json"))
    if extra["corpus_sha"] != config["corpus_sha"]:
        raise ValueError("Registered Print inputs belong to a different corpus tree")
    config["registry"] = extra["registry"]
    config["documents"].extend(extra["documents"])
    for group in extra.get("document_groups", []):
        conditions = group["conditions"]
        for row in group["documents"]:
            if conditions.keys() & row.keys():
                raise ValueError("Grouped Print document redefines shared conditions")
            config["documents"].append({**conditions, **row})
    config["documents"] = [doc for doc in config["documents"]
                           if not pdf_export_origin(digest(doc["input"].encode()), doc["source_sha256"], doc["pdf_sha256"])]
    if intake:
        known = {doc["input"]: doc for doc in config["documents"]}
        for doc in validate_snapshot(intake, config["corpus_sha"])["documents"]:
            if pdf_export_origin(digest(doc["input"].encode()), doc["source_sha256"], doc["pdf_sha256"]):
                continue
            prior = known.get(doc["input"])
            if prior is None:
                config["documents"].append(doc)
            elif receipt_identity(prior) != receipt_identity(doc):
                raise ValueError("Tracked Print reference conflicts with a durable indexed receipt")
    for key in ("id", "input"):
        if len({d[key] for d in config["documents"]}) != len(config["documents"]):
            raise ValueError("Duplicate tracked document " + key)
    return config


def intake_for_run(corpus):
    expected = os.environ.get("INTAKE_SHA256")
    if not expected:
        return snapshot(corpus, [])
    result = validate_snapshot(read_json(Path("track-input") / "track-intake.json"), corpus)
    if snapshot_sha(result) != match(HASH, expected):
        raise ValueError("Track receipt snapshot does not match the plan")
    return result


def discover(config, lookup_revision, current, *, require_fresh=False):
    try:
        lookup = pinned_blob_lookup(api, config["corpus_sha"])
        novel, statuses = admit(config, lookup_revision, fetch, lookup)
    except READ_ERRORS as error:
        if require_fresh:
            raise
        print(f"Indexed Print intake deferred ({error_status(error)}); using the durable snapshot")
        return current
    print("Indexed Print admission:", dict(sorted(statuses.items())))
    return validate_snapshot(snapshot(config["corpus_sha"], [*current["documents"], *novel]),
                             config["corpus_sha"])


def plan(track):
    config = tracked_config()
    ledger = Path("ledger")
    ledger_repository(ledger)
    previous_input = read_snapshots(ledger / "receipt-intake", config["corpus_sha"])
    config = tracked_config(previous_input)
    intake = previous_input
    devel = None
    intake_only = track == "intake"
    if intake_only or os.environ.get("AUTO_PRINT_INDEX") == "1":
        try:
            devel = match(SHA, api("commits/devel")["sha"])
        except READ_ERRORS as error:
            if intake_only:
                raise
            print(f"Indexed Print lookup deferred ({error_status(error)}); using the durable snapshot")
        if devel:
            intake = discover(config, devel, previous_input, require_fresh=intake_only)
            config = tracked_config(intake)
    previous = []
    if not intake_only:
        previous = [validate_archive(read_json(p)) for p in (ledger / "cohorts").glob("*.json")]
    preflight = None
    if intake_only:
        tag, sha = "", ""
        candidates = None
    elif track == "baseline":
        resolved, _ = resolve_ref(config["tag"])
        if resolved != config["engine_sha"]:
            raise ValueError("Pinned baseline tag changed")
        candidates = [(config["tag"], resolved)]
    elif track == "devel":
        candidates = [("devel", devel or api("commits/devel")["sha"])]
    else:
        preflight = StablePreflight(api, reports(ledger / "compatibility"))
        try:
            tags = [r["tag_name"] for r in stable_releases()]
        except READ_ERRORS as error:
            raise RuntimeError("Cannot list stable releases: " + error_status(error)) from None
        tag, sha = select_stable(previous, tags, config, preflight=preflight)
        candidates = None
    if candidates is not None:
        tag, sha = select(previous, candidates, config, os.environ.get("RETRY_DEVEL") == "true")
    links = release_sources(dict(config, tag=tag, engine_sha=sha), previous, target_locks()) if sha else {}
    observed = preflight.observations if preflight else []
    if observed:
        report = {"schema_version": 1, "contract_sha256": CONTRACT, "releases": observed,
                  "run_id": int(os.environ["GITHUB_RUN_ID"]), "attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
                  "producer_sha": os.environ["GITHUB_SHA"]}
        write_json(Path("stable-compatibility.json"), validate_preflight(report))
        for item in observed:
            if item["status"] not in ("static_pass", "unsupported"):
                print(f'{item["tag"]}: compatibility check deferred ({item["status"]})')
    target_hash = digest(canonical(dict(config, tag=tag, engine_sha=sha))) if sha else None
    different_runtimes = any(record.get("cohort_sha256") == target_hash and
                             record.get("shard_execution", {}).get("other_environments") for record in previous)
    changed = intake != previous_input
    if sha or changed:
        write_json(Path("track-intake.json"), intake)
    with open(os.environ["GITHUB_OUTPUT"], "a") as dst:
        print(f"single_runner_retry={str(different_runtimes).lower()}", file=dst)
        print(f'attempt={os.environ["GITHUB_RUN_ATTEMPT"]}', file=dst)
        print(f"intake_changed={str(changed).lower()}", file=dst)
        print(f"intake_sha256={snapshot_sha(intake) if sha or changed else ''}", file=dst)
        print(f"compatibility={str(bool(observed)).lower()}", file=dst)
        for stage in STAGES:
            print(f"measure_{stage}={str(bool(sha) and stage not in links).lower()}", file=dst)
        print(f"tag={tag}\nsha={sha}", file=dst)
    print(f"{track} · {sha or 'no new target'}")


def archive(config, intake):
    docs = archive_docs(config)
    value = {"schema_version": 1, "docs": docs, "run_id": int(os.environ["GITHUB_RUN_ID"]),
             "attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]), "producer_sha": os.environ["GITHUB_SHA"],
             "protocol": PROTOCOL, "cohort_sha256": digest(canonical(config)),
             **{k: config[k] for k in ("tag", "engine_sha", "corpus_sha", "receipt_sha256")}}
    value["stages"] = {s: read_json(Path("incoming") / (s + ".json")) for s in STAGES
                       if (Path("incoming") / (s + ".json")).is_file()}
    distributed_sha = os.environ.get("DISTRIBUTED_PLAN_SHA256")
    if not distributed_sha and os.environ["MEASURE_RESULT"] in ("failure", "cancelled"):
        _, inputs = contract(config)
        value["stages"].update(recover(config, inputs, set(STAGES) - value["stages"].keys()))
    if config["tag"] in target_locks():
        folder = Path("prior-ledger")
        ledger_repository(folder)
        previous = [validate_archive(read_json(p)) for p in (folder / "cohorts").glob("*.json")]
        links = release_sources(config, previous, target_locks())
        if links:
            value["schema_version"] = 2
            value["stage_sources"] = {}
        for stage, (record, source) in links.items():
            if stage in value["stages"]:
                raise ValueError("Both observed and linked results for one stage")
            value["stages"][stage] = record
            value["stage_sources"][stage] = source
    if os.environ["MEASURE_RESULT"] in ("success", "skipped") and set(value["stages"]) != set(STAGES):
        raise ValueError("Missing successful measurement")
    if intake["documents"]:
        value.update(schema_version=3, intake_sha256=snapshot_sha(intake))
        value.setdefault("stage_sources", {})
    shard_execution = Path("incoming/shard-execution.json")
    if distributed_sha and (value["stages"] or shard_execution.exists() or os.environ["MEASURE_RESULT"] == "success"):
        from track_worker_archive import verify_plan
        metadata = read_json(shard_execution)
        plan = read_json(Path("track-input/track-shards.json"))
        verify_plan(config, intake, plan, metadata, distributed_sha, int(os.environ["PLAN_ATTEMPT"]))
        value.update(schema_version=4, intake_sha256=snapshot_sha(intake), shard_execution=metadata)
        value.setdefault("stage_sources", {})
    elif shard_execution.exists():
        raise ValueError("Unexpected distributed producer for the selected execution path")
    return validate_archive(value)


def publish():
    entries = {}
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    key = f"{run_id}-{attempt}.json"
    if os.environ.get("COMPATIBILITY") == "true":
        plan_attempt = int(os.environ["PLAN_ATTEMPT"])
        report = validate_preflight(read_json(Path("preflight") / "stable-compatibility.json"),
                                    run_id, plan_attempt, os.environ["GITHUB_SHA"])
        entries[f"compatibility/{run_id}-{plan_attempt}.json"] = report
    if os.environ["ENGINE_SHA"] or os.environ.get("INTAKE_CHANGED") == "true":
        intake = intake_for_run(tracked_config()["corpus_sha"])
        record = None
        if os.environ["ENGINE_SHA"]:
            config = tracked_config(intake)
            config.update(engine_sha=match(SHA, os.environ["ENGINE_SHA"]), tag=os.environ["TRACK_TAG"])
            record = archive(config, intake)
            entries["cohorts/" + key] = record
        if intake["documents"] or (record is not None and "intake_sha256" in record):
            entries[f"receipt-intake/{snapshot_sha(intake)}.json"] = intake
    if not entries:
        raise ValueError("No observed measurement or compatibility evidence")
    persist_records(entries, Path("ledger"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "pilot", "expanded", "expanded-checkpoint", "archive"))
    args = parser.parse_args()
    if args.command == "plan":
        plan(os.environ["TRACK"])
    elif args.command == "archive":
        publish()
    else:
        config = tracked_config(intake_for_run(tracked_config()["corpus_sha"]))
        config.update(engine_sha=match(SHA, os.environ["ENGINE_SHA"]), tag=os.environ["TRACK_TAG"])
        early = args.command == "expanded-checkpoint"
        stage = "expanded" if early else args.command
        measure(Path("upstream").resolve(), Path("work").resolve(), stage, config, early_checkpoint=early)
