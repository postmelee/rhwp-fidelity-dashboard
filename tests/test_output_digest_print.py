import copy
import unittest

from linked_print import verify_output_digests


class OutputDigestPrintTests(unittest.TestCase):
    def setUp(self):
        job = "12345678-1234-1234-1234-123456789abc"
        self.doc = dict(print_job=job, source_sha256="a" * 64, pdf_sha256="b" * 64,
                        input="samples/table.hwpx", pages=3, pdf_bytes=12000, hancom="2020")
        self.row = dict(jobId=job, inputSha256="a" * 64, outputSha256="b" * 64, target="pdf",
                        result=dict(status="success", job_id=job, engine="2020", engine_profile="2020",
                                    hancom_version="11.0.0.9136", backend="hwp-managed-direct-dll-host",
                                    format="pdf", input_format="hwpx", pdf_page_count=3, bytes=12000,
                                    pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up",
                                    input_preprocess="none"))

    def test_check_exact_print_stage(self):
        verify_output_digests(self.doc, [dict(jobId="earlier", target="hwpx"), self.row])
        for field, value in (("target", "hwpx"), ("inputSha256", "c" * 64),
                             ("outputSha256", "d" * 64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_output_digests(self.doc, [dict(self.row, **{field: value})])
        with self.assertRaises(ValueError):
            verify_output_digests(self.doc, [self.row, self.row])

    def test_reject_changed_terminal(self):
        for field, value in (("job_id", "other"), ("input_preprocess", "scripts_disabled"),
                             ("pdf_print_method", False), ("bytes", 12001), ("pdf_page_count", 2)):
            row = copy.deepcopy(self.row)
            row["result"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_output_digests(self.doc, [row])
