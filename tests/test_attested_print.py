import json
import unittest

from core import digest
from linked_print import verify_linked_print


class AttestedPrintTest(unittest.TestCase):
    def test_job_identity_pdf_and_original_input_note_must_agree(self):
        pdf = b"held PDF"
        note = ("현재 원본을 바꾸지 않고 MCP client0.9.0의 실제 한컴2020 engine에서 출력했다.\n"
                "두 job의 succeeded와 다운로드 exit0을 확인했다. [출처 원장](provenance.json)\n"
                "- [Print](one.pdf): 입력은\n  `samples/one.hwp`다.").encode()
        job = "00112233-4455-6677-8899-aabbccddeeff"
        doc = dict(input="samples/one.hwp", pdf="pdf/one.pdf", source_sha256="1" * 64, pdf_sha256=digest(pdf),
                   pages=1, hancom="2020", reference_archive="linked-print-attested-conversion-v1", print_job=job,
                   reference_revision="rev", reference_evidence="pdf/provenance.json", print_note="pdf/README.md")
        row = dict(input=doc["input"], input_sha256=doc["source_sha256"], pdf="one.pdf", pdf_sha256=digest(pdf),
                   bytes=len(pdf), conversion=dict(job_id=job, status="success", engine="2020", engine_profile="2020",
                   hancom_version="11.0.0.9136", backend="hwp-managed-direct-dll-host", input_format="hwp",
                   pdf_page_count=1, logical_page_count=None, pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up"))

        def verify(records, notes=note):
            files = {"pdf/README.md": notes, "pdf/one.pdf": pdf}
            verify_linked_print(dict(doc, print_note_sha256=digest(notes)), json.dumps(records).encode(),
                                lambda rev, path: files[path])

        verify([row])
        for change in (dict(bytes=99), dict(input="samples/other.hwp"), dict(pdf_sha256="0" * 64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify([dict(row, **change)])
        for change in (dict(pdf_print_method=False), dict(pdf_output_mode="export"), dict(input_preprocess="modified")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify([dict(row, conversion=dict(row["conversion"], **change))])
        with self.assertRaises(ValueError):
            verify([row, dict(row, input="samples/other.hwp")])
        with self.assertRaises(ValueError):
            verify([row], note.replace(b"samples/one.hwp", b"samples/other.hwp"))
