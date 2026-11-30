import copy
from pathlib import Path
import unittest

from linked_print import verify_source_contract
from receipt_cohort import contract


class SourceContractPrint(unittest.TestCase):
    def setUp(self):
        self.doc = dict(
            id="case", input="tests/fixtures/held.hwpx", source_sha256="1" * 64,
            pdf="pdf/independent.pdf", pdf_sha256="2" * 64,
            pages=1, hancom="2020", compat="2022", render_basename="original.hwpx",
            reference_archive="linked-print-source-contract-v1",
            print_job="00112233-4455-6677-8899-aabbccddeeff",
        )
        record = dict(
            key="fixture", input=self.doc["input"], input_sha256=self.doc["source_sha256"],
            pdf=self.doc["pdf"], pdf_sha256=self.doc["pdf_sha256"], whole_pages=1,
            captures=[
                dict(backend=backend, provenance=dict(
                    hwp=dict(path="output/original.hwpx", sha256=self.doc["source_sha256"]),
                    pdf=dict(sha256=self.doc["pdf_sha256"]), comparison_profile="print", layout_generation="2022",
                ))
                for backend in ("native", "wasm")
            ],
        )
        job = dict(
            key=record["key"], job_id=self.doc["print_job"],
            input_sha256=record["input_sha256"], pdf_sha256=record["pdf_sha256"],
            print=dict(engine="2020", engine_profile="2020", hancom_version="11.0.0.9136",
                       input_preprocess="none", pdf_output_mode="hancom2020_pdf_driver_one_up",
                       pdf_print_method=0, backend="hwp-managed-direct-dll-host",
                       input_format="hwpx", format="pdf", pdf_page_count=1),
        )
        self.archive = dict(records=[record], source_contract_print_provenance=[job])

    def test_pinned_path_is_fetched_and_historical_basename_is_rendered(self):
        verify_source_contract(self.doc, self.archive)
        _, docs = contract(dict(corpus_sha="a" * 40, receipt="fixture.json", documents=[self.doc]))
        source = docs[0]["document"]
        self.assertEqual(Path(source["path"]).name, "original.hwpx")
        self.assertTrue(source["source"].endswith("/tests/fixtures/held.hwpx"))

    def test_ambiguous_job_or_different_hash_does_not_confirm_print(self):
        for field, value in (("key", "other"), ("input_sha256", "3" * 64), ("pdf_sha256", "4" * 64)):
            archive = copy.deepcopy(self.archive)
            archive["source_contract_print_provenance"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_source_contract(self.doc, archive)
        archive = copy.deepcopy(self.archive)
        jobs = archive["source_contract_print_provenance"]
        jobs.append(dict(jobs[0], key="unrelated"))
        with self.assertRaises(ValueError):
            verify_source_contract(self.doc, archive)

    def test_preprocessing_saveas_or_wrong_scope_does_not_confirm_print(self):
        for field, value in (("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                             ("pdf_output_mode", "SaveAs"), ("pdf_page_count", 2)):
            archive = copy.deepcopy(self.archive)
            archive["source_contract_print_provenance"][0]["print"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_source_contract(self.doc, archive)
        for field, value in (("hwp", dict(path="other.hwpx", sha256=self.doc["source_sha256"])),
                             ("layout_generation", "2024")):
            archive = copy.deepcopy(self.archive)
            archive["records"][0]["captures"][1]["provenance"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_source_contract(self.doc, archive)
