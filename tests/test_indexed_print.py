from copy import deepcopy
from io import BytesIO
import os
import struct
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import digest, canonical, write_json
from indexed_print import EXECUTION_LIST, INDEX, TERMINAL_PAIRS, admit, read_snapshots, snapshot, snapshot_sha, verify_indexed
from track_cohort import discover, intake_for_run, plan, publish

CORPUS = "a" * 40
REFERENCE = "b" * 40
NEWER = "c" * 40
PATH = "samples/example.hwpx"
PDF = "pdf/example-2020.pdf"
BUNDLE = "mydocs/pr/assets/example/receipts.json"
JOB = "31415926-5358-4979-8323-846264338327"


def source(major=13):
    output = BytesIO()
    with ZipFile(output, "w") as z:
        z.writestr("version.xml", f'<HCFVersion appVersion="{major}, 0, 0, 4200 WIN32LE" />')
    return output.getvalue()


class IndexedReceiptTests(unittest.TestCase):
    def setUp(self):
        self.source, self.pdf = source(), b"PDF fixture"
        self.config = {"corpus_sha": CORPUS, "documents": []}
        self.row = {"input": PATH, "input_sha256": digest(self.source),
                    "pdf": PDF, "pdf_sha256": digest(self.pdf), "job_id": JOB,
                    "engine": "2020", "hancom_version": "11.0.0.9136",
                    "backend": "hwp-managed-direct-dll-host", "pdf_print_method": 0,
                    "pdf_output_mode": "hancom2020_pdf_driver_one_up",
                    "input_preprocess": "none", "bytes": len(self.pdf), "pages": 2}
        self.packets = {(CORPUS, PATH): self.source, (REFERENCE, PDF): self.pdf}
        self.archive([self.row])

    def archive(self, rows, format="mcp-print-references-v1"):
        archive = {"count": len(rows), "records": rows} if format.startswith("mcp") else {"cases": rows}
        raw = canonical(rows if format == EXECUTION_LIST else archive)
        self.packets[REFERENCE, BUNDLE] = raw
        self.packets[REFERENCE, INDEX] = canonical({"schema_version": 1, "receipts": [
            {"path": BUNDLE, "sha256": digest(raw), "format": format}]})

    def admit(self, lookup=lambda _: "d" * 40, pages=2):
        return admit(self.config, REFERENCE, lambda rev, path: self.packets[rev, path], lookup, lambda _: pages)

    def test_flat_receipt_binds_independent_layout_and_archive(self):
        docs, statuses = self.admit()
        self.assertEqual(statuses["admitted"], 1)
        doc, = docs
        self.assertEqual((doc["hancom"], doc["compat"]), ("2020", "2024"))
        self.assertEqual(doc["reference_revision"], REFERENCE)
        verify_indexed(doc, lambda rev, path: self.packets[rev, path])
        self.packets[REFERENCE, BUNDLE] += b" "
        with self.assertRaisesRegex(ValueError, "asset_hash_mismatch"):
            verify_indexed(doc, lambda rev, path: self.packets[rev, path])

    def test_execution_list_uses_recorded_page_count_and_original_input(self):
        row = dict(self.row, pdf_page_count=2, engine_profile="2020", input_format="hwpx")
        del row["pages"]
        self.archive([row], EXECUTION_LIST)
        doc, = self.admit()[0]
        verify_indexed(doc, lambda rev, path: self.packets[rev, path])
        self.assertEqual(doc["pages"], 2)
        for changes in ({"input_preprocess": "scripts_disabled"}, {"pdf_page_count": True},
                        {"input_format": "hwp"}, {"engine_profile": "2024"}, {"pdf_page_count": None, "pages": 2}):
            with self.subTest(changes=changes):
                self.archive([dict(row, **changes)], EXECUTION_LIST)
                self.assertEqual(self.admit()[1]["unverified_print_conditions"], 1)
        self.archive({"records": [row]}, EXECUTION_LIST)
        with self.assertRaisesRegex(ValueError, "invalid_receipt_rows"):
            self.admit()

    def test_terminal_envelopes_bind_print_result_to_original_and_download(self):
        result = dict(self.row, pdf_page_count=2, input_format="hwpx", engine_profile="2020",
                      format="pdf", status="success")
        row = {k: self.row[k] for k in ("input", "pdf", "input_sha256", "pdf_sha256", "job_id")}
        row.update(result=result, pdf_bytes=len(self.pdf), download_sha256=digest(self.pdf))
        def register(archive):
            raw = canonical(archive)
            self.packets[REFERENCE, BUNDLE] = raw
            self.packets[REFERENCE, INDEX] = canonical({"schema_version": 1, "receipts": [
                {"path": BUNDLE, "sha256": digest(raw), "format": TERMINAL_PAIRS}]})
        other = dict(row)
        for before, after in (("input", "input_path"), ("pdf", "pdf_path"),
                              ("job_id", "print_job_id"), ("result", "print_result")):
            other[after] = other.pop(before)
        for archive in (row, {"outputs": [row]}, {"records": [other]}):
            register(archive)
            doc, = self.admit()[0]
            verify_indexed(doc, lambda rev, path: self.packets[rev, path])
        for changes in ({"job_id": "different"}, {"download_sha256": "0" * 64},
                        {"pdf_bytes": True}, {"status": "failed"},
                        {"result": dict(result, status="pending")},
                        {"result": dict(result, format="hwpx")},
                        {"result": dict(result, input_preprocess="scripts_disabled")}):
            register(dict(row, **changes))
            self.assertEqual(self.admit()[1]["unverified_print_conditions"], 1)
        for archive in (dict(row, print_job_id=JOB), dict(row, print_result=result),
                        dict(row, input_path=PATH), {"records": [row], "outputs": [row]}):
            register(archive)
            with self.assertRaisesRegex(ValueError, "invalid_receipt_rows"):
                self.admit()

    def test_hwp_and_canonical_unchanged_case(self):
        hwp = "samples/example.hwp"
        self.packets[CORPUS, hwp] = self.source
        row = {k: self.row[k] for k in ("input_sha256", "pdf", "pdf_sha256")}
        row["input"] = hwp
        row["origin"] = {"kind": "MCP Print", "engine": "2020", "job_id": JOB,
                         "bytes": len(self.pdf), "print_result": {
                             "engine": "2020", "hancom_version": "11.0.0.9136", "pdf_print_method": 0,
                             "pdf_output_mode": "hancom2020_pdf_driver_one_up", "preprocess": None,
                             "pdf_page_count": 2}}
        self.archive([row], "cases-v1")
        with patch("indexed_print.source_version", return_value="12.0.0.515") as extract:
            docs, _ = self.admit()
            self.assertEqual(docs[0]["compat"], "2022")
            extract.assert_called_once_with(self.source, ".hwp")
            row["origin"]["print_result"].pop("preprocess")
            row["origin"]["print_result"]["input_preprocess"] = "none"
            row["origin"]["status"] = "succeeded"
            row["origin"]["download_bytes"] = len(self.pdf)
            self.archive([row], "cases-v1")
            self.assertEqual(self.admit()[1]["unverified_print_conditions"], 1)

    def test_canonical_driver_case_requires_the_same_terminal_and_download_receipt(self):
        for engine, version in (("2020", "11.0.0.9172"), ("2024", "13.0.0.3901")):
            with self.subTest(engine=engine):
                result = {"engine": engine, "job_id": JOB, "hancom_version": version,
                          "pdf_print_method": 0, "pdf_output_mode": f"hancom{engine}_pdf_driver_one_up",
                          "pdf_page_count": 2, "input_preprocess": "none", "bytes": len(self.pdf), "comment": None}
                download = {k: v for k, v in result.items() if k != "bytes"}
                download.update(size=len(self.pdf), sha256=digest(self.pdf))
                row = {k: self.row[k] for k in ("input", "input_sha256", "pdf", "pdf_sha256")}
                origin = {"kind": "MCP Print", "engine": engine, "job_id": JOB,
                          "print_result": result, "request_options": {"timeout_seconds": 600},
                          "download_result": download}
                self.archive([dict(row, origin=origin)], "cases-v1")
                self.assertEqual(self.admit()[1]["admitted"], 1)
                mutations = (
                    {"download_result": {k: v for k, v in download.items() if k != "comment"}},
                    {"download_result": dict(download, sha256="0" * 64)},
                    {"download_result": dict(download, pdf_print_method=False)},
                    {"download_result": dict(download, engine="2018")},
                    {"print_result": dict(result, preprocess=None), "bytes": len(self.pdf)},
                    {"request_options": {"clear_distribution": True}},
                    {"request_options": None},
                )
                for change in mutations:
                    with self.subTest(changed=list(change)):
                        self.archive([dict(row, origin=dict(origin, **change))], "cases-v1")
                        self.assertEqual(self.admit()[1]["unverified_print_conditions"], 1)

    def test_legacy_cases_do_not_fall_back_when_driver_fields_are_present(self):
        for engine, version, mode in (
                ("2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up"),
                ("2024", "13.0.0.3901", "frame_print_to_pdf_ex_one_up")):
            with self.subTest(engine=engine):
                result = {"engine": engine, "hancom_version": version, "pdf_print_method": 0,
                          "pdf_output_mode": mode, "pdf_page_count": 2, "preprocess": None}
                row = {k: self.row[k] for k in ("input", "input_sha256", "pdf", "pdf_sha256")}
                origin = {"kind": "MCP Print", "engine": engine, "job_id": JOB,
                          "bytes": len(self.pdf), "print_result": result}
                self.archive([dict(row, origin=origin)], "cases-v1")
                self.assertEqual(self.admit()[1]["admitted"], 1)
                changes = [{"request_options": {}}, {"download_result": {}}]
                if engine == "2020":
                    changes += [
                        {"print_result": dict(result, input_preprocess="none", **field)}
                        for field in ({"job_id": JOB}, {"bytes": len(self.pdf)})
                    ]
                for change in changes:
                    with self.subTest(changed=change):
                        self.archive([dict(row, origin=dict(origin, **change))], "cases-v1")
                        docs, statuses = self.admit()
                        self.assertEqual(docs, [])
                        self.assertEqual(statuses["unverified_print_conditions"], 1)

    def test_concurrent_equivalent_admissions_preserve_both_run_snapshots(self):
        docs, _ = self.admit()
        row = docs[0]
        another = dict(row, reference_revision=NEWER, reference_index_sha256="f" * 64)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for doc in (row, another):
                value = snapshot(CORPUS, [doc])
                write_json(root / (snapshot_sha(value) + ".json"), value)
            self.assertEqual(len(list(root.glob("*.json"))), 2)
            self.assertEqual(read_snapshots(root, CORPUS)["documents"], [min(row, another, key=canonical)])
            incompatible = snapshot(CORPUS, [dict(another, pdf_sha256="e" * 64)])
            write_json(root / (snapshot_sha(incompatible) + ".json"), incompatible)
            with self.assertRaisesRegex(ValueError, "Conflicting durable"):
                read_snapshots(root, CORPUS)

    def test_rejects_preprocessed_mismatched_or_unsupported_inputs(self):
        variants = [
            ({"input_preprocess": "scripts_disabled"}, "unverified_print_conditions"),
            ({"pdf_print_method": False}, "unverified_print_conditions"),
            ({"input_sha256": "0" * 64}, "asset_hash_mismatch"),
            ({"hwpx_version": {"appVersion": "12, 0, 0, 7200"}}, "unsupported_layout_metadata"),
        ]
        for changes, expected in variants:
            with self.subTest(expected=expected):
                self.archive([dict(self.row, **changes)])
                docs, status = self.admit()
                self.assertEqual(docs, [])
                self.assertEqual(status[expected], 1)
        self.archive([self.row])
        self.assertEqual(self.admit(lambda _: None)[1]["outside_pinned_inventory"], 1)
        self.assertEqual(self.admit(pages=3)[1]["pdf_size_or_pages_mismatch"], 1)

    def test_malformed_ole_properties_leave_other_receipts_eligible(self):
        hwp = "samples/broken-metadata.hwp"
        self.packets[CORPUS, hwp] = self.source
        self.archive([self.row, dict(self.row, input=hwp)])
        from indexed_print import source_version
        def read_version(data, suffix):
            if suffix == ".hwp":
                raise struct.error("truncated HWP property header")
            return source_version(data, suffix)
        with patch("indexed_print.source_version", side_effect=read_version):
            docs, status = self.admit()
        self.assertEqual([doc["input"] for doc in docs], [PATH])
        self.assertEqual(status["unsupported_layout_metadata"], 1)

    def test_outside_inventory_row_does_not_block_an_indexed_archive(self):
        self.archive([dict(self.row, input="other/held-elsewhere.hwpx"), self.row])
        docs, status = self.admit()
        self.assertEqual([doc["input"] for doc in docs], [PATH])
        self.assertEqual(status["outside_pinned_inventory"], 1)

    def test_no_update_for_known_paths_and_conflicting_recipes_stay_pending(self):
        alternative = dict(self.row, pdf="pdf/alternative.pdf", pdf_sha256=digest(b"Different"), bytes=9)
        self.packets[REFERENCE, alternative["pdf"]] = b"Different"
        self.archive([self.row, alternative])
        docs, status = self.admit()
        self.assertEqual(docs, [])
        self.assertEqual(status["conflicting_print_recipes"], 1)
        self.config["documents"].append({"input": PATH})
        docs, status = self.admit()
        self.assertEqual(docs, [])
        self.assertEqual(status["already_tracked"], 2)

    def test_queue_at_pre_index_revision_and_missing_index_dependency(self):
        def missing_index(revision, name):
            raise HTTPError(name, 404, "missing", {}, BytesIO())

        docs, status = admit(self.config, REFERENCE, missing_index, lambda path: True, allow_missing_index=True)
        self.assertEqual((docs, status), ([], {"index_not_found": 1}))

        def missing_bundle(revision, name):
            if name == INDEX:
                return self.packets[revision, INDEX]
            return missing_index(revision, name)

        with self.assertRaises(HTTPError):
            admit(self.config, REFERENCE, missing_bundle, lambda path: True, allow_missing_index=True)

    def test_snapshot_preserves_provenance_and_defers_failed_discovery(self):
        docs, _ = self.admit()
        current = snapshot(CORPUS, docs)
        complete = dict(self.config, documents=docs)
        with patch("track_cohort.pinned_blob_lookup"), patch("track_cohort.admit",
                side_effect=HTTPError("https://raw.githubusercontent.com", 404, "missing", {}, BytesIO())), \
                patch.dict(sys.modules, {"pypdfium2": object()}):
            self.assertEqual(discover(complete, NEWER, current), current)
            with self.assertRaises(HTTPError):
                discover(complete, NEWER, current, require_fresh=True)
        for (rev, name), value in list(self.packets.items()):
            if rev == REFERENCE:
                self.packets[NEWER, name] = value
        new, _ = admit(complete, NEWER, lambda revision, path: self.packets[revision, path],
                       lambda _: "d" * 40, lambda _: 2)
        self.assertEqual(new, [])
        self.assertEqual(snapshot(CORPUS, [*current["documents"], *new]), current)

    def test_intake_sync_persists_new_inputs_without_rendering_and_then_skips(self):
        docs, _ = self.admit()
        fresh = snapshot(CORPUS, docs)
        fingerprint = snapshot_sha(fresh)
        with tempfile.TemporaryDirectory() as folder:
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(folder)
            output = Path("plan-outputs")
            env = {"GITHUB_OUTPUT": str(output), "GITHUB_RUN_ATTEMPT": "1",
                   "GITHUB_RUN_ID": "12", "ENGINE_SHA": "", "INTAKE_CHANGED": "true",
                   "INTAKE_SHA256": fingerprint, "COMPATIBILITY": "false"}
            with patch.dict(os.environ, env), patch("track_cohort.ledger_repository"), \
                    patch("track_cohort.tracked_config", return_value=self.config), \
                    patch("track_cohort.api", return_value={"sha": NEWER}), \
                    patch("track_cohort.discover", return_value=fresh) as discover_receipts, \
                    patch("track_cohort.select", side_effect=AssertionError("unexpected engine selection")), \
                    patch("track_cohort.stable_releases", side_effect=AssertionError("unexpected release lookup")):
                plan("intake")
                discover_receipts.assert_called_once_with(self.config, NEWER, snapshot(CORPUS, []),
                                                         require_fresh=True)
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual((values["sha"], values["measure_pilot"], values["measure_expanded"]),
                                 ("", "false", "false"))
                self.assertEqual((values["intake_changed"], values["intake_sha256"]), ("true", fingerprint))
                Path("track-input").mkdir()
                Path("track-intake.json").rename("track-input/track-intake.json")
                with patch("track_cohort.persist_records") as store:
                    publish()
                path = "receipt-intake/" + fingerprint + ".json"
                store.assert_called_once_with({path: fresh}, Path("ledger"))
                write_json(Path("ledger") / path, fresh)
                output.unlink()
                plan("intake")
                self.assertIn("intake_changed=false", output.read_text().splitlines())
                self.assertFalse(Path("track-intake.json").exists())
                with patch("track_cohort.api", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                    plan("intake")

    def test_both_jobs_download_the_same_upload_id(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/track-cohort.yml").read_text()
        self.assertIn("intake_artifact: ${{ steps.upload-intake.outputs.artifact-id }}", workflow)
        self.assertEqual(workflow.count("artifact-ids: ${{ needs.plan.outputs.intake_artifact }}"), 2)

    def test_content_addressed_intake_enforces_exact_plan_identity(self):
        docs, _ = self.admit()
        expected = snapshot(CORPUS, docs)
        fingerprint = snapshot_sha(expected)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_json(root / "receipt-intake" / (fingerprint + ".json"), expected)
            self.assertEqual(read_snapshots(root / "receipt-intake", CORPUS), expected)
            write_json(root / "track-input" / "track-intake.json", expected)
            original = Path.cwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ, {"INTAKE_SHA256": fingerprint}):
                    self.assertEqual(intake_for_run(CORPUS), expected)
                    invalid = deepcopy(expected)
                    invalid["documents"][0]["compat"] = "2022"
                    write_json(root / "track-input" / "track-intake.json", invalid)
                    with self.assertRaisesRegex(ValueError, "does not match"):
                        intake_for_run(CORPUS)
            finally:
                os.chdir(original)
