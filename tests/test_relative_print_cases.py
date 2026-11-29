import unittest

from linked_print import verify_relative_cases


class RelativePrintCases(unittest.TestCase):
    def setUp(self):
        self.job = "00112233-4455-6677-8899-aabbccddeeff"
        self.doc = dict(input="bundle/inputs/a.hwpx", pdf="bundle/pdf/a.pdf", print_job=self.job,
                        pages=2, source_sha256="1"*64, pdf_sha256="2"*64, hancom="2020",
                        compat="2022", reference_evidence="bundle/provenance.json")
        self.result = dict(engine="2020", engine_profile="2020", hancom_version="11.0.0.9136",
                           backend="hwp-managed-direct-dll-host", pdf_print_method=0,
                           pdf_output_mode="hancom2020_pdf_driver_one_up", input_preprocess="none")
        self.case = dict(input="inputs/a.hwpx", pdf="pdf/a.pdf", job_id=self.job, pages=2,
                         input_sha256="1"*64, pdf_sha256="2"*64, print=self.result)

    def test_paths_hashes_and_job_identify_one_case(self):
        verify_relative_cases(self.doc, {"cases": [self.case]})
        for change in (dict(input_sha256="3"*64), dict(pdf_sha256="4"*64), dict(pdf="other/a.pdf"),
                       dict(job_id="different"), dict(input="other/a.hwpx"), dict(pages=True), dict(pages=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_relative_cases(self.doc, {"cases": [dict(self.case, **change)]})
        for duplicate in (dict(input="inputs/b.hwpx"), dict(job_id="different")):
            with self.subTest(duplicate=duplicate), self.assertRaises(ValueError):
                verify_relative_cases(self.doc, {"cases": [self.case, dict(self.case, **duplicate)]})
        for path in ("bundle/../inputs/a.hwpx", "/bundle/inputs/a.hwpx", "other/inputs/a.hwpx", "bundle/inputs/a.hwp"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify_relative_cases(dict(self.doc, input=path), {"cases": [self.case]})

    def test_original_input_and_print_contract(self):
        for change in (dict(input_preprocess="scripts_disabled"), dict(pdf_print_method=False),
                       dict(engine_profile="2024"), dict(pdf_output_mode="export"), dict(status="failed"),
                       dict(backend="unknown"), dict(hancom_version="unknown")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_relative_cases(self.doc, {"cases": [dict(self.case, print=dict(self.result, **change))]})
