import copy
import os
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cohort_checkpoint_index import build_checkpoints
from cohort_site import build, other_worker_coverage, summarize
from core import write_json
from corpus_index import scores_for_run
from indexed_print import snapshot, snapshot_sha
from preview_presentation import corpus_measurement_panel, preferred_cohort, revision_summary
from receipt_archive import validate_archive
from track_cohort import archive_docs, tracked_config
from track_workers import BACKENDS, assemble, canonical, digest, identity, prepare, scheduled


class DistributedStageTests(unittest.TestCase):
    def setUp(self):
        context = patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2", GITHUB_RUN_ID="101", GITHUB_SHA="a"*40)
        context.start()
        self.addCleanup(context.stop)
        self.config = tracked_config()
        self.config["documents"] = self.config["documents"][:8]
        self.build, self.receipt = "b"*64, "c"*64
        self.intake = snapshot(self.config["corpus_sha"], [])
        self.plan, self.manifests = prepare(self.config, snapshot_sha(self.intake), ["pilot", "expanded"], 1, budget=3)
        self.workers = []
        for slot, part in scheduled(self.plan, full=True).items():
            docs = self.manifests[part["stage"], part["index"]]["documents"]
            backend = {"status": "complete", "exit_code": 0, "quality_alert": False, "documents": [
                {"id": d["id"], "status": "complete", "pdf_pages": d["pages"], "rendered_pages": d["pages"],
                 "scores": [{"page": n, "raw": 99} for n in range(1, 1+d["pages"])]} for d in docs]}
            artifacts = {b+"/"+d["id"]: dict.fromkeys(["run_manifest_sha256", "export_sha256", "tsv_sha256",
                                                       "font_supply_sha256"], "e"*64) for b in BACKENDS for d in docs}
            measurement = {"schema_version": 1, "build_sha256": self.build, "environment_sha256": digest(slot.encode()),
                           "backends": {b: copy.deepcopy(backend) for b in BACKENDS}}
            numeric = {"stage": part["stage"], **identity(self.config, 1), "measurement": measurement, "artifacts": artifacts}
            self.workers.append({"slot": slot, "parent_sha256": digest(canonical(self.plan)),
                                 "manifest_sha256": part["manifest_sha256"], "receipt_sha256": self.receipt,
                                 "runner_environment_sha256": "1"*64, "numeric": numeric})
        self.workers[-1]["numeric"]["attempt"] = 2

    def archive(self, workers, missing=False):
        workers = list(workers)
        projection = assemble(self.config, self.plan, self.manifests, workers, self.build, self.receipt,
                              full=True, allow_missing=missing, origins={
                                  (row["slot"], row["numeric"]["attempt"]): {"job_id": i+1, "artifact_id": i+101,
                                                                            "artifact_sha256": "c"*64}
                                  for i, row in enumerate(workers)})
        return validate_archive({**identity(self.config, 2), **projection, "schema_version": 4,
            "tag": self.config["tag"], "corpus_sha": self.config["corpus_sha"], "receipt_sha256": self.config["receipt_sha256"],
            "docs": archive_docs(self.config), "stage_sources": {}, "intake_sha256": self.plan["intake_sha256"]})

    def test_worker_checks_registered_style_delete_layout_before_rendering(self):
        from receipt_cohort import materialize
        doc = {"id": "source", "document": {"path": "source.hwpx"}, "compat": "2022"}
        config = {"documents": [{"id": "source", "reference_archive": "pr7657-style-delete-print-v1"}]}
        with tempfile.TemporaryDirectory() as directory, patch("adapter.materialize"), \
                patch("indexed_print.layout_source", return_value="2020"), patch.dict(sys.modules, pypdfium2=Mock()):
            corpus = Path(directory)
            (corpus / "source.hwpx").write_bytes(b"checked")
            with self.assertRaisesRegex(ValueError, "layout lane"):
                materialize(config, [doc], corpus)

    def test_complete_and_recovered_worker_provenance(self):
        record = self.archive(reversed(self.workers))
        self.assertEqual(summarize(record)["paired_docs"], 8)
        self.assertEqual(build_checkpoints(record)[0]["target"]["intake_sha256"], self.plan["intake_sha256"])
        originals = {w["slot"]: w["numeric"] for w in self.workers}
        for workers in record["shard_execution"]["stages"].values():
            for worker in workers:
                numeric = originals[worker["slot"]]
                self.assertEqual(worker["numeric_sha256"], digest(canonical(numeric)))
                self.assertEqual(worker["attempt"], numeric["attempt"])
        record["stages"]["expanded"]["measurement"]["backends"]["native"]["documents"][0]["scores"][0]["raw"] = 98
        with self.assertRaisesRegex(ValueError, "original numeric receipt"):
            validate_archive(record)

    def test_site_counts_disjoint_environments_and_preserves_each_page_source(self):
        self.workers[-1]["runner_environment_sha256"] = "2"*64
        archive = self.archive(self.workers)
        current = {d["path_sha256"]: dict(d) for d in archive["docs"]}
        current[archive["docs"][-1]["path_sha256"]]["pdf_sha256"] = "f"*64
        paths = scores_for_run(archive, current)
        self.assertEqual(sum(r["status"] == "Paired" for r in paths.values()), 8)
        self.assertEqual(paths[archive["docs"][-1]["path_sha256"]]["run_print_pair_difference"], "different_print_pair")
        inventory = {"source_revision": archive["corpus_sha"], "source_paths": 10}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_json(root / "cohorts/101-2.json", archive)
            write_json(root / "receipt-intake" / (snapshot_sha(self.intake) + ".json"), self.intake)
            with patch("corpus_index.inventory_rows", return_value=None):
                runs, _ = build(root / "cohorts", root / "site", inventory, current)
            detail = (root / "site/cohort-101-2.html").read_text()
        self.assertEqual(runs[0]["all_worker_environments_paired_docs"], 8)
        self.assertEqual(runs[0]["all_worker_environments_current_ready_paths_paired_here"], 7)
        self.assertLess(runs[0]["paired_docs"], 8)
        self.assertIn("2"*12, detail)
        self.assertIn("primary worker environment", detail)
        revision = {"sha": archive["engine_sha"], "tag": archive["tag"]}
        self.assertIn("8/10", revision_summary(revision, runs, 10))
        markup = corpus_measurement_panel(inventory, [(revision["sha"], revision["tag"], [])], runs,
                                          view="overview", print_readiness={"ready_paths": 8,
                                          "ready_reference_pages": 12, "paths_without_admitted_print_pair": 2})
        self.assertIn("8 / 10 source paths", markup)
        self.assertEqual(runs[0]["current_ready_paths_targeted_here"], 7)
        self.assertIn("Ready paths outside this run’s input set: 1", markup)
        self.assertIn("Targeted paths without complete paired results: 0", markup)
        primary = runs[0]["paired_docs"]
        self.assertIn(f"{primary}/{primary} (100.0%)", markup)

    def test_later_partial_run_keeps_its_link_without_replacing_broader_coverage(self):
        sha = "a" * 40
        comprehensive = {"engine_sha": sha, "tag": "v0.9.1", "run_id": 46974213952, "attempt": 1,
                         "paired_docs": 71, "paired_pages": 1380, "all_worker_environments_paired_docs": 592,
                         "all_worker_environments_paired_pages": 4725, "multiple_worker_environments": True,
                         "documents": 596, "target_pages": 4731, "by_backend": {"native": {}, "wasm": {}},
                         "docs_at_or_above_90": 71, "lowest_below_90": None}
        partial = {"engine_sha": sha, "tag": "v0.9.1", "run_id": 47252605948, "attempt": 1,
                   "paired_docs": 5, "paired_pages": 6}
        runs = [comprehensive, partial]
        markup = corpus_measurement_panel({"source_paths": 3800}, [(sha, "v0.9.1", [])], runs, view="overview")
        self.assertIn("592 / 3,800 source paths", markup)
        self.assertIn("4,725 paired pages", markup)
        self.assertIn('href="cohort-46974213952-1.html"', markup)
        self.assertIn('href="cohort-47252605948-1.html"', markup)
        self.assertIn("5 paired paths and 6 paired pages", markup)
        self.assertIn("592/3,800", revision_summary({"sha": sha, "tag": "v0.9.1"}, runs, 3800))

        tied_retry = {**comprehensive, "attempt": 2}
        more_pages = {**comprehensive, "run_id": comprehensive["run_id"] - 1,
                      "all_worker_environments_paired_pages": 4726}
        other_sha = {**comprehensive, "engine_sha": "b" * 40, "all_worker_environments_paired_docs": 596}
        self.assertEqual(preferred_cohort([tied_retry, comprehensive, other_sha], sha, "v0.9.1")[0], tied_retry)
        self.assertEqual(preferred_cohort([tied_retry, more_pages, other_sha], sha, "v0.9.1")[0], more_pages)

    def test_other_runtime_is_preserved_outside_the_primary_counts(self):
        self.workers[-1]["runner_environment_sha256"] = "2"*64
        other = self.workers[-1]
        result = self.archive(self.workers)
        source = result["shard_execution"]["stages"]["expanded"][-1]
        self.assertEqual(source["state"], "observed_other_environment")
        self.assertEqual(result["shard_execution"]["other_environments"][other["slot"]]["worker"], other)
        self.assertEqual(summarize(result)["paired_docs"], 8 - len(source["documents"]))
        primary = summarize(result)
        observed = other_worker_coverage(result)[other["slot"]]
        self.assertEqual(primary["paired_docs"] + observed["paired_docs"], 8)
        self.assertEqual(primary["paired_pages"] + observed["paired_pages"], sum(doc["pages"] for doc in result["docs"]))
        self.assertEqual(len(result["docs"]), 8)
        self.assertEqual(result["stages"]["expanded"]["measurement"]["backends"]["wasm"]["status"], "partial")
        other["runner_environment_sha256"] = "1"*64
        with self.assertRaisesRegex(ValueError, "Other-environment"):
            validate_archive(result)

    def test_partial_shard_is_explained_and_keeps_denominator(self):
        with self.assertRaises(ValueError):
            self.archive(self.workers[1:])
        record = self.archive(self.workers[1:], missing=True)
        self.assertEqual(summarize(record)["paired_docs"], 7)
        source = record["shard_execution"]["stages"]["pilot"][0]
        self.assertEqual(source["state"], "missing_numeric_artifact")
        self.assertEqual(record["stages"]["pilot"]["measurement"]["backends"]["wasm"]["status"], "unavailable")
        source["documents"].clear()
        with self.assertRaisesRegex(ValueError, "membership"):
            validate_archive(record)

    def test_preserve_partial_observations_and_rerun_only_that_worker(self):
        partial = copy.deepcopy(self.workers[-1])
        partial["numeric"]["attempt"] = 1
        backend = partial["numeric"]["measurement"]["backends"]["wasm"]
        missing = backend["documents"].pop()
        backend["status"] = "partial"
        del partial["numeric"]["artifacts"]["wasm/"+missing["id"]]
        record = self.archive([*self.workers[:-1], partial], missing=True)
        self.assertEqual(summarize(record)["paired_docs"], 7)
        self.assertEqual(record["stages"]["expanded"]["measurement"]["backends"]["wasm"]["status"], "partial")
        recovered = self.archive([partial, *self.workers])
        self.assertEqual(summarize(recovered)["paired_docs"], 8)
        self.assertEqual(recovered["shard_execution"]["stages"]["expanded"][-1]["attempt"], 2)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.archive([*self.workers[:-1], partial, partial], missing=True)

    def test_archive_writer_reconstructs_plan_before_accepting_worker_results(self):
        from core import write_json
        from indexed_print import snapshot, snapshot_sha
        from track_cohort import archive
        intake = snapshot(self.config["corpus_sha"], [])
        plan, manifests = prepare(self.config, snapshot_sha(intake), ["pilot", "expanded"], 1)
        projected = assemble(self.config, plan, manifests, [], self.build, self.receipt, full=True, allow_missing=True)
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, PLAN_ATTEMPT="1", MEASURE_RESULT="failure",
                                                               DISTRIBUTED_PLAN_SHA256=digest(canonical(plan))):
            try:
                os.chdir(folder)
                write_json("track-input/track-shards.json", plan)
                for name, value in projected["stages"].items():
                    write_json("incoming/"+name+".json", value)
                metadata = projected["shard_execution"]
                write_json("incoming/shard-execution.json", metadata)
                self.assertEqual(archive(self.config, intake)["shard_execution"], metadata)
                metadata["stages"]["pilot"][0]["manifest_sha256"] = "0"*64
                write_json("incoming/shard-execution.json", metadata)
                with self.assertRaisesRegex(ValueError, "manifest digests"):
                    archive(self.config, intake)
            finally:
                os.chdir(cwd)

    def test_empty_intake_referenced_by_distributed_archive_is_published(self):
        from indexed_print import snapshot, snapshot_sha
        from track_cohort import publish
        empty = snapshot(self.config["corpus_sha"], [])
        with patch.dict(os.environ, ENGINE_SHA=self.config["engine_sha"], TRACK_TAG=self.config["tag"]), \
                patch("track_cohort.intake_for_run", return_value=empty), \
                patch("track_cohort.archive", return_value={"intake_sha256": snapshot_sha(empty)}), \
                patch("track_cohort.persist_records") as store:
            publish()
        entries = store.call_args.args[0]
        self.assertEqual(entries[f"receipt-intake/{snapshot_sha(empty)}.json"], empty)

    def test_all_unobserved(self):
        record = self.archive([], missing=True)
        self.assertIsNone(record["shard_execution"]["runner_environment_sha256"])
        self.assertEqual(summarize(record)["paired_docs"], 0)
