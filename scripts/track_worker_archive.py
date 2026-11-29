"""Preserve individual worker measurements and execution conditions across archived Track stages."""
from core import BACKENDS, HASH, canonical, digest, empty_backend, exact, integer, match


def verify_plan(config, intake, plan, metadata, trusted_sha, attempt):
    from indexed_print import snapshot_sha
    from track_shards import prepare, verify
    expected, _ = prepare(config, snapshot_sha(intake), ["pilot", "expanded"], attempt)
    verify(plan, trusted_sha, expected)
    if (metadata["plan_sha256"] != trusted_sha or metadata["page_budget"] != plan["page_budget"]
            or metadata["plan_attempt"] != attempt):
        raise ValueError("Distributed archive refers to a different Track plan")
    expected_slots = {f"{row['stage']}-{row['index']}": row["manifest_sha256"] for row in plan["shards"]}
    observed_slots = {source["slot"]: source["manifest_sha256"] for sources in metadata["stages"].values()
                      for source in sources}
    if expected_slots != observed_slots:
        raise ValueError("Worker manifest digests differ from the exact planned corpus")


def environment_sha(shards):
    # The distributed stage is identified by the actual runtime receipts of its observed workers.
    environments = [row["environment_sha256"] for row in shards if "environment_sha256" in row]
    return digest(canonical(environments)) if environments else None


def summary(rows, documents, missing):
    if not rows:
        return empty_backend()
    status = "complete" if not missing and all(r["status"] == "complete" for r in rows) else (
        "partial" if any(doc["scores"] for doc in documents) else "failed")
    codes = [row["exit_code"] for row in rows if row["exit_code"] is not None]
    return {"status": status, "exit_code": max(codes, default=None),
            "quality_alert": any(row["quality_alert"] for row in rows), "documents": documents}


def project(records, identity, plan, build_sha):
    """Make per-stage reader fields and the metadata needed to reconstruct each original worker."""
    stages, sources = {}, {}
    for stage in plan["scheduled_stages"]:
        parts = [s for s in plan["shards"] if s["stage"] == stage]
        descriptors, artifacts = [], {}
        backend_rows = {b: [] for b in BACKENDS}
        for part in parts:
            slot = f"{stage}-{part['index']}"
            info = {"slot": slot, "documents": part["documents"], "manifest_sha256": part["manifest_sha256"]}
            descriptors.append(info)
            if slot not in records:
                info["state"] = "missing_numeric_artifact"
                continue
            numeric = records[slot]["numeric"]
            observation = numeric["measurement"]
            info.update(state="observed", attempt=numeric["attempt"], environment_sha256=observation["environment_sha256"],
                        numeric_sha256=digest(canonical(numeric)), backends={})
            artifacts.update(numeric["artifacts"])
            for b in BACKENDS:
                backend = observation["backends"][b]
                info["backends"][b] = {k: v for k, v in backend.items() if k != "documents"}
                info["backends"][b]["ids"] = [doc["id"] for doc in backend["documents"]]
                backend_rows[b].extend(backend["documents"])
        actual = [d for d in descriptors if d["state"] == "observed"]
        backends = {b: summary([d["backends"][b] for d in actual], backend_rows[b], len(actual) != len(parts))
                    for b in BACKENDS}
        measurement = {"schema_version": 1, "backends": backends, "environment_sha256": environment_sha(descriptors),
                       "build_sha256": build_sha}
        stages[stage] = {"stage": stage, **identity, "artifacts": artifacts, "measurement": measurement}
        sources[stage] = descriptors
    return stages, sources


def validate_shard_sources(archive):
    from cohort_shards import partitions
    from receipt_archive import validate_stage
    metadata = archive["shard_execution"]
    exact(metadata, "plan_sha256 page_budget plan_attempt receipt_sha256 build_sha256 runner_environment_sha256 other_environments stages")
    for key in ("plan_sha256", "receipt_sha256", "build_sha256"):
        match(HASH, metadata[key])
    if metadata["runner_environment_sha256"] is not None:
        match(HASH, metadata["runner_environment_sha256"])
    if not 1 <= integer(metadata["plan_attempt"]) <= archive["attempt"]:
        raise ValueError("Unexpected original shard planning attempt")
    if not isinstance(metadata["stages"], dict) or set(metadata["stages"]) != set(archive["stages"]) - archive["stage_sources"].keys():
        raise ValueError("Incomplete distributed execution provenance")
    if not isinstance(metadata["other_environments"], dict):
        raise ValueError("Invalid other-environment observations")
    any_observed = False
    uploads = set()
    other_slots = set()

    def verify_upload(upload):
        exact(upload, "job_id artifact_id artifact_sha256")
        match(HASH, upload["artifact_sha256"])
        for key in ("job_id", "artifact_id"):
            item = (key, integer(upload[key], 10**16))
            if not item[1] or item in uploads:
                raise ValueError("Duplicate or empty observed worker upload")
            uploads.add(item)

    for stage, sources in metadata["stages"].items():
        row = archive["stages"][stage]
        measurement = row["measurement"]
        targets = archive["docs"][:1] if stage == "pilot" else archive["docs"][1:]
        groups = list(partitions(targets, integer(metadata["page_budget"])))
        if (not isinstance(sources, list) or len(groups) != len(sources)
                or measurement["environment_sha256"] != environment_sha(sources)
                or measurement["build_sha256"] != metadata["build_sha256"]):
            raise ValueError("Stage and worker execution conditions disagree")
        by_id = {b: {r["id"]: r for r in measurement["backends"][b]["documents"]} for b in BACKENDS}
        seen = {b: [] for b in BACKENDS}
        actual = []
        for index, (group, source) in enumerate(zip(groups, sources)):
            observed = source.get("state") == "observed"
            fields = "slot documents manifest_sha256 state" + (" attempt environment_sha256 numeric_sha256 backends upload" if observed else "")
            exact(source, fields)
            ids = [d["id"] for d in group]
            if source["slot"] != f"{stage}-{index}" or source["documents"] != ids:
                raise ValueError("Unexpected archived shard membership")
            match(HASH, source["manifest_sha256"])
            if not observed:
                if source["state"] == "observed_other_environment":
                    slot = source["slot"]
                    item = metadata["other_environments"].get(slot)
                    if not isinstance(item, dict):
                        raise ValueError("Missing original worker observation")
                    exact(item, "worker worker_sha256 upload")
                    verify_upload(item["upload"])
                    worker = item["worker"]
                    exact(worker, "slot parent_sha256 manifest_sha256 receipt_sha256 runner_environment_sha256 numeric")
                    numeric = worker["numeric"]
                    expected = {k: row[k] for k in ("run_id", "engine_sha", "producer_sha", "cohort_sha256", "protocol")}
                    validate_stage(numeric, group, stage, expected)
                    if (digest(canonical(worker)) != match(HASH, item["worker_sha256"])
                            or worker["slot"] != slot or worker["parent_sha256"] != metadata["plan_sha256"]
                            or worker["manifest_sha256"] != source["manifest_sha256"]
                            or worker["receipt_sha256"] != metadata["receipt_sha256"]
                            or numeric["measurement"]["build_sha256"] != metadata["build_sha256"]
                            or not metadata["plan_attempt"] <= integer(numeric["attempt"]) <= archive["attempt"]
                            or match(HASH, worker["runner_environment_sha256"]) == metadata["runner_environment_sha256"]):
                        raise ValueError("Other-environment receipt disagrees with its plan or execution")
                    other_slots.add(slot)
                elif source["state"] != "missing_numeric_artifact":
                    raise ValueError("Unknown unresolved worker state")
                continue
            verify_upload(source["upload"])
            actual.append(source)
            any_observed = True
            if not metadata["plan_attempt"] <= integer(source["attempt"]) <= archive["attempt"]:
                raise ValueError("Invalid worker attempt")
            exact(source["backends"], "native wasm")
            backends = {}
            for b in BACKENDS:
                flags = source["backends"][b]
                exact(flags, "status exit_code quality_alert ids")
                observed_ids = flags["ids"]
                if not isinstance(observed_ids, list) or not set(observed_ids) <= set(ids) & by_id[b].keys():
                    raise ValueError("Unexpected worker observations")
                seen[b].extend(observed_ids)
                backends[b] = {**{k: v for k, v in flags.items() if k != "ids"},
                               "documents": [by_id[b][i] for i in observed_ids]}
            worker = {**row, "attempt": source["attempt"], "measurement": {
                **measurement, "backends": backends, "environment_sha256": match(HASH, source["environment_sha256"])},
                "artifacts": {f"{b}/{i}": row["artifacts"][f"{b}/{i}"] for b in BACKENDS for i in ids
                              if f"{b}/{i}" in row["artifacts"]}}
            validate_stage(worker, group, stage, {})
            if digest(canonical(worker)) != match(HASH, source["numeric_sha256"]):
                raise ValueError("Archived worker differs from its original numeric receipt")
        for b in BACKENDS:
            if set(seen[b]) != by_id[b].keys() or measurement["backends"][b] != summary(
                    [s["backends"][b] for s in actual], [by_id[b][i] for i in seen[b]], len(actual) != len(groups)):
                raise ValueError("Combined observations differ from worker membership or flags")
    if other_slots != metadata["other_environments"].keys() or (other_slots and not any_observed):
        raise ValueError("Invalid other-environment worker membership")
    if any_observed != (metadata["runner_environment_sha256"] is not None):
        raise ValueError("Missing or unexpected observed worker environment")
