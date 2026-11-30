import unittest

from core import digest
from linked_print import verify_linked_print


class LinkedPrintTest(unittest.TestCase):
    def test_original_print_note_rejects_changed_or_ambiguous_attestation(self):
        from unittest.mock import patch

        doc = dict(input="samples/one.hwpx", pdf="pdf/one.pdf", hancom="2020", compat="2022",
                   print_job="00112233-4455-6677-8899-aabbccddeeff", pages=2, reference_revision="rev",
                   reference_archive="linked-print-original-note-v1", source_sha256=digest(b"source"),
                   pdf_sha256=digest(b"pdf"))
        note = (f"- 원본: `samples/one.hwpx`, SHA256 `{doc['source_sha256']}`. "
                f"고정 upstream base `{'a' * 40}`에도 같은 바이트다.\n"
                f"- 기준: `pdf/one.pdf`, SHA256 `{doc['pdf_sha256']}`,2쪽.\n"
                f"- 실제 출력: Hancom2020 `11.0.0.9136`, managed direct DLL, PrintMethod0, 한 쪽씩 인쇄, "
                f"원본 용지/방향 유지, 전처리 없음. job `{doc['print_job']}`.")
        assets = {"samples/one.hwpx": b"source", "pdf/one.pdf": b"pdf"}

        def check(text):
            verify_linked_print(doc, text.encode(), lambda rev, path: assets[path])

        with patch("indexed_print.layout_source", return_value="2022"), patch("indexed_print.count_pdf_pages", return_value=2):
            check(note)
            for original, replacement in (("one.hwpx", "two.hwpx"), ("one.pdf", "two.pdf"),
                                          ("2쪽", "1쪽"), (doc["print_job"], "another-job"),
                                          ("11.0.0.9136", "different"), ("전처리 없음", "전처리 적용")):
                with self.subTest(original=original), self.assertRaises(ValueError):
                    check(note.replace(original, replacement))
            with self.assertRaises(ValueError):
                check(note + "\n" + note)
            assets["pdf/one.pdf"] = b"other"
            with self.assertRaises(ValueError):
                check(note)

    def test_the_four_files_and_job_belong_to_the_same_pair(self):
        job = "00112233-4455-6677-8899-aabbccddeeff"
        table = ("input_format\tjob_id\tengine\thancom_version\tinput_preprocess\tpdf_print_method\tpdf_output_mode\tpages\n"
                 f"hwpx\t{job}\t2024\t13.0.0.3901\tnone\t0\tframe_print_to_pdf_ex_one_up\t2\n").encode()
        note = "| [HWPX](one.hwpx) | [한컴2024 PDF](one.pdf) | scores |".encode()
        files = ("file\tsha256\n" + f"README.md\t{digest(note)}\nprint.tsv\t{digest(table)}\n"
                 + f"one.hwpx\t{'1' * 64}\none.pdf\t{'2' * 64}\n").encode()
        data = {"example/README.md": note, "example/files.tsv": files}
        doc = dict(reference_evidence="example/print.tsv", print_job=job, pages=2, hancom="2024",
                   input="example/one.hwpx", pdf="example/one.pdf", source_sha256="1"*64, pdf_sha256="2"*64,
                   reference_revision="rev", print_note_sha256=digest(note), print_note="example/README.md",
                   reference_archive="linked-print-files-v1", file_table_sha256=digest(files))
        def check(doc, table):
            verify_linked_print(doc, table, lambda rev, path: data[path])
        check(doc, table)
        for change in (dict(pdf="example/other.pdf"), dict(source_sha256="9"*64),
                       dict(pages=1), dict(print_note_sha256="5"*64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(dict(doc, **change), table)
        with self.assertRaises(ValueError):
            check(doc, table.replace(b"none", b"scripts_disabled"))

    def test_review_must_attest_both_hashes_and_conditions_for_the_same_job(self):
        job = "00112233-4455-6677-8899-aabbccddeeff"
        src, pdf = "1"*64, "2"*64
        doc = dict(reference_evidence="pdf/references.tsv", print_job=job, pages=4, hancom="2020",
                   input="samples/a.hwp", pdf="pdf/a.pdf", source_sha256=src, pdf_sha256=pdf,
                   reference_revision="rev", print_note="review.md", reference_archive="linked-print-review-v1")
        table = ("job_id\tinput\tpdf\tinput_sha256\tpdf_sha256\tinput_integrity\tjob_status\tengine\tprint_method\tpages\n"
                 f"{job}\tsamples/a.hwp\ta.pdf\t{src}\t{pdf}\tmatched\tsucceeded\t2020\t0\t4\n").encode()
        note = (f"actual job `{job}` runtime11.0.0.9136/PrintMethod0/1-up/전4쪽/input preprocess없음 "
                f"원본 SHA `{src}` PDF SHA `{pdf}`")
        def check(text):
            raw = text.encode()
            verify_linked_print(dict(doc, print_note_sha256=digest(raw)), table, lambda rev, path: raw)
        check(note)
        for text in (note.replace(" PDF SHA", "\nPDF SHA"), note.replace("없음", "변경"), note.replace(job, "other")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                check(text)
