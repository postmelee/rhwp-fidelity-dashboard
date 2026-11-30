import json
import unittest
from unittest.mock import patch

from core import digest
from linked_print import verify_text_control


class TextControlTest(unittest.TestCase):
    def setUp(self):
        self.assets = {"samples/test.hwpx": b"source", "pdf/test.pdf": b"pdf"}
        self.job = "872c3bff-1360-4070-be64-299b46fe1882"
        self.doc = dict(input="samples/test.hwpx", pdf="pdf/test.pdf", source_sha256=digest(b"source"),
                        pdf_sha256=digest(b"pdf"), pdf_bytes=3, pages=1, compat="2022", print_job=self.job,
                        reference_revision="a"*40, reference_evidence="evidence/source.json")

    def verify(self, raw):
        with patch("indexed_print.count_pdf_pages", return_value=1), patch("indexed_print.layout_source", return_value="2022"):
            verify_text_control(self.doc, raw, lambda revision, path: self.assets[path])

    def test_tracking_job_and_paths(self):
        note = "- 입력: `samples/test.hwpx`.\n- 기준: `pdf/test.pdf`, 한글 2024 `13.0.0.3901`의 실제 Print 출력.\n"
        self.assets["evidence/README.md"] = note.encode()
        self.doc.update(reference_archive="linked-print-tracking-v1", hancom="2024", print_note_sha256=digest(note.encode()))
        job = dict(version="13.0.0.3901", job=self.job, inputPreprocess="none", pdfPrintMethod=0,
                   pdfOutputMode="frame_print_to_pdf_ex_one_up")
        files = {"test.hwpx": self.doc["source_sha256"], "test.pdf": self.doc["pdf_sha256"]}
        self.verify(json.dumps(dict(hancom=job, inputs=files)).encode())
        for field, wrong in (("pdfPrintMethod", False), ("inputPreprocess", "scripts_disabled"), ("job", "another")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(json.dumps(dict(hancom=dict(job, **{field: wrong}), inputs=files)).encode())

    def test_cover_jobs_match_the_source_hash_and_print_section(self):
        source = "tests/fixtures/issue8957/cover-linked.hwpx"
        pdf = "pdf/issue8957/cover-linked-2024.pdf"
        self.assets[source] = b"source"
        self.assets[pdf] = b"pdf"
        note = ("한글 2024 `13.0.0.3901`의 독립 Print\n## 입력과 독립 기준\n"
                "기준 PDF는 `pdf/issue8957/cover-{linked,regular,mixed-images}-2024.pdf`다.")
        stage = ("\n### 독립 대조 입력과 Print 출처\n"
                 f"| 굵게 표지 | `{self.doc['source_sha256']}` | `{self.job}` |\n"
                 "한컴 제품은 `13.0.0.3901`, 실행은 `pdf_print_method=0`,\n"
                 "`pdf_output_mode=frame_print_to_pdf_ex_one_up`, 전처리 `none`이다. 각각 1쪽이다.")
        self.assets["evidence/README.md"] = note.encode()
        self.doc.update(input=source, pdf=pdf, reference_archive="linked-print-covers-v1", hancom="2024",
                        print_note_sha256=digest(note.encode()), print_job_note="stage.md")
        raw = json.dumps({"inputs": {source: digest(b"source"), pdf: digest(b"pdf")}}).encode()
        for valid, text in [(True, stage), (False, stage.replace(self.job, "other")),
                            (False, stage.replace("전처리 `none`", "전처리 변경")),
                            (False, stage + f"\n| 다른 원본 | `{digest(b'other')}` | `{self.job}` |")]:
            self.assets["stage.md"] = text.encode()
            self.doc["print_job_note_sha256"] = digest(text.encode())
            with self.subTest(valid=valid, text=text):
                if valid:
                    self.verify(raw)
                else:
                    with self.assertRaises(ValueError):
                        self.verify(raw)

    def test_ime_job_belongs_to_same_input(self):
        self.doc.update(reference_archive="linked-print-ime-note-v1", hancom="2020")
        first = f"- 입력: [`test.hwpx`](../samples/test.hwpx), 6 bytes,\n  SHA-256 `{self.doc['source_sha256']}`."
        second = (f"- 독립 기준: [`test.pdf`](../pdf/test.pdf), 3 bytes,\n  SHA-256 `{self.doc['pdf_sha256']}`.\n"
                  f"  job `{self.job}`, Hancom `11.0.0.9136`, 전처리 없음,\n"
                  "  `pdf_print_method=0` / `hancom2020_pdf_driver_one_up`, 전체 1쪽이다.")
        self.verify((first + "\n" + second).encode())
        for separator in ("\n## Other\n", "\n- 입력: other.hwpx\n"):
            with self.subTest(separator=separator), self.assertRaises(ValueError):
                self.verify((first + separator + second).encode())
