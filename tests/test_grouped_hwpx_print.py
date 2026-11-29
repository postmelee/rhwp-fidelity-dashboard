"""Validate the historical original-input HWPX Print admission contract."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preserved_print import verify_grouped_hwpx_print


class GroupedHwpxPrintTests(unittest.TestCase):
    def setUp(self):
        archive = BytesIO()
        with ZipFile(archive, "w") as source:
            source.writestr("version.xml", '<HCFVersion appVersion="11, 0, 0, 3524 WIN32LEWindows_8"/>')
        self.content = archive.getvalue()
        folder = "mydocs/pr/assets/grouped"
        self.doc = {
            "input": f"{folder}/inputs/group-after.hwpx", "pdf": f"{folder}/pdf/group-after-2020.pdf",
            "source_sha256": sha256(self.content).hexdigest(), "pdf_sha256": "f" * 64,
            "job_id": "7514aaa3-73e3-4405-b341-cfa3d0139115", "pages": 1,
            "reference_evidence": f"{folder}/provenance.json", "reference_revision": "1" * 40,
            "hancom": "2020", "compat": "2022", "reference_archive": "grouped-hwpx-print-v1",
        }
        self.case = {
            "input": "inputs/group-after.hwpx", "pdf": "pdf/group-after-2020.pdf",
            "input_sha256": self.doc["source_sha256"], "pdf_sha256": self.doc["pdf_sha256"],
            "job_id": self.doc["job_id"],
            "print": {"engine": "2020", "hancom_version": "11.0.0.9136", "pdf_print_method": 0,
                      "pdf_output_mode": "hancom2020_pdf_driver_one_up", "input_preprocess": "none"},
            "backends": {"native": {"whole_pages": 1}, "wasm": {"whole_pages": 1}},
        }
        self.cases = {"group-after-hwpx": self.case}

    def verify(self):
        def read(revision, path):
            self.assertEqual((revision, path), (self.doc["reference_revision"], self.doc["input"]))
            return self.content

        verify_grouped_hwpx_print(self.doc, json.dumps({"cases": self.cases}).encode(), read)

    def test_exact_print_and_layout(self):
        self.verify()

    def test_preprocessed_or_different_print_conditions(self):
        for field, changed in {"input_preprocess": "scripts_disabled", "pdf_print_method": False,
                               "pdf_output_mode": "export", "hancom_version": "11.0.0.1"}.items():
            with self.subTest(field=field):
                original = self.case["print"][field]
                self.case["print"][field] = changed
                with self.assertRaisesRegex(ValueError, "Print job"):
                    self.verify()
                self.case["print"][field] = original

    def test_reused_job_on_another_path_is_ambiguous(self):
        other = dict(self.case, input="inputs/ungroup-before.hwpx")
        self.cases["ungroup-before-hwpx"] = other
        with self.assertRaisesRegex(ValueError, "Print job"):
            self.verify()

    def test_source_pdf_scope_and_layout_mismatch(self):
        for field, changed in {"pdf_sha256": "a" * 64, "pages": 2, "compat": "2024",
                               "input": "mydocs/pr/assets/grouped/inputs/group-after.hwp"}.items():
            with self.subTest(field=field):
                original = self.doc[field]
                self.doc[field] = changed
                with self.assertRaises(ValueError):
                    self.verify()
                self.doc[field] = original

    def test_held_source_bytes_changed(self):
        self.content += b"mutated"
        with self.assertRaisesRegex(ValueError, "layout differs"):
            self.verify()

    def use_case_list(self):
        self.doc["reference_archive"] = "archived-hwpx-print-cases-v1"
        self.cases = [self.case]
        del self.case["backends"]

    def test_case_list_with_recorded_page_scope(self):
        self.use_case_list()
        self.case["pages"] = 1
        self.verify()
        self.case["print"]["pdf_page_count"] = 2
        with self.assertRaisesRegex(ValueError, "page scope"):
            self.verify()

    def test_case_list_with_flat_paths_and_both_page_rows(self):
        self.use_case_list()
        self.doc["input"] = "mydocs/pr/assets/grouped/group-after.hwpx"
        self.doc["pdf"] = "mydocs/pr/assets/grouped/group-after-2020.pdf"
        self.case["input"] = "group-after.hwpx"
        self.case["pdf"] = "group-after-2020.pdf"
        self.case["print"]["pdf_page_count"] = 1
        self.case["measurements"] = [{"backend": "native", "pages": 1}, {"backend": "wasm", "pages": 1}]
        self.verify()
        self.case["measurements"][1]["backend"] = "native"
        with self.assertRaisesRegex(ValueError, "both page-scope"):
            self.verify()
