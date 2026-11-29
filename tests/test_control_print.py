import copy
import json
import unittest

from linked_print import verify_control_print


class ControlPrintTests(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "id": "control", "input": "tests/fixtures/plan.hwpx", "pdf": "pdf/plan.pdf",
            "source_sha256": "a" * 64, "pdf_sha256": "b" * 64, "pages": 1, "compat": "2022",
            "hancom": "2020", "print_job": "b90c41c2-0659-40f3-97c9-86b6bf9e3a3e",
        }
        self.record = {
            "key": self.doc["id"], "input": self.doc["input"], "pdf": self.doc["pdf"],
            "input_sha256": self.doc["source_sha256"], "pdf_sha256": self.doc["pdf_sha256"],
            "input_bytes": 50, "pdf_bytes": 100,
            "independent_print": {
                "job_id": self.doc["print_job"], "engine": "2020", "hancom_version": "11.0.0.9136",
                "backend": "hwp-managed-direct-dll-host", "input_format": "hwpx", "format": "pdf",
                "input_preprocess": "none", "pdf_print_method": 0,
                "pdf_output_mode": "hancom2020_pdf_driver_one_up", "pdf_page_count": 1,
                "input_sha256": self.doc["source_sha256"], "pdf_sha256": self.doc["pdf_sha256"],
            },
            "captures": [
                {"backend": backend, "command":
                 ["sweep", "--file-target", backend, "/scratch/plan.hwpx", "/print/plan-2020.pdf",
                  "--compat", "2022", "--dpi", "96"], "page_counts": {"pdf": 1}}
                for backend in ("native", "wasm")
            ],
        }

    def verify(self, *records):
        return verify_control_print(self.doc, json.dumps({"records": records or (self.record,)}).encode())

    def test_archive_needs_no_stored_scores(self):
        self.verify()

    def test_duplicate_job_is_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "one archived control"):
            self.verify(self.record, self.record)

    def test_nested_print_and_hold_must_match(self):
        for field, changed in (("pdf_sha256", "c" * 64), ("input_sha256", "d" * 64),
                               ("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                               ("pdf_page_count", 2), ("hancom_version", "11.0.0.9000")):
            with self.subTest(field=field):
                record = copy.deepcopy(self.record)
                record["independent_print"][field] = changed
                with self.assertRaises(ValueError):
                    self.verify(record)

    def test_capture_backend_basename_layout_and_scope(self):
        for location, value in ((3, "old-name.hwpx"), (6, "2024"), (8, "97")):
            with self.subTest(location=location):
                record = copy.deepcopy(self.record)
                record["captures"][0]["command"][location] = value
                with self.assertRaises(ValueError):
                    self.verify(record)
        for change in ({"backend": "wasm"}, {"page_counts": {"pdf": 2}}):
            with self.subTest(change=change):
                record = copy.deepcopy(self.record)
                record["captures"][0].update(change)
                with self.assertRaises(ValueError):
                    self.verify(record)
