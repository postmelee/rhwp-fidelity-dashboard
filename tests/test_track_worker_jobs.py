import io
import json
from pathlib import Path
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import digest
from receipt_archive import REPO
from track_worker_jobs import WORKFLOW, read_workers


class WorkerArtifacts(unittest.TestCase):
    def setUp(self):
        self.plan = {"run_id": 100, "producer_sha": "a"*40, "attempt": 1}
        self.scope = "b"*64
        self.row = {"slot": "expanded-0", "numeric": {"attempt": 2}}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("worker.json", json.dumps(self.row))
        self.blob = buffer.getvalue()
        self.artifact = {"name": f"trial-shard-{self.scope}-expanded-0-2", "id": 1234, "expired": False,
                         "size_in_bytes": len(self.blob), "digest": "sha256:"+digest(self.blob),
                         "created_at": "2026-11-29T15:00:05Z", "workflow_run": {
                             "id": 100, "head_sha": "a"*40, "head_branch": "main", "repository_id": 9, "head_repository_id": 9}}
        self.job = {"name": "distributed / worker (expanded-0)", "id": 221, "status": "completed", "steps": [
            {"name": "Upload numeric shard", "conclusion": "success", "started_at": "2026-11-29T15:00:04Z",
             "completed_at": "2026-11-29T15:00:06Z"}]}
        self.jobs = [self.job]
        self.owner = {"id": 100, "head_sha": "a"*40, "head_branch": "main", "run_attempt": 2,
                      "head_repository": {"full_name": REPO}, "path": WORKFLOW}

    def api(self, path, raw=False):
        if path == "actions/runs/100/attempts/2":
            return self.owner
        if path == "actions/runs/100/artifacts?per_page=100&page=1":
            return {"artifacts": [self.artifact]}
        if path == "actions/runs/100/attempts/2/jobs?per_page=100&page=1":
            return {"jobs": self.jobs}
        if path == "actions/artifacts/1234/zip" and raw:
            return self.blob
        raise AssertionError(path)

    def read(self):
        return read_workers(self.plan, self.scope, {"expanded-0"}, 2, self.api)

    def test_identifies_the_job_and_attempt_and_checks_actual_zip(self):
        rows, origins = self.read()
        self.assertEqual(rows, [self.row])
        self.assertEqual(origins["expanded-0", 2], {"job_id": 221, "artifact_id": 1234, "artifact_sha256": digest(self.blob)})

    def test_queued_jobs_with_same_slot_do_not_hide_completed_retry(self):
        self.jobs.insert(0, {"name": self.job["name"], "id": 222, "status": "queued", "steps": []})
        _, origins = self.read()
        self.assertEqual(origins["expanded-0", 2]["job_id"], 221)

    def test_rejects_ambiguous_completed_jobs(self):
        self.jobs.append(dict(self.job, id=222))
        with self.assertRaisesRegex(ValueError, "Unable to identify the completed worker job"):
            self.read()

    def test_reject_wrong_job_revision_upload_window_or_archive(self):
        for target, key, bad in [(self.owner, "head_sha", "f"*40), (self.job, "name", "measure"),
                                 (self.artifact, "created_at", "2026-11-29T15:00:02Z"),
                                 (self.artifact, "digest", "sha256:"+"1"*64)]:
            with self.subTest(key=key):
                previous = target[key]
                target[key] = bad
                with self.assertRaises(ValueError):
                    self.read()
                target[key] = previous
