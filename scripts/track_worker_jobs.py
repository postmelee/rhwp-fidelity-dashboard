"""Read numeric artifacts created by the expected Track worker jobs in this run."""
import re

from core import HASH, integer, match
from receipt_archive import REPO, api
from track_checkpoint import WORKFLOW, read_artifact


def pages(github, path, key):
    items = []
    for number in range(1, 101):
        batch = github(f"{path}?per_page=100&page={number}")[key]
        items.extend(batch)
        if len(batch) < 100:
            return items
    raise ValueError("Too many worker records")


def read_workers(plan, digest, slots, current_attempt, github=api):
    run = f"actions/runs/{plan['run_id']}"
    prefix = "trial-shard-" + match(HASH, digest) + "-"
    artifacts = pages(github, run + "/artifacts", "artifacts")
    jobs_by_attempt = {}
    rows, origins = [], {}
    for item in artifacts:
        name = item["name"]
        if not name.startswith(prefix):
            continue
        m = re.fullmatch(r"(pilot-[0-9]+|expanded-[0-9]+)-([1-9][0-9]*)", name[len(prefix):])
        if not m or m[1] not in slots or item["expired"] or not 0 < item["size_in_bytes"] <= 1_000_000:
            raise ValueError("Invalid or unavailable Track numeric artifact")
        slot, attempt = m[1], int(m[2])
        if (slot, attempt) in origins or not plan["attempt"] <= attempt <= current_attempt:
            raise ValueError("Duplicate or out-of-scope worker attempt")
        if attempt not in jobs_by_attempt:
            path = f"{run}/attempts/{attempt}"
            owner = github(path)
            if (owner["path"] != WORKFLOW or owner["head_repository"]["full_name"] != REPO
                    or owner["id"] != plan["run_id"] or owner["head_sha"] != plan["producer_sha"]
                    or owner["head_branch"] != "main" or owner["run_attempt"] != attempt):
                raise ValueError("Worker belongs to a different Track run")
            jobs_by_attempt[attempt] = pages(github, path + "/jobs", "jobs")
        # Selective reruns can retain queued entries for the same matrix slot.
        jobs = [
            job for job in jobs_by_attempt[attempt]
            if job["status"] == "completed" and job["name"].split(" / ")[-1] == f"worker ({slot})"
        ]
        if len(jobs) != 1:
            raise ValueError("Unable to identify the completed worker job")
        steps = [s for s in jobs[0]["steps"] if s["name"] == "Upload numeric shard" and s["conclusion"] == "success"]
        if len(steps) != 1 or not steps[0]["started_at"] <= item["created_at"] <= steps[0]["completed_at"]:
            raise ValueError("Numeric artifact was not uploaded by the expected worker")
        row = read_artifact(item, "worker", plan, github)
        if row["slot"] != slot or row["numeric"]["attempt"] != attempt:
            raise ValueError("Worker receipt differs from the actual uploading attempt")
        rows.append(row)
        origins[slot, attempt] = {"job_id": integer(jobs[0]["id"], 10**16), "artifact_id": integer(item["id"], 10**16),
                                  "artifact_sha256": match(HASH, item["digest"].removeprefix("sha256:"))}
    return rows, origins
