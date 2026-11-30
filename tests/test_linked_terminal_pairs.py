from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from core import digest
from linked_print import verify_linked_print


class LinkedTerminalPairsTest(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        with ZipFile(stream, "w") as package:
            package.writestr("version.xml", '<HCFVersion appVersion="11, 0, 0, 3524 WIN32LE"/>')
        source, pdf = stream.getvalue(), b"%PDF held print"
        self.assets = {"samples/original.hwpx": source, "pdf/reference-2020.pdf": pdf}
        job = "2e98d643-4410-4fe6-baf1-c0513d3b1e06"
        self.doc = dict(reference_archive="linked-print-terminal-pairs-v1", reference_revision="a" * 40,
                        input="samples/original.hwpx", pdf="pdf/reference-2020.pdf",
                        source_sha256=digest(source), pdf_sha256=digest(pdf), pdf_bytes=len(pdf), print_job=job,
                        hancom="2020", compat="2022", pages=1)
        self.result = dict(job_id=job, status="success", engine="2020", engine_profile="2020",
                           hancom_version="11.0.0.9136", backend="hwp-managed-direct-dll-host",
                           input_format="hwpx", format="pdf", bytes=len(pdf), pdf_page_count=1,
                           input_preprocess="none", pdf_print_method=0,
                           pdf_output_mode="hancom2020_pdf_driver_one_up")
        self.row = dict(input=self.doc["input"], input_sha256=self.doc["source_sha256"],
                        pdf=self.doc["pdf"], pdf_sha256=self.doc["pdf_sha256"], bytes=len(pdf),
                        job_id=job, result=self.result)
        self.ledger = {"outputs": [self.row]}

    def verify(self):
        def read(revision, path):
            self.assertEqual(revision, self.doc["reference_revision"])
            return self.assets[path]
        verify_linked_print(self.doc, json.dumps(self.ledger).encode(), read)

    def test_linked_terminal_pair_matches(self):
        self.verify()

    def test_receipt_on_held_pair_checks_job_preprocessing_and_actual_pages(self):
        self.doc["reference_archive"] = "linked-print-row-receipts-v1"
        pair = dict(input=self.row["input"], input_sha256=self.row["input_sha256"],
                    pdf=self.row["pdf"], pdf_sha256=self.row["pdf_sha256"], print_receipt=self.result)
        self.ledger = {"rows": [pair]}
        with patch("indexed_print.count_pdf_pages", return_value=1):
            self.verify()
            self.ledger["rows"].append(dict(pair, input="samples/another.hwpx"))
            with self.assertRaises(ValueError):
                self.verify()
            self.ledger["rows"].pop()
            for name, value in (("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                                ("job_id", "different"), ("pdf_page_count", 2)):
                with self.subTest(name=name), patch.dict(self.result, {name: value}), self.assertRaises(ValueError):
                    self.verify()
        with patch("indexed_print.count_pdf_pages", return_value=2), self.assertRaises(ValueError):
            self.verify()

    def test_committed_input_receipt(self):
        self.doc["reference_archive"] = "linked-print-committed-inputs-v1"
        row = dict(self.row, input_matches_committed_blob=True, pageCount=1, output_filename="reference-2020.pdf")
        row["actual_print_result"] = row.pop("result")
        self.ledger = [row]
        self.verify()
        for key, value in (("input_matches_committed_blob", False), ("pageCount", 2),
                           ("output_filename", "other.pdf"), ("job_id", "another-job")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.ledger = [dict(row, **{key: value})]
                self.verify()

    def test_terminal_status_job_and_original_input(self):
        for field, value in (("status", "failed"), ("input_preprocess", "scripts_disabled"),
                             ("pdf_print_method", False), ("job_id", "different"), ("pdf_page_count", 2)):
            with self.subTest(field=field):
                original = self.result[field]
                self.result[field] = value
                with self.assertRaises(ValueError):
                    self.verify()
                self.result[field] = original

    def test_coordinate_controls_link_source_digest_to_one_print_per_edition(self):
        self.doc["reference_archive"] = "linked-print-coordinate-controls-v1"
        source = {"input": self.doc["input"], "sha256": self.doc["source_sha256"]}
        other = dict(self.row, job_id="another-edition", result=dict(self.result, engine="2024"))
        self.ledger = {"inputs": [source], "prints": [self.row, other]}
        self.verify()
        self.ledger["inputs"].append(dict(source, input="samples/other.hwpx"))
        with self.assertRaises(ValueError):
            self.verify()
        self.ledger["inputs"] = [source]
        self.ledger["prints"].append(dict(self.row))
        with self.assertRaises(ValueError):
            self.verify()

    def test_completed_service_job_matches_held_source(self):
        self.doc["reference_archive"] = "linked-print-job-status-v1"
        job = dict(job_id=self.doc["print_job"], terminal=True, phase="completed", status="succeeded",
                   error=None, target="pdf", engine="2020", output_bytes=self.doc["pdf_bytes"], result=self.result)
        self.ledger = dict(self.row, status=job)
        del self.ledger["result"]
        self.verify()
        for field, wrong in (("job_id", "other"), ("terminal", False), ("status", "running"),
                             ("error", "failure"), ("target", "hwpx"), ("output_bytes", True),
                             ("phase", "queued"), ("engine", "2024")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.ledger["status"] = dict(job, **{field: wrong})
                self.verify()

    def test_review_binds_terminal_job_to_the_exact_digest_pair(self):
        self.doc.update(reference_archive="linked-print-reviewed-job-v1", reference_evidence="review/note.md",
                        job_record="review/job.json", file_record="review/files.json")
        job = dict(job_id=self.doc["print_job"], terminal=True, phase="completed", status="succeeded",
                   error=None, target="pdf", engine="2020", output_bytes=self.doc["pdf_bytes"], result=self.result)
        files = {self.doc["input"]: self.doc["source_sha256"], self.doc["pdf"]: self.doc["pdf_sha256"]}
        def put(field, value):
            raw = json.dumps(value).encode()
            self.assets[self.doc[field]] = raw
            self.doc[field + "_sha256"] = digest(raw)

        put("job_record", job)
        put("file_record", {"input_sha256": files})
        note = (f"Input `{self.doc['input']}`\n[PDF](../pdf/reference-2020.pdf) [job](job.json) "
                f"[files](files.json) job `{job['job_id']}` PDF SHA-256 `{self.doc['pdf_sha256']}`\n").encode()
        def verify(text=note):
            verify_linked_print(self.doc, text, lambda rev, path: self.assets[path])

        with patch("indexed_print.count_pdf_pages", return_value=1):
            verify()
            for token in (b"samples/original.hwpx", b"../pdf/reference-2020.pdf", b"files.json",
                          b"job.json", job["job_id"].encode(), self.doc["pdf_sha256"].encode()):
                with self.subTest(token=token), self.assertRaises(ValueError):
                    verify(note.replace(token, b"other"))
            with self.assertRaises(ValueError):
                verify(note + note)
            with patch.dict(self.result, {"input_preprocess": "scripts_disabled"}):
                put("job_record", job)
                with self.assertRaises(ValueError):
                    verify()
            put("job_record", job)
            with patch.dict(self.assets, {self.doc["job_record"]: b"changed archive"}), self.assertRaises(ValueError):
                verify()
            put("file_record", {"input_sha256": dict(files, unrelated="f" * 64)})
            with self.assertRaises(ValueError):
                verify()
            put("file_record", {"input_sha256": files})
        with patch("indexed_print.count_pdf_pages", return_value=2), self.assertRaises(ValueError):
            verify()

    def test_conversion_uses_current_pdf_and_its_result(self):
        self.doc["reference_archive"] = "linked-print-conversion-v1"
        self.ledger = dict(source=self.doc["input"], source_sha256=self.doc["source_sha256"],
                           pdf=self.doc["pdf"], pdf_sha256=self.doc["pdf_sha256"], job_id=self.doc["print_job"],
                           pages=1, previous_pdf_sha256="7" * 64, conversion=self.result)
        self.verify()
        original = self.ledger
        for key, value in (("pdf_sha256", "7" * 64), ("job_id", "another-job"), ("pages", 2)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.ledger = dict(original, **{key: value})
                self.verify()

    def test_control_selects_one_print_per_edition(self):
        self.doc.update(reference_archive="linked-print-control-prints-v1", hancom="2024")
        row = dict(self.row, engine="2024", hancom_version="13.0.0.3901", status="success",
                   backend="hwp-managed-direct-dll-host", page_count=1, input_preprocess="none",
                   pdf_print_method=0, pdf_output_mode="frame_print_to_pdf_ex_one_up")
        del row["result"]
        earlier = dict(row, engine="2020", job_id="6bad79be-e8bb-4df0-860e-edabc436f009")
        self.ledger = [earlier, row]
        self.verify()
        for key, value in (("status", "failed"), ("input_preprocess", "scripts_disabled"),
                           ("page_count", True), ("pdf_sha256", "0" * 64), ("job_id", earlier["job_id"])):
            self.ledger = [earlier, dict(row, **{key: value})]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify()
        self.ledger = [earlier, row, dict(row)]
        with self.assertRaises(ValueError):
            self.verify()

    def test_duplicate_job_and_wrong_assets(self):
        extra = deepcopy(self.row)
        extra["input"] = "samples/different.hwpx"
        self.ledger["outputs"].append(extra)
        with self.assertRaisesRegex(ValueError, "one archived path"):
            self.verify()
        self.ledger["outputs"].pop()
        self.assets[self.doc["pdf"]] = b"%PDF stale bytes"
        with self.assertRaisesRegex(ValueError, "asset_hash_mismatch"):
            self.verify()

    def test_saved_layout_matches_configuration(self):
        self.doc["compat"] = "2024"
        with self.assertRaisesRegex(ValueError, "Held file layout"):
            self.verify()
