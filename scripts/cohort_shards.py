"""Measure a fixed receipt cohort in document shards on one Linux runner."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import adapter
from core import PROTOCOL, SHA, canonical, digest, manifest, match, read_json, validate_measurement, write_json
from receipt_cohort import contract, verify_receipt, verify_registered

SCOPES = ("original", "tracked")
DEFAULT_PAGES_PER_SHARD = 8


def partitions(documents, pages):
    if pages < 1 or len({d["id"] for d in documents}) != len(documents):
        raise ValueError("Invalid budget or duplicate document IDs")
    shard, count = [], 0
    for doc in sorted(documents, key=lambda item: item["id"]):
        if shard and count + doc["pages"] > pages:
            yield shard
            shard, count = [], 0
        shard.append(doc)
        count += doc["pages"]
    if shard:
        yield shard


def check_sources(repo, allow_generated=False):
    paths = subprocess.check_output(["git", "diff", "--name-only", "-z", "HEAD", "--"], cwd=repo)
    for raw in filter(None, paths.split(b"\0")):
        name = os.fsdecode(raw)
        generated = {"rhwp-studio/public/rhwp.js": "pkg/rhwp.js",
                     "rhwp-studio/public/rhwp_bg.wasm": "pkg/rhwp_bg.wasm"}
        if not allow_generated or name not in generated:
            raise ValueError("Unexpected tracked source change: " + name)
        mirror, original = repo / name, repo / generated[name]
        if (not mirror.is_file() or mirror.is_symlink() or not original.is_file()
                or original.is_symlink() or digest(mirror.read_bytes()) != digest(original.read_bytes())):
            raise ValueError("Generated Studio mirror differs from built package: " + name)


def save(path, value):
    # The driver holds an exclusive lock. A stopped writer leaves only an unconsumed temporary file.
    temporary = path.with_suffix(".tmp")
    write_json(temporary, value)
    os.replace(temporary, path)


def completed(saved, identity, docs):
    if not saved or identity is None or saved.get("identity") != identity:
        return False
    result = saved["measurement"]
    if digest(canonical(result)) != saved["measurement_sha256"]:
        raise ValueError("Damaged shard checkpoint")
    validate_measurement(result, docs)
    expected = {d["id"] for d in docs}
    return result["build_sha256"] == identity["build"] and all(
        backend["status"] == "complete" and {d["id"] for d in backend["documents"]} == expected
        for backend in result["backends"].values()
    )


def receipt_inputs(scope, intake_path=None, record_path=None):
    if (intake_path is None) != (record_path is None):
        raise ValueError("Recorded intake and cohort archive must be supplied together")
    if intake_path is not None and scope != "tracked":
        raise ValueError("A recorded intake snapshot requires tracked scope")
    if scope == "original":
        return contract()
    if scope == "tracked":
        from track_cohort import tracked_config
        config = tracked_config()
        if intake_path is not None:
            from indexed_print import snapshot_sha, validate_snapshot
            from receipt_archive import validate_archive
            from track_cohort import archive_docs
            record = validate_archive(read_json(record_path))
            intake = validate_snapshot(read_json(intake_path), config["corpus_sha"])
            if snapshot_sha(intake) != record.get("intake_sha256"):
                raise ValueError("Receipt intake digest differs from the archived run")
            config = tracked_config(intake)
            config.update(tag=record["tag"], engine_sha=record["engine_sha"])
            if digest(canonical(config)) != record["cohort_sha256"] or archive_docs(config) != record["docs"]:
                raise ValueError("Current tracked configuration differs from the archived run")
        return contract(config)
    raise ValueError("Unknown receipt scope")


def make_plan(sha, config, docs, budget, scope):
    groups = list(partitions(docs, budget))
    producer = digest(canonical({f: digest(Path(__file__).with_name(f).read_bytes())
                                 for f in ("adapter.py", "core.py", "receipt_cohort.py", "cohort_shards.py")}))
    plan = {"engine_sha": match(SHA, sha), "cohort_sha256": digest(canonical(config)),
            "protocol": PROTOCOL, "producer_sha256": producer, "scope": scope,
            "pages_per_shard": budget, "shards": [[d["id"] for d in group] for group in groups]}
    return plan, groups


def run(repo, folder, budget, limit, engine=None, local_corpus=None, scope="original", intake_path=None, record_path=None):
    import pypdfium2
    if local_corpus is None:
        config, docs = receipt_inputs(scope, intake_path, record_path)
        if record_path is not None and engine is not None and engine != config["engine_sha"]:
            raise ValueError("Engine revision differs from the archived run")
        verify_receipt(config)
        verify_registered(config)
    else:
        if scope != "original" or intake_path is not None or record_path is not None:
            raise ValueError("Select a receipt scope or a local Print intake")
        scope = "local"
        if not engine:
            raise ValueError("Local Print batches require an explicit engine SHA")
        docs = manifest(local_corpus, verify=False)["documents"]
        intake = read_json(local_corpus / "intake.json")
        admitted = {r["path_sha256"] for r in intake["rows"] if r["status"] == "verified"}
        if not docs or admitted != {d["id"] for d in docs}:
            raise ValueError("Verified intake membership differs from measurement batch")
        config = {"engine_sha": engine, "intake_sha256": digest(canonical(intake)), "documents": docs}
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    if sha != (engine or config["engine_sha"]):
        raise ValueError("Checkout must match the receipt cohort engine revision")
    # Checkpoints are local to a runner boot and an exact adapter/upstream contract.
    boot = digest(Path("/proc/sys/kernel/random/boot_id").read_bytes())
    plan, groups = make_plan(sha, config, docs, budget, scope)
    root = folder / digest(canonical(plan))
    root.mkdir(parents=True, exist_ok=True)
    with (root / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = root / "checkout.json"
        initial = {"engine_sha": sha, "boot": boot, "plan": digest(canonical(plan))}
        resumed = marker.is_file() and read_json(marker) == initial
        check_sources(repo, allow_generated=resumed)
        save(marker, initial)
        write_json(root / "plan.json", plan)
        corpus = root / "corpus"
        if local_corpus is not None:
            for doc in docs:
                for asset in (doc["document"], doc["golden"]):
                    target = corpus / asset["path"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if not target.is_file() or digest(target.read_bytes()) != asset["sha256"]:
                        shutil.copyfile(local_corpus / asset["path"], target)
        adapter.materialize(corpus, docs)
        for doc in docs:
            with pypdfium2.PdfDocument(str(corpus / doc["golden"]["path"])) as pdf:
                if len(pdf) != doc["pages"]:
                    raise ValueError("Reference page count changed")
        env = adapter.inventory(corpus / "cache/fonts")
        state = ["pending"] * len(groups)
        executed = 0
        prepared = None
        for i, group in enumerate(groups):
            write_json(corpus / "manifest.json", {"schema_version": 1, "documents": group})
            manifest(corpus)
            checkpoint = root / f"shard-{i}.json"
            def identity():
                build = adapter.build_identity(repo)
                return {"build": build, "environment": env, "boot": boot,
                        "inputs": digest(canonical(group)), "plan": digest(canonical(plan))} if build else None
            if completed(read_json(checkpoint) if checkpoint.exists() else None, identity(), group):
                state[i] = "reused"
                prepared = adapter.build_identity(repo)
            elif limit is None or executed < limit:
                with tempfile.TemporaryDirectory(dir=root) as work:
                    check_sources(repo, allow_generated=resumed or executed > 0)
                    result = adapter.run(repo, corpus, Path(work) / "result.json", sha, prepared_build=prepared)
                    validate_measurement(result, group)
                    record = {"identity": identity(), "measurement": result,
                              "measurement_sha256": digest(canonical(result))}
                    save(checkpoint, record)
                    state[i] = "executed" if completed(record, record["identity"], group) else "incomplete"
                prepared = record["identity"]["build"] if state[i] == "executed" else None
                executed += 1
            save(root / "status.json", {"plan_sha256": digest(canonical(plan)), "shards": state})
        print(root, state)
        return all(s in ("reused", "executed") for s in state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--engine-sha", help="Exact target engine SHA (defaults to the cohort release)")
    parser.add_argument("--local-corpus", type=Path, help="Directory prepared by local_print_intake.py")
    parser.add_argument("--scope", choices=SCOPES, default="original", help="Original receipt set or current tracked cohort")
    parser.add_argument("--receipt-intake", type=Path, help="Recorded tracked intake <sha256>.json from the data branch")
    parser.add_argument("--receipt-record", type=Path, help="Cohort archive binding the intake digest and exact scope")
    parser.add_argument("--pages-per-shard", type=int, default=DEFAULT_PAGES_PER_SHARD)
    parser.add_argument("--max-new-shards", type=int)
    args = parser.parse_args()
    if args.max_new_shards is not None and args.max_new_shards < 0:
        parser.error("max-new-shards must be nonnegative")
    done = run(args.upstream.resolve(), args.work.resolve(), args.pages_per_shard,
               args.max_new_shards, args.engine_sha, args.local_corpus, args.scope, args.receipt_intake, args.receipt_record)
    raise SystemExit(0 if done else 2)
