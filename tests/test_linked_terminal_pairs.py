from copy import deepcopy
import io
import json
import unittest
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
