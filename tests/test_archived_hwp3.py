import csv
import io
import json
import unittest
from pathlib import Path
import sys
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preserved_print import verify_archived_hwp3


class LegacyPrintTests(unittest.TestCase):
    def setUp(self):
        self.source = b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05" + b"payload"
        self.doc = dict(input="samples/old.hwp", pdf="pdf/old.pdf", source_sha256=sha256(self.source).hexdigest(),
                        pdf_sha256="a"*64, hancom="2020", compat="2022", pages=2, reference_revision="b"*40,
                        print_job="00112233-4455-6677-8899-aabbccddeeff", layout_evidence="archive/summary.tsv")
        self.receipt = dict(input=self.doc["input"], pdf=self.doc["pdf"], input_sha256=self.doc["source_sha256"],
                            pdf_sha256=self.doc["pdf_sha256"], job_id=self.doc["print_job"], engine="2020",
                            hancom_version="11.0.0.9136", pdf_output_mode="hancom2020_pdf_driver_one_up",
                            pdf_print_method=0, pdf_page_count=2, scope="원본 무변경, 원본 용지·방향, 전쪽 한 쪽씩 Print")
        self.row = {k:self.receipt[k] for k in ("input", "pdf", "input_sha256", "pdf_sha256")}
        self.row.update(executed_input=self.doc["input"], executed_pdf=self.doc["pdf"], compat="2022", pages="2")

    def verify(self, rows, **receipt_changes):
        table = io.StringIO()
        writer = csv.DictWriter(table, self.row.keys(), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
        data = table.getvalue().encode()
        assets = {self.doc["input"]:self.source, self.doc["layout_evidence"]:data}
        doc = dict(self.doc, layout_evidence_sha256=sha256(data).hexdigest())
        verify_archived_hwp3(doc, json.dumps(dict(self.receipt, **receipt_changes)).encode(),
                             lambda revision, path: assets[path])

    def test_requires_unmodified_original_and_explicit_layout_for_the_same_files(self):
        self.verify([self.row])
        for change in (dict(executed_input="samples/resaved.hwp"), dict(executed_pdf="pdf/different.pdf"),
                       dict(input_sha256="0"*64), dict(compat="2024"), dict(pages="1")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify([dict(self.row, **change)])
        with self.assertRaises(ValueError):
            self.verify([self.row, self.row])
        for change in (dict(scope=""), dict(pdf_print_method=False), dict(pdf_page_count=True),
                       dict(input_preprocess="scripts_disabled"), dict(pdf_sha256="0"*64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify([self.row], **change)

    def test_rejects_other_format_even_when_its_bytes_match_the_declared_hash(self):
        self.source=b"PK" + self.source
        sha=sha256(self.source).hexdigest()
        self.doc["source_sha256"]=self.receipt["input_sha256"]=self.row["input_sha256"]=sha
        with self.assertRaisesRegex(ValueError, "signature"):
            self.verify([self.row])
