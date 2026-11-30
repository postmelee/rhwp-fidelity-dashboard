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

    def test_measurements_bind_original_name_and_extent_without_importing_scores(self):
        from receipt_cohort import contract

        doc = dict(self.doc, reference_archive="linked-print-measured-cases-v1", render_basename="original.hwpx",
                   reference_revision="a"*40, id="case")
        cmd = ["sweep", "--file-target", "case", "/work/original.hwpx", "/work/output.pdf", "--compat", "2022"]
        runs = [dict(backend=k, pages=2, executed_command=list(cmd)) for k in ("native", "wasm")]
        case = dict(self.case, label="case", print=dict(self.result, pdf_page_count=2), measurements=runs)
        del case["pages"]
        del case["print"]["backend"], case["print"]["engine_profile"]
        def verify(row, config=doc):
            verify_relative_cases(config, dict(compat="2022", cases=[row]))
        verify(case)
        config = dict(corpus_sha="a"*40, receipt="base.json", documents=[doc])
        _, docs = contract(config)
        self.assertTrue(docs[0]["document"]["path"].endswith("/original.hwpx"))
        self.assertTrue(docs[0]["document"]["source"].endswith("/bundle/inputs/a.hwpx"))
        for change in (dict(pdf_page_count=True), dict(pdf_page_count=3), dict(backend="other"),
                       dict(engine_profile="2024"), dict(input_preprocess="scripts_disabled")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify(dict(case, print=dict(case["print"], **change)))
        for changed in (dict(backend="native"), dict(pages=1), dict(executed_command=cmd[:-1]),
                        dict(executed_command=[v.replace("original.hwpx", "other.hwpx") for v in cmd])):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify(dict(case, measurements=[runs[0], dict(runs[1], **changed)]))
        with self.assertRaises(ValueError):
            verify(case, dict(doc, render_basename="a.hwpx"))
