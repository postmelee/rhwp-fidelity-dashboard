import copy
from pathlib import Path
import unittest

from linked_print import verify_linked_hwpx
from receipt_cohort import contract


class LinkedHwpxJobs(unittest.TestCase):
    def setUp(self):
        self.pair = dict(key="eq", input="samples/saved.hwpx", input_sha256="1"*64,
                         pdf="pdf/eq.pdf", pdf_sha256="2"*64)
        self.doc = dict(id="case", input=self.pair["input"], source_sha256=self.pair["input_sha256"],
                        pdf=self.pair["pdf"], pdf_sha256=self.pair["pdf_sha256"], pages=2, hancom="2020",
                        compat="2022", print_job="00112233-4455-6677-8899-aabbccddeeff",
                        reference_archive="linked-print-keyed-hwpx-v1", render_basename="printed.hwpx")
        self.conditions = dict(engine="2020", hancom_version="11.0.0.9136", input_preprocess="none",
                               pdf_output_mode="hancom2020_pdf_driver_one_up", pdf_print_method=0)
        self.result = dict(self.conditions, engine_profile="2020", input_format="hwpx", format="pdf",
                           backend="hwp-managed-direct-dll-host", pdf_page_count=2)
        self.job = dict(key="eq", input_sha256=self.pair["input_sha256"], pdf_sha256=self.pair["pdf_sha256"],
                        job_id=self.doc["print_job"], result=self.result)
        self.runs = [dict(backend=backend, key="eq", command=["sweep", "--file-target", "eq",
                                                              "/old/printed.hwpx", "/old/eq.pdf"])
                     for backend in ("native", "wasm")]
        self.archive = dict(pairs=[self.pair], hancom_print_contracts=[self.job], scores=self.runs)

    def test_separate_contract_rechecks_job_membership_and_both_digests(self):
        verify_linked_hwpx(self.doc, self.archive)
        for field, value in (("key", "other"), ("input_sha256", "3"*64), ("pdf_sha256", "4"*64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_linked_hwpx(self.doc, {**self.archive, "hancom_print_contracts": [dict(self.job, **{field:value})]})
        for extra in (self.job, dict(self.job, key="other")):
            with self.assertRaises(ValueError):
                verify_linked_hwpx(self.doc, {**self.archive, "hancom_print_contracts": [self.job, extra]})
        with self.assertRaises(ValueError):
            verify_linked_hwpx(self.doc, {**self.archive, "pairs":[self.pair, dict(self.pair, input="other.hwpx")]})
        for change in (dict(pdf="different.pdf"), dict(source_sha256="3"*64), dict(pages=True),
                       dict(compat="2022", print_job="00112233-4455-6677-8899-aabbccddee00")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_linked_hwpx(dict(self.doc, **change), self.archive)

    def test_result_fields_and_both_recorded_source_basenames(self):
        for field, value in (("pdf_print_method", False), ("pdf_output_mode", "SaveAs"), ("input_format", "hwp"),
                             ("input_preprocess", "scripts_disabled"), ("engine_profile", "2024"),
                             ("hancom_version", "13.0.0.3901"), ("pdf_page_count", 1), ("status", "failed")):
            archive = copy.deepcopy(self.archive)
            archive["hancom_print_contracts"][0]["result"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_linked_hwpx(self.doc, archive)
        archive = copy.deepcopy(self.archive)
        archive["scores"][1]["command"][3] = "/old/other.hwpx"
        with self.assertRaises(ValueError):
            verify_linked_hwpx(self.doc, archive)
        config = dict(corpus_sha="a"*40, receipt="fixture.json", documents=[self.doc])
        _, docs = contract(config)
        source = docs[0]["document"]
        self.assertEqual(Path(source["path"]).name, "printed.hwpx")
        self.assertTrue(source["source"].endswith("/samples/saved.hwpx"))
        self.assertEqual(source["sha256"], self.doc["source_sha256"])
        with self.assertRaises(ValueError):
            contract({**config, "documents": [dict(self.doc, render_basename="../elsewhere.hwpx")]})

    def test_inline_print_record_requires_both_file_identities_and_reference_extent(self):
        doc = dict(self.doc, reference_archive="linked-print-rows-hwpx-v1")
        del doc["render_basename"]
        runs = [dict(r, **self.pair, role="candidate", reference_pages=2,
                     command=["sweep", "--file-target", "eq", "/old/saved.hwpx", "/old/eq.pdf"])
                for r in self.runs]
        record = dict(self.pair, job_id=doc["print_job"], print=self.conditions)
        archive = dict(prints=[record], records=runs, compat="2022")
        verify_linked_hwpx(doc, archive)
        for change in (dict(reference_pages=3), dict(input_sha256="4"*64), dict(pdf="another.pdf")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_linked_hwpx(doc, dict(archive, records=[runs[0], dict(runs[1], **change)]))
        with self.assertRaises(ValueError):
            verify_linked_hwpx(doc, dict(archive, prints=[record, dict(record, input="other.hwpx")]))
