import copy
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from track_workers import dispatch_order, assemble_trial, logged_runtime, BACKENDS, assemble, canonical, digest, identity, prepare, sample, tracked_config


class TrackWorkerTrial(unittest.TestCase):
    def setUp(self):
        context = patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2", GITHUB_RUN_ID="101", GITHUB_SHA="a"*40)
        context.start()
        self.addCleanup(context.stop)
        self.config = tracked_config()
        self.build = "b"*64
        self.receipt = "c"*64
        self.plan, self.manifests = prepare(self.config, "d"*64, ["pilot", "expanded"], 1, budget=1)
        self.rows = []
        for slot, part in sample(self.plan).items():
            docs = self.manifests[part["stage"], part["index"]]["documents"]
            backend = {"status": "complete", "exit_code": 0, "quality_alert": False, "documents": [
                {"id": d["id"], "status": "complete", "pdf_pages": d["pages"], "rendered_pages": d["pages"],
                 "scores": [{"page": n, "raw": 100.0} for n in range(1, 1+d["pages"])]} for d in docs]}
            artifacts = {b+"/"+d["id"]: dict.fromkeys(["run_manifest_sha256", "export_sha256", "tsv_sha256",
                                                       "font_supply_sha256"], "e"*64) for b in BACKENDS for d in docs}
            measurement = {"schema_version": 1, "build_sha256": self.build, "environment_sha256": "f"*64,
                           "backends": {b: copy.deepcopy(backend) for b in BACKENDS}}
            self.rows.append({"slot": slot, "parent_sha256": digest(canonical(self.plan)),
                              "manifest_sha256": part["manifest_sha256"], "receipt_sha256": self.receipt,
                              "runner_environment_sha256": "1"*64,
                              "numeric": {"stage": part["stage"], **identity(self.config, 1),
                                          "measurement": measurement, "artifacts": artifacts}})

    def combine(self, rows):
        return assemble(self.config, self.plan, self.manifests, rows, self.build, self.receipt)

    def test_full_matrix_prioritizes_cost_without_reordering_the_plan(self):
        slots = {
            "pilot-0": {"stage": "pilot", "reference_pages": 1, "documents": ["pilot"]},
            "expanded-0": {"stage": "expanded", "reference_pages": 7, "documents": ["a"]},
            "expanded-1": {"stage": "expanded", "reference_pages": 5, "documents": ["b", "c", "d"]},
            "expanded-2": {"stage": "expanded", "reference_pages": 9, "documents": ["e"]},
        }
        self.assertEqual(dispatch_order(slots), ["pilot-0", "expanded-1", "expanded-2", "expanded-0"])
        self.assertEqual(list(slots), ["pilot-0", "expanded-0", "expanded-1", "expanded-2"])

    def test_runtime_diagnostic_retains_host_and_full_font_inventory(self):
        components = {"platform": "linux-aws", "installed_font_hashes": ["a"*64, "b"*64]}
        with patch("adapter.inventory_components", return_value=components), patch("sys.stdout", new_callable=io.StringIO) as stream:
            measured = logged_runtime()
        public = json.loads(stream.getvalue().removeprefix("Worker inventory "))
        self.assertEqual(measured, digest(canonical(components)))
        self.assertEqual(public["sha256"], measured)
        self.assertEqual(public["components"]["platform"], "linux-aws")
        self.assertEqual(public["components"]["installed_font_hashes"], digest(canonical(components["installed_font_hashes"])))

    def test_recovery_preserves_original_attempts_and_full_denominator(self):
        self.rows[-1]["numeric"]["attempt"] = 2
        result = self.combine(self.rows)
        self.assertEqual(result["trial_documents"], 3)
        self.assertGreater(result["target_documents"], 3)
        self.assertEqual([r["numeric"]["attempt"] for r in result["results"].values()], [1, 1, 2])

    def test_mixed_workers_require_a_clean_replay_for_the_final_environment(self):
        self.rows[-1]["runner_environment_sha256"] = "2"*64
        expected = copy.deepcopy(self.rows[-1])
        expected["runner_environment_sha256"] = "1"*64
        with patch("track_workers.logged_runtime", return_value="1"*64):
            calls = []
            def replay(slot):
                calls.append(slot)
                return expected
            report = assemble_trial(self.config, self.plan, self.manifests, self.rows, self.build, self.receipt, replay)
            self.assertEqual(calls, [expected["slot"]])
            self.assertEqual(report["replaced_observations"][expected["slot"]], self.rows[-1])
            self.assertEqual(report["results"][expected["slot"]], expected)
            self.assertEqual(report["original_environment_slots"]["2"*64], [expected["slot"]])
            with self.assertRaisesRegex(ValueError, "collector runtime"):
                assemble_trial(self.config, self.plan, self.manifests, self.rows, self.build, self.receipt, lambda slot: self.rows[-1])

    def test_missing_duplicate_and_unmeasured_document(self):
        for rows in (self.rows[1:], [*self.rows, self.rows[0]]):
            with self.assertRaises(ValueError):
                self.combine(rows)
        for backend in BACKENDS:
            self.rows[0]["numeric"]["measurement"]["backends"][backend]["documents"].clear()
        self.rows[0]["numeric"]["artifacts"].clear()
        with self.assertRaises(ValueError):
            self.combine(self.rows)

    def test_reject_mixed_provenance(self):
        for fields, bad in [(("parent_sha256",), "9"*64), (("manifest_sha256",), "9"*64),
                            (("receipt_sha256",), "9"*64), (("runner_environment_sha256",), "9"*64),
                            (("numeric", "engine_sha"), "8"*40), (("numeric", "attempt"), 3),
                            (("numeric", "measurement", "build_sha256"), "9"*64)]:
            rows = copy.deepcopy(self.rows)
            dest = rows[-1]
            for field in fields[:-1]:
                dest = dest[field]
            dest[fields[-1]] = bad
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.combine(rows)
