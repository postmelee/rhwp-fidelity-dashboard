from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cohort_checkpoint_index import build_checkpoints, extract
from cohort_site import build, summarize
from corpus_index import print_readiness, scores_for_run
from preview_presentation import corpus_measurement_panel
from cohort_shards import receipt_inputs
from indexed_print import snapshot, snapshot_sha
from track_cohort import archive_docs, tracked_config
from core import BACKENDS, PROTOCOL, canonical, digest, read_json, write_json


def ledger():
    docs = [{"id": name, "pages": pages, "source_sha256": "a" * 64, "pdf_sha256": "b" * 64,
             "path_sha256": digest(name.encode())} for name, pages in (("pilot", 1), ("large", 129), ("small", 1))]
    producer = {"run_id": 2, "attempt": 1, "producer_sha": "c" * 40, "engine_sha": "d" * 40,
                "cohort_sha256": "e" * 64, "protocol": PROTOCOL}
    stages = {}
    for name, group in (("pilot", docs[:1]), ("expanded", docs[1:])):
        rows = [{"id": d["id"], "status": "complete", "pdf_pages": d["pages"], "rendered_pages": d["pages"],
                 "scores": [{"page": p, "raw": 100} for p in range(1, d["pages"] + 1)]} for d in group]
        backend = {"status": "complete", "exit_code": 0, "quality_alert": False, "documents": rows}
        measurement = {"schema_version": 1, "environment_sha256": "1" * 64, "build_sha256": "2" * 64,
                       "backends": {b: deepcopy(backend) for b in BACKENDS}}
        artifacts = {f"{b}/{d['id']}": {field: digest(field.encode()) for field in
                     ("run_manifest_sha256", "tsv_sha256", "export_sha256", "font_supply_sha256")}
                     for b in BACKENDS for d in group}
        stages[name] = {"stage": name, **producer, "measurement": measurement, "artifacts": artifacts}
    return {"schema_version": 1, **producer, "tag": "v0.9.1", "docs": docs, "corpus_sha": "f" * 40,
            "receipt_sha256": "0" * 64, "stages": stages}


class CohortCheckpointTests(unittest.TestCase):
    def test_reconstructs_numbers_and_receipts_without_mutating_archive(self):
        record = ledger()
        frozen = deepcopy(record)
        index, _ = build_checkpoints(record)
        groups = index["stages"]["expanded"]["shards"]
        self.assertEqual([(s["documents"], s["reference_pages"]) for s in groups], [(["large"], 129), (["small"], 1)])
        self.assertTrue(all(s["state"] == "complete" for s in groups))
        checkpoint = extract(record, index, "expanded", 1)
        self.assertEqual(digest(canonical(checkpoint)), groups[1]["checkpoint_sha256"])
        native = record["stages"]["expanded"]["measurement"]["backends"]["native"]["documents"]
        self.assertEqual(checkpoint["backend_documents"]["native"][0], native[1])
        self.assertEqual(checkpoint["artifacts"]["wasm/small"], record["stages"]["expanded"]["artifacts"]["wasm/small"])
        self.assertEqual(record, frozen)

    def test_a_different_scope_or_environment_cannot_be_reconstructed(self):
        record = ledger()
        index, _ = build_checkpoints(record)
        different = deepcopy(index)
        different["target"]["engine_sha"] = "9" * 40
        with self.assertRaisesRegex(ValueError, "does not match"):
            extract(record, different, "expanded", 0)
        record["stages"]["expanded"]["measurement"]["environment_sha256"] = "8" * 64
        with self.assertRaisesRegex(ValueError, "does not match"):
            extract(record, index, "expanded", 0)

    def test_missing_stage_is_pending_and_mismatch_is_partial(self):
        record = ledger()
        del record["stages"]["pilot"]
        native = record["stages"]["expanded"]["measurement"]["backends"]["native"]
        native["documents"][0]["rendered_pages"] = 130
        native["quality_alert"] = True
        index, _ = build_checkpoints(record)
        pending = index["stages"]["pilot"]["shards"][0]
        mismatch = index["stages"]["expanded"]["shards"][0]
        self.assertEqual((pending["state"], pending["checkpoint_sha256"]), ("pending", None))
        self.assertEqual((mismatch["state"], mismatch["page_count_mismatches"]["native"]), ("partial", 1))
        for stage in ("pilot", "expanded"):
            with self.assertRaisesRegex(ValueError, "complete paired"):
                extract(record, index, stage, 0)
        self.assertEqual(extract(record, index, "expanded", 1)["documents"][0]["id"], "small")

    def test_preserves_original_source_identity_for_linked_stage(self):
        record = ledger()
        stage = record["stages"]["pilot"]
        stage.update(run_id=1, attempt=2, producer_sha="7" * 40)
        record.update(schema_version=2, stage_sources={"pilot": {
            "run_id": 1, "attempt": 2, "producer_sha": stage["producer_sha"], "stage_sha256": digest(canonical(stage)),
            "scope_sha256": "6" * 64, "tag": "devel", "cohort_sha256": stage["cohort_sha256"]}})
        index, _ = build_checkpoints(record)
        shard = extract(record, index, "pilot", 0)
        self.assertEqual(index["target"]["run_id"], 2)
        self.assertEqual((shard["source"]["run_id"], shard["source"]["attempt"]), (1, 2))

    def test_receipt_page_publishes_the_index_for_the_same_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            record = ledger()
            source = root / "cohorts" / "2-1.json"
            write_json(source, record)
            out = root / "site"
            out.mkdir()
            build(source.parent, out, {})
            index = read_json(out / "cohort-checkpoints" / "2-1.json")
            self.assertEqual(index["archive_sha256"], digest(canonical(record)))
            self.assertIn('href="cohort-checkpoints/2-1.json"', (out / "cohort-2-1.html").read_text())

    def test_ready_coverage_and_selected_release_use_separate_evidence(self):
        record = ledger()
        pilot, large, small = record["docs"]
        current = {pilot["path_sha256"]: {**pilot, "pdf_sha256": "3" * 64},
                   large["path_sha256"]: {**large, "id": "different-current-id"},
                   small["path_sha256"]: small}
        prior = deepcopy(record)
        del record["stages"]["expanded"]
        self.assertEqual(summarize(prior, current)["current_ready_paths_paired_here"], 2)
        measured = summarize(record, current)
        self.assertEqual(measured["paired_docs"], 1)
        self.assertEqual(measured["current_ready_paths_paired_here"], 0)
        self.assertEqual(record["stages"]["pilot"], prior["stages"]["pilot"])
        row = {**measured, **{k: record[k] for k in ("engine_sha", "tag", "run_id", "attempt")},
               "documents": 3, "target_pages": 131}
        readiness = {"ready_paths": 3, "ready_reference_pages": 131, "paths_without_admitted_print_pair": 1}
        markup = corpus_measurement_panel({"source_paths": 4}, [(record["engine_sha"], record["tag"], [])],
                                           [row], view="overview", print_readiness=readiness)
        self.assertIn("1 / 4 source paths", markup)
        self.assertIn("3 / 4 source paths · 131 reference pages", markup)
        self.assertEqual(measured["current_ready_paths_targeted_here"], 2)
        self.assertIn("Ready paths outside this run’s input set: 1", markup)
        self.assertIn("Targeted paths without complete paired results: 2", markup)
        self.assertIn("Without an admitted Print pair</span><strong>1</strong>", markup)

    def test_selected_run_pdf_and_scores_keep_the_archived_input_identity(self):
        record = ledger()
        pilot, large, small = record["docs"]
        current = {
            pilot["path_sha256"]: {**pilot, "pdf_sha256": "3" * 64},
            large["path_sha256"]: {**large, "source_sha256": "4" * 64},
            small["path_sha256"]: {**small, "id": "new-id"},
        }
        scores = scores_for_run(record, current)
        pdf_changed = scores[pilot["path_sha256"]]
        self.assertEqual(pdf_changed["run_print_pair"]["pdf_sha256"], pilot["pdf_sha256"])
        self.assertEqual(pdf_changed["run_print_pair_difference"], "different_print_pair")
        self.assertEqual(pdf_changed["page_median_percent"], {"native": 100, "wasm": 100})
        source_changed = scores[large["path_sha256"]]
        self.assertEqual(source_changed["run_print_pair"]["source_sha256"], large["source_sha256"])
        self.assertEqual(source_changed["status"], "Different source in selected run")
        self.assertEqual(source_changed["page_median_percent"], {"native": None, "wasm": None})
        self.assertIsNone(scores[small["path_sha256"]]["run_print_pair_difference"])
        self.assertEqual(scores[small["path_sha256"]]["id"], small["id"])

    def test_observed_mismatch_survives_incomplete_renderer_status(self):
        record = ledger()
        backends = record["stages"]["expanded"]["measurement"]["backends"]
        native = backends["native"]["documents"][0]
        wasm = backends["wasm"]["documents"][0]
        native.update(status="failed", rendered_pages=128)
        del native["scores"][2]
        wasm.update(status="failed", pdf_pages=None, rendered_pages=None, scores=[])
        key = record["docs"][1]["path_sha256"]
        def score():
            return scores_for_run(record)[key]
        self.assertEqual(score()["status"], "Page count mismatch")
        self.assertEqual(score()["page_count_mismatches"],
                         {"native": {"rendered": 128, "pdf": 129, "first_unscored": 3,
                                     "ordinal_page_ranges": {"compared": [[1, 2], [4, 128]],
                                                             "unscored_common": [[3, 3]],
                                                             "missing_rendered": [[129, 129]], "extra_rendered": []}}})
        self.assertEqual(score()["page_median_percent"], {"native": None, "wasm": None})
        native.update(rendered_pages=131)
        self.assertEqual(score()["page_count_mismatches"]["native"]["ordinal_page_ranges"],
                         {"compared": [[1, 2], [4, 129]], "unscored_common": [[3, 3]],
                          "missing_rendered": [], "extra_rendered": [[130, 131]]})
        native.update(rendered_pages=None)
        self.assertEqual(score()["status"], "Incomplete")
        self.assertNotIn("page_count_mismatches", score())

    def test_readiness_counts_only_admitted_paths_in_the_fixed_inventory(self):
        revision = "a" * 40
        inventory = {"source_revision": revision, "source_paths": 2}
        config = {"corpus_sha": revision, "documents": [
            {"id": "ready", "input": "samples/ready.hwp", "pages": 3,
             "source_sha256": "b" * 64, "pdf_sha256": "c" * 64}]}
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            rows = folder / "rows.json"
            write_json(rows, {"source_revision": revision, "rows": [
                {"path": "samples/ready.hwp"}, {"path": "samples/no-oracle.hwpx"}]})
            with patch.dict("os.environ", {"DASHBOARD_INVENTORY_ROWS": str(rows)}), \
                    patch("track_cohort.tracked_config", return_value=config):
                summary, inputs = print_readiness(folder / "receipts", inventory)
                self.assertEqual(summary, {"source_revision": revision, "ready_paths": 1,
                                           "ready_reference_pages": 3, "paths_without_admitted_print_pair": 1})
                self.assertEqual(list(inputs), [digest(b"samples/ready.hwp")])
                config["documents"][0]["input"] = "samples/outside.hwp"
                with self.assertRaisesRegex(ValueError, "fixed corpus inventory"):
                    print_readiness(folder / "receipts", inventory)

    def test_manual_tracked_shards_use_an_exact_snapshot_by_digest(self):
        base = tracked_config()
        name = "samples/durable-intake-test.hwpx"
        row = {"id": "indexed-" + digest(name.encode())[:24], "input": name, "pdf": "pdf/durable-intake-test.pdf",
               "source_sha256": "1" * 64, "pdf_sha256": "2" * 64, "pages": 1,
               "hancom": "2020", "compat": "2022", "reference_revision": "3" * 40,
               "reference_evidence": "pdf/print-receipts.json", "reference_evidence_sha256": "4" * 64,
               "reference_archive": "indexed-cases-v1", "reference_index_sha256": "5" * 64}
        intake = snapshot(base["corpus_sha"], [row])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / (snapshot_sha(intake) + ".json")
            write_json(path, intake)
            config = tracked_config(intake)
            record = ledger()
            record.update(schema_version=3, stage_sources={}, intake_sha256=snapshot_sha(intake),
                          docs=archive_docs(config), cohort_sha256=digest(canonical(config)), stages={},
                          **{k: config[k] for k in ("tag", "engine_sha", "corpus_sha", "receipt_sha256")})
            record_path = Path(folder) / "2-1.json"
            write_json(record_path, record)
            checked, docs = receipt_inputs("tracked", path, record_path)
            self.assertEqual(checked["documents"][-1], row)
            self.assertEqual(docs[-1]["id"], row["id"])
            with self.assertRaisesRegex(ValueError, "supplied together"):
                receipt_inputs("tracked", path)
            with self.assertRaisesRegex(ValueError, "requires tracked scope"):
                receipt_inputs("original", path, record_path)
            record["cohort_sha256"] = "f" * 64
            write_json(record_path, record)
            with self.assertRaisesRegex(ValueError, "configuration differs"):
                receipt_inputs("tracked", path, record_path)
            intake["documents"][0]["pdf_sha256"] = "b" * 64
            write_json(path, intake)
            with self.assertRaisesRegex(ValueError, "digest"):
                receipt_inputs("tracked", path, record_path)
