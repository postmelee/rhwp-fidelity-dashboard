import copy
import io
import os
from pathlib import Path
import sys
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import adapter
from core import BACKENDS, canonical, digest
from receipt_cohort import checkpoint_documents, stage_identity, validate_expanded_checkpoint
from track_checkpoint import REPO, STEPS, WORKFLOW, recover


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        env = {"GITHUB_SHA": "d" * 40, "GITHUB_RUN_ID": "8", "GITHUB_RUN_ATTEMPT": "2"}
        self.enterContext(patch.dict(os.environ, env))
        self.config = {"engine_sha": "a" * 40, "tag": "devel"}
        self.docs = [{"id": "pilot", "pages": 2}, {"id": "big", "pages": 415}, {"id": "small", "pages": 1},
                     {"id": "next", "pages": 2}]
        self.selected = checkpoint_documents(self.docs)
        self.stage = {"stage": "expanded", **stage_identity(self.config), "artifacts": {},
                      "measurement": {"schema_version": 1, "environment_sha256": "a" * 64,
                                      "build_sha256": "b" * 64, "backends": {}}}
        for backend in BACKENDS:
            self.stage["measurement"]["backends"][backend] = {
                "status": "partial", "exit_code": 0, "quality_alert": False,
                "documents": [{"id": d["id"], "status": "complete", "pdf_pages": d["pages"],
                               "rendered_pages": d["pages"],
                               "scores": [{"page": p, "raw": 100} for p in range(1, d["pages"] + 1)]}
                              for d in self.selected],
            }
            for d in self.selected:
                self.stage["artifacts"][f'{backend}/{d["id"]}'] = {
                    "run_manifest_sha256": "a" * 64, "export_sha256": "b" * 64,
                    "tsv_sha256": "c" * 64, "font_supply_sha256": "d" * 64,
                }

    def test_scope_is_bounded_and_exact(self):
        self.assertEqual([d["id"] for d in self.selected], ["small", "next"])
        self.assertEqual(len(checkpoint_documents(self.docs + [{"id": str(i), "pages": 4} for i in range(20)])), 4)
        self.assertEqual(validate_expanded_checkpoint(self.stage, self.selected, self.config), self.stage)
        for key in ("attempt", "engine_sha", "cohort_sha256", "producer_sha"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "identity"):
                validate_expanded_checkpoint(dict(self.stage, **{key: "changed"}), self.selected, self.config)
        wrong = copy.deepcopy(self.stage)
        wrong["measurement"]["backends"]["wasm"]["documents"][0]["rendered_pages"] = 2
        wrong["measurement"]["backends"]["wasm"]["quality_alert"] = True
        with self.assertRaisesRegex(ValueError, "complete paired"):
            validate_expanded_checkpoint(wrong, self.selected, self.config)

    def service(self, stage, conclusion="success", producer_sha=None, corrupt=False, filename="expanded.json"):
        payload = io.BytesIO()
        with ZipFile(payload, "w") as archive:
            archive.writestr(filename, canonical(stage))
        blob = payload.getvalue()
        sha = producer_sha or stage_identity(self.config)["producer_sha"]
        name = f"track-cohort-expanded-checkpoint-{os.environ['GITHUB_RUN_ATTEMPT']}"
        response = {
            "actions/runs/8/artifacts?per_page=100": {"artifacts": [{
                "name": name, "id": 24, "expired": False, "size_in_bytes": len(blob), "created_at": "2026-11-28T01:01:01Z",
                "workflow_run": {"id": 8, "head_sha": sha, "head_branch": "main", "repository_id": 3,
                                 "head_repository_id": 3},
                "digest": "sha256:" + (digest(blob) if not corrupt else "0" * 64),
            }]},
            "actions/runs/8/attempts/2": {"path": WORKFLOW, "head_branch": "main", "head_sha": sha,
                                         "id": 8, "run_attempt": 2, "head_repository": {"full_name": REPO}},
            "actions/runs/8/attempts/2/jobs?per_page=100": {"jobs": [
                {"name": "measure", "status": "completed", "conclusion": "timed_out",
                 "steps": [{"name": STEPS["expanded"], "conclusion": conclusion,
                            "started_at": "2026-11-28T01:01:00Z", "completed_at": "2026-11-28T01:01:02Z"}]},
            ]},
            "actions/artifacts/24/zip": blob,
        }
        return lambda key, raw=False: response[key]

    def test_timed_out_job_recovers_only_acknowledged_exact_input(self):
        self.assertEqual(recover(self.config, self.docs, {"expanded"}, github=self.service(self.stage)),
                         {"expanded": self.stage})
        invalid = (
            self.service(self.stage, conclusion="cancelled"),
            self.service(self.stage, producer_sha="e" * 40),
            self.service(self.stage, corrupt=True),
            self.service(self.stage, filename="../expanded.json"),
            self.service(dict(self.stage, attempt=1)),
        )
        for service in invalid:
            self.assertEqual(recover(self.config, self.docs, {"expanded"}, github=service), {})

    def test_local_cache_rechecks_the_files_and_runtime_before_scheduling_skips(self):
        result = {"build_sha256": self.stage["measurement"]["build_sha256"]}
        with patch.object(adapter, "verify_document_inputs") as verified, \
                patch.object(adapter, "runtime_environment_digest", return_value="a" * 64) as environment, \
                patch.object(adapter, "consume") as consume, patch.object(adapter, "document_evidence") as evidence:
            rows = {backend: {r["id"]: r for r in self.stage["measurement"]["backends"][backend]["documents"]}
                    for backend in BACKENDS}
            consume.side_effect = lambda base, doc, backend: rows[backend][doc["id"]]
            evidence.side_effect = lambda work, backend, key: (self.stage["artifacts"][f"{backend}/{key}"], {})
            reused = set()
            checkpoint = (self.stage, Path("private"), reused)
            restored = adapter.restore_checkpoint(Path("corpus"), self.docs, result, checkpoint)
            self.assertEqual(set(restored), reused)
            self.assertEqual(len(reused), 4)
            self.assertEqual(verified.call_count, 4)
            reused.clear()
            environment.return_value = "e" * 64
            self.assertEqual(adapter.restore_checkpoint(Path("corpus"), self.docs, result, checkpoint), {})
            environment.return_value = "a" * 64
            evidence.side_effect = FileNotFoundError
            self.assertEqual(adapter.restore_checkpoint(Path("corpus"), self.docs, result, checkpoint), {})
            self.assertEqual(adapter.restore_checkpoint(Path("corpus"), self.docs, {"build_sha256": "e" * 64}, checkpoint), {})
            self.assertFalse(reused)

    def test_same_job_continuation_matches_clean_results_without_duplicate_sweeps(self):
        docs = [dict(d, golden={"path": d["id"] + ".pdf"}) for d in self.docs]
        build = "b" * 64
        environment = "a" * 64
        evidence = {"run_manifest_sha256": "1" * 64, "export_sha256": "2" * 64,
                    "tsv_sha256": "3" * 64, "font_supply_sha256": "4" * 64}

        def consume(_base, doc, selected=False, backend=None):
            count = doc["pages"]
            return {"id": doc["id"], "status": "partial" if selected else "complete",
                    "pdf_pages": count, "rendered_pages": count,
                    "scores": [{"page": p, "raw": 100} for p in range(1, (1 if selected else count) + 1)]}

        def runtime(_base, backend, key):
            return {"id": key, "backend": backend}

        def emit(work, backend, key):
            return evidence, runtime(work, backend, key)

        with TemporaryDirectory() as scratch, \
                patch.multiple(adapter, materialize=Mock(), inventory=Mock(return_value=environment),
                               verify_document_inputs=Mock(), safe_file=Mock(return_value=Path("golden.pdf")),
                               probe=Mock(), build_identity=Mock(return_value=build), command=Mock(return_value=0),
                               consume=consume, document_evidence=emit, document_runtime=runtime,
                               sweep_document=Mock(return_value=(0, Path("private"), Path("log")))), \
                patch.object(adapter, "manifest", create=False) as manifest, \
                patch.object(adapter, "sweep_diagnosis", return_value={}), \
                patch.object(adapter.subprocess, "check_output", return_value=self.config["engine_sha"]), \
                patch.object(adapter.subprocess, "run", return_value=CompletedProcess(
                    "help", 0, " ".join(adapter.REQUIRED).encode())):
            base = Path(scratch)
            manifest.return_value = {"documents": checkpoint_documents(docs)}
            measured_first = adapter.run(base, base, base / "early" / "out.json", self.config["engine_sha"])
            record = {"measurement": measured_first,
                      "artifacts": {f'{b}/{d["id"]}': evidence for b in BACKENDS for d in checkpoint_documents(docs)}}
            manifest.return_value = {"documents": docs}
            adapter.sweep_document.reset_mock()
            clean = adapter.run(base, base, base / "clean" / "out.json", self.config["engine_sha"])
            self.assertEqual(adapter.sweep_document.call_count, 4 * len(docs))
            self.assertTrue(all(b["status"] == "complete" for b in clean["backends"].values()))
            adapter.sweep_document.reset_mock()
            resumed_docs = set()
            resumed = adapter.run(base, base, base / "resume" / "out.json", self.config["engine_sha"],
                                  prepared_build=build, checkpoint=(record, base / "early" / "private", resumed_docs))
            self.assertEqual(resumed, clean)
            self.assertEqual(len(resumed_docs), 2 * len(checkpoint_documents(docs)))
            self.assertEqual(adapter.sweep_document.call_count, 4 * (len(docs) - len(checkpoint_documents(docs))))
