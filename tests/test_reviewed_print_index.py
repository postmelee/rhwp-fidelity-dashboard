import csv
from hashlib import sha256
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from linked_print import verify_indexed_review_print


class ReviewedPrintIndexTest(unittest.TestCase):
    def test_job_and_preserved_assets_must_identify_the_same_print(self):
        source_bytes, pdf_bytes = b"original bytes", b"reference bytes"
        source_hash, pdf_hash = (sha256(raw).hexdigest() for raw in (source_bytes, pdf_bytes))
        job = "6bef4e6b-8a06-463e-8c09-539211ad7a25"
        source, pdf = "samples/example.hwp", "pdf/index/example.pdf"
        note_path = "review/README.md"
        mode = "hancom2020_pdf_driver_one_up"
        note = (
            f"같은 원본에서 실제 한컴2020 runtime11.0.0.9136/PrintMethod0/{mode}, "
            f"job `{job}` success로 생성한2쪽 PDF다.\n"
            f"| [copy.hwp](copy.hwp) | `{source}` | `{source_hash}` |\n"
            f"| [copy.pdf](copy.pdf) | `{pdf}` | `{pdf_hash}` |\n"
        ).encode()
        assets = {source: source_bytes, pdf: pdf_bytes, note_path: note,
                  "review/copy.hwp": source_bytes, "review/copy.pdf": pdf_bytes}
        paper = {"Creator": "Hwp 2020 0.0.0.0", "Producer": "Hancom PDF 1.3.0.550"}
        doc = dict(input=source, pdf=pdf, pages=2, source_sha256=source_hash, pdf_sha256=pdf_hash,
                   pdf_bytes=len(pdf_bytes), hancom="2020", hancom_version="11.0.0.9136",
                   compat="2022", print_job=job, print_mode=mode, input_preprocess="not recorded",
                   print_note=note_path, print_note_sha256=sha256(note).hexdigest(),
                   reference_evidence="pdf/index/references.tsv", reference_revision="rev")
        row = dict(input=source, input_sha256=source_hash, input_integrity="matched",
                   pdf="example.pdf", pdf_sha256=pdf_hash, pages="2", bytes=str(len(pdf_bytes)),
                   engine="2020", job_id=job, job_status="succeeded", print_method="0",
                   creator=paper["Creator"], producer=paper["Producer"])

        def verify(doc, *records):
            text = StringIO()
            writer = csv.DictWriter(text, fieldnames=list(row), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
            verify_indexed_review_print(doc, text.getvalue().encode(), lambda rev, name: assets[name])

        open_pdf = MagicMock()
        with (
            patch("indexed_print.layout_source", return_value="2022"),
            patch.dict("sys.modules", {"pypdfium2": SimpleNamespace(PdfDocument=open_pdf)}),
        ):
            page = open_pdf.return_value.__enter__.return_value
            page.__len__.return_value = 2
            page.get_metadata_value.side_effect = paper.__getitem__
            verify(doc, row)
            for record in (dict(row, print_method="1"), dict(row, input="samples/other.hwp"),
                           dict(row, pdf_sha256=source_hash)):
                with self.subTest(record=record), self.assertRaises(ValueError):
                    verify(doc, record)
            with self.assertRaises(ValueError):
                verify(doc, row, row)
            with self.assertRaises(ValueError):
                verify(dict(doc, hancom_version="11.0.0.0000"), row)
            assets["review/copy.pdf"] = b"different bytes"
            with self.assertRaises(ValueError):
                verify(doc, row)
