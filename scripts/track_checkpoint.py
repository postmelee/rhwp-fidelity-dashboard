"""Recover early numeric artifacts from the original Track attempt."""
import io
import json
import subprocess
import zipfile

from core import HASH, digest, integer, match
from receipt_archive import REPO, api, validate_stage
from receipt_cohort import checkpoint_documents, stage_identity, validate_expanded_checkpoint

WORKFLOW = ".github/workflows/track-cohort.yml"
STEPS = {"pilot": "Save completed pilot checkpoint", "expanded": "Save early expanded checkpoint"}


def discover(expected, missing, github):
    run_id, attempt = expected["run_id"], expected["attempt"]
    artifacts = github(f"actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    names = {f"track-cohort-{stage}-checkpoint-{attempt}": stage for stage in missing}
    candidates = {}
    for item in artifacts:
        stage = names.get(item["name"])
        if stage and not item["expired"]:
            if stage in candidates or integer(item["size_in_bytes"], 500_000) == 0:
                raise ValueError("Ambiguous or oversized checkpoint")
            candidates[stage] = item
    if not candidates:
        return {}
    prefix = f"actions/runs/{run_id}/attempts/{attempt}"
    run = github(prefix)
    if (run["id"] != run_id or run["head_sha"] != expected["producer_sha"] or run["run_attempt"] != attempt
            or run["path"] != WORKFLOW or run["head_branch"] != "main" or run["head_repository"]["full_name"] != REPO):
        raise ValueError("Unexpected checkpoint workflow")
    jobs = [job for job in github(prefix + "/jobs?per_page=100")["jobs"] if job["name"] == "measure"]
    if len(jobs) != 1 or jobs[0]["status"] != "completed":
        raise ValueError("No completed original measurement job")
    steps = {step["name"]: step for step in jobs[0]["steps"] if step["conclusion"] == "success"}
    return {stage: item for stage, item in candidates.items()
            if STEPS[stage] in steps and steps[STEPS[stage]]["started_at"] <= item["created_at"]
                                   <= steps[STEPS[stage]]["completed_at"]}


def recover(config, docs, missing, github=api):
    if not missing:
        return {}
    expected = stage_identity(config)
    accepted = {}
    try:
        candidates = discover(expected, missing, github)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print("Checkpoint lookup failed (" + type(error).__name__ + ")", flush=True)
        return accepted
    for name, item in candidates.items():
        try:
            result = read_artifact(item, name, expected, github)
            stage_docs = docs[:1] if name == "pilot" else checkpoint_documents(docs)
            validate_stage(result, stage_docs, name, expected)
            if name == "expanded":
                validate_expanded_checkpoint(result, stage_docs, config)
            elif any(b["status"] != "complete" for b in result["measurement"]["backends"].values()):
                raise ValueError("Incomplete pilot checkpoint")
            accepted[name] = result
            print("Recovered original-attempt checkpoint: " + name, flush=True)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
            print("Checkpoint rejected: " + name + " (" + type(error).__name__ + ")", flush=True)
    return accepted


def read_artifact(item, name, expected, github):
    owner = item["workflow_run"]
    if (owner["id"] != expected["run_id"] or owner["head_sha"] != expected["producer_sha"]
            or owner["head_branch"] != "main" or owner["repository_id"] != owner["head_repository_id"]):
        raise ValueError("Checkpoint belongs to a different workflow")
    artifact_id = integer(item["id"], 10**16)
    expected_digest = match(HASH, item["digest"].removeprefix("sha256:"))
    blob = github(f"actions/artifacts/{artifact_id}/zip", raw=True)
    if len(blob) != item["size_in_bytes"] or digest(blob) != expected_digest:
        raise ValueError("Checkpoint artifact digest mismatch")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        members = archive.infolist()
        if len(members) != 1 or members[0].filename != name + ".json" or members[0].file_size > 1_000_000:
            raise ValueError("Unexpected checkpoint files")
        return json.loads(archive.read(members[0]))
