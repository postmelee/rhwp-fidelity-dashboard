import unittest
from copy import deepcopy
from archived_print_leads import verify_layout_row


class LayoutPrintRows(unittest.TestCase):
    def setUp(self):
        self.doc = dict(input="samples/doc.hwpx", pdf="mydocs/pr/assets/run/doc.pdf", print_job="ab123456-1234-1234-1234-123456781234",
                        source_sha256="1"*64, pdf_sha256="2"*64, hancom="2020", pages=1,
                        reference_evidence="mydocs/pr/assets/run/provenance.json")
        self.run = dict(command=["sweep", "--file-target", "doc", "/tmp/original/doc.hwpx", "doc.pdf"], pages=[{"page": "1"}])
        self.case = dict(source="../../../../samples/doc.hwpx", source_sha256="1"*64, pdf="doc.pdf", pdf_sha256="2"*64,
                         print=dict(engine="2020", input_preprocess="none", hancom_version="11.0.0.9136",
                                    job_id=self.doc["print_job"], pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up"),
                         backends={"native": deepcopy(self.run), "wasm": deepcopy(self.run)})

    def test_archive_relative_pair_and_ordered_scope(self):
        verify_layout_row(self.doc, {"sources": [self.case]})

    def test_refuse_failed_or_ambiguous_archive(self):
        with self.assertRaises(ValueError):
            verify_layout_row(self.doc, {"sources": [dict(self.case, status="failed")]})
        for other in ("records", "fixtures"):
            with self.subTest(other=other), self.assertRaises(ValueError):
                verify_layout_row(self.doc, {"sources": [self.case], other: []})

    def test_direct_print_job_and_no_prior_pixel_scores(self):
        job = self.case["print"].copy()
        job["pdf_page_count"] = 1
        row = dict(input=self.doc["input"], input_sha256="1"*64, pdf=self.doc["pdf"], pdf_sha256="2"*64,
                   job_id=job.pop("job_id"), print=job)
        verify_layout_row(self.doc, {"records": [row]})
        with self.assertRaises(ValueError):
            verify_layout_row(self.doc, {"records": [row, dict(row, input="samples/other.hwpx")]})

    def test_mismatched_conditions_or_file_identity(self):
        for field, val in [("pdf_print_method", False), ("status", "failed"), ("terminal_status", "cancelled"), ("result_status", "failed"), ("input_preprocess", "scripts_disabled"),
                           ("preprocess", "script"), ("pdf_page_count", 2), ("pdf_output_mode", "SaveAs")]:
            case = deepcopy(self.case)
            case["print"][field] = val
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_layout_row(self.doc, {"sources": [case]})
        for field, val in [("input", "samples/other.hwpx"), ("pdf", "elsewhere/doc.pdf"),
                           ("source_sha256", "3"*64), ("pdf_sha256", "3"*64)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_layout_row(dict(self.doc, **{field: val}), {"sources": [self.case]})

    def test_incomplete_page_list_and_changed_render_basename(self):
        for field, val in [("pages", [{"page": "2"}]), ("command", ["--file-target", "doc", "other.hwpx"])]:
            case = deepcopy(self.case)
            case["backends"]["native"][field] = val
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_layout_row(self.doc, {"cases": {"one": case}})
