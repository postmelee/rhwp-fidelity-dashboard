import json
from copy import deepcopy
from unittest import TestCase

from linked_print import verify_terminal_case


class TerminalPrintCaseTests(TestCase):
    def setUp(self):
        self.doc = dict(input="samples/doc.hwpx", pdf="pdf/doc.pdf", source_sha256="1"*64,
                        pdf_sha256="2"*64, job_id="12345678-0000-0000-0000-000000000123",
                        hancom="2020", pages=2)
        self.case = dict(input=self.doc["input"], input_sha256=self.doc["source_sha256"],
                         pdf=self.doc["pdf"], pdf_sha256=self.doc["pdf_sha256"], page_count=2, pdf_bytes=11,
                         print_source=dict(job_id=self.doc["job_id"], kind="MCP Hancom Print",
                                           terminal_status="succeeded", result_status="success", engine="2020",
                                           engine_profile="2020", hancom_version="11.0.0.9136", input_preprocess="none",
                                           pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up",
                                           bytes=11, pdf_page_count=2))

    def verify(self, *cases):
        verify_terminal_case(self.doc, json.dumps({"cases": cases}).encode())

    def test_valid(self):
        self.verify(self.case)

    def test_mismatched_file_or_job_identity(self):
        for field in ("input", "input_sha256", "pdf", "pdf_sha256"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(dict(self.case, **{field: "other"}))
        for other in (self.case, dict(self.case, input="another.hwpx")):
            with self.assertRaises(ValueError):
                self.verify(self.case, other)

    def test_unsuitable_or_incomplete_job(self):
        for field, value in (("kind", "manual"), ("terminal_status", "queued"), ("result_status", "failed"),
                             ("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                             ("pdf_output_mode", "export"), ("engine_profile", "2024"),
                             ("bytes", 10), ("pdf_page_count", 1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                case = deepcopy(self.case)
                case["print_source"][field] = value
                self.verify(case)
