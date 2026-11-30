import csv
import io
import json
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from receipt_cohort import contract
from preserved_print import verify_original_print_jobs, verify_preserved_print


class OriginalJobTest(unittest.TestCase):
    def test_original_note_receipt_and_pair_must_agree(self):
        source = "samples/port.hwp"
        note = ("- 원본: `samples/port.hwp`\n"
                "원본 HWP를 변경하지 않고 MCP의 start → status → download로 출력했다.\n"
                "한컴 2020 11.0.0.9136, `pdf_print_method: 0`, `hancom2020_pdf_driver_one_up`")
        data = note.encode()
        doc = dict(input=source, source_sha256="a"*64, pdf="pdf/batch/port.pdf", pdf_sha256="b"*64,
                   pages=1, hancom="2020", compat="2022", print_job="58111376-53ac-4ad2-9712-08d0f193df62",
                   reference_revision="c"*40, reference_evidence="pdf/batch/print-provenance.json",
                   print_note="pdf/batch/README.md", print_note_sha256=sha256(data).hexdigest())
        row = dict(input=source, input_sha256=doc["source_sha256"], pdf=doc["pdf"],
                   pdf_sha256=doc["pdf_sha256"], pages=1, job_id=doc["print_job"],
                   print=dict(engine="2020", hancom_version="11.0.0.9136", pdf_print_method=0,
                              pdf_output_mode="hancom2020_pdf_driver_one_up"))
        def read(rev, path):
            self.assertEqual((rev, path), (doc["reference_revision"], doc["print_note"]))
            return data
        verify_original_print_jobs(doc, [row], read)
        for rows, item in (([row, row], doc), ([dict(row, pdf_sha256="d"*64)], doc),
                           ([dict(row, print=dict(row["print"], preprocess="scripts_disabled"))], doc),
                           ([row], dict(doc, compat="2024")), ([row], dict(doc, print_note_sha256="0"*64))):
            with self.assertRaises(ValueError):
                verify_original_print_jobs(item, rows, read)
        flat = dict(key="port", completed_at="2026-10-24T08:51:38.275Z", pdf_page_count=1,
                    input=source, input_sha256=doc["source_sha256"], pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"],
                    job_id=doc["print_job"], **row["print"])
        flat_note = ("원본 입력을 변경하지 않고 공식 MCP의 한컴 2020 엔진 11.0.0.9136에서 "
                     "Print method 0(1-up)으로 전체 출력했다. [provenance.json](provenance.json)").encode()
        flat_doc = dict(doc, reference_evidence="pdf/batch/provenance.json", print_note_sha256=sha256(flat_note).hexdigest())
        verify_original_print_jobs(flat_doc, {"records": [flat]}, lambda rev, path: flat_note)
        for changed in (dict(flat, input_preprocess="changed"), dict(flat, pdf_page_count=True)):
            with self.assertRaises(ValueError):
                verify_original_print_jobs(flat_doc, {"records": [changed]}, lambda rev, path: flat_note)
        data = data.replace(source.encode(), b"samples/other.hwp")
        with self.assertRaisesRegex(ValueError, "explicit unchanged-input"):
            verify_original_print_jobs(dict(doc, print_note_sha256=sha256(data).hexdigest()), [row], read)


class PreservedInputTest(unittest.TestCase):
    def setUp(self):
        self.doc = dict(input="archive/inputs/176.hwpx", source_sha256="a"*64,
                        pdf="archive/inputs/176.pdf", pdf_sha256="b"*64, pages=3, hancom="2020",
                        reference_evidence="archive/api-independent-print.json", reference_revision="c"*40,
                        reference_archive="preserved-input-print-v1", render_basename="edited.hwpx", id="preserved")
        self.job = dict(key="edited", scope_index=176, input_sha256="a"*64, pdf_sha256="b"*64,
                        pdf="inputs/176.pdf", engine="2020", hancom_version="11.0.0.9136",
                        job_id="58111376-53ac-4ad2-9712-08d0f193df62", pdf_page_count=3,
                        pdf_print_method=0, input_preprocess="none", pdf_output_mode="hancom2020_pdf_driver_one_up")
        self.rows = [dict(key="edited", scope_index="176", input_sha256="a"*64, pdf_sha256="b"*64,
                          pdf=self.doc["pdf"], preserved_input="inputs/176.hwpx", candidate_pages="3",
                          backend=b, input_at_execution="/original/edited.hwpx") for b in ("native","wasm")]

    def verify(self, **kwargs):
        table = io.StringIO()
        writer = csv.DictWriter(table, list(self.rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(self.rows)
        raw = table.getvalue().encode()
        self.doc["condition_index_sha256"] = sha256(raw).hexdigest()
        archive = dict(schema="rhwp-independent-print-evidence-v1", records=[self.job])
        verify_preserved_print(dict(self.doc, **kwargs), json.dumps(archive), lambda rev, path: raw)

    def test_bind_archived_source_and_keep_render_name(self):
        self.verify()
        self.job["pdf"] = self.doc["pdf"]
        self.verify()
        _, docs = contract(dict(corpus_sha="c"*40, documents=[self.doc], receipt="receipt.json"))
        self.assertTrue(docs[0]["document"]["source"].endswith("/archive/inputs/176.hwpx"))
        self.assertTrue(docs[0]["document"]["path"].endswith("/edited.hwpx"))

    def test_reject_changed_evidence_and_ambiguous_pair(self):
        for changes in ({"condition_index_sha256":"0"*64}, {"render_basename":"176.hwpx"},
                        {"pdf_sha256":"0"*64}, {"input":"archive/inputs/177.hwpx"}, {"pages":2}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.verify(**changes)
        self.rows[1]["backend"] = "native"
        with self.assertRaises(ValueError):
            self.verify()

    def test_reject_export_preprocessing_and_boolean_print_method(self):
        for key, value in (("pdf_output_mode","export"),("input_preprocess","patched"),("pdf_print_method",False)):
            with self.subTest(key=key):
                old = self.job[key]
                self.job[key] = value
                with self.assertRaises(ValueError):
                    self.verify()
                self.job[key] = old
