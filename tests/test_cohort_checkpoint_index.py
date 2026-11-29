from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cohort_checkpoint_index import build_checkpoints, extract
from cohort_site import build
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
