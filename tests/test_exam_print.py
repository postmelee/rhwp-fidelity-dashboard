import unittest

from linked_print import verify_exam_print_section


class ExamPrintSectionTest(unittest.TestCase):
    def test_file_links_and_job_must_belong_to_one_section(self):
        job = "00112233-4455-6677-8899-aabbccddeeff"
        source_sha, pdf_sha = "a" * 64, "b" * 64
        doc = {"id": "exam-01", "print_job": job, "pages": 2, "hancom": "2020", "compat": "2022",
               "input": "samples/test.hwp", "source_sha256": source_sha, "pdf_sha256": pdf_sha,
               "pdf": "pdf/collection/p.pdf", "reference_evidence": "pdf/collection/README.md"}
        link = "| exam-01 | [`test.hwp`](../../samples/test.hwp) | [p.pdf](p.pdf) | 2 |"
        note = ("사용자가 지정한 HWP 11개·HWPX 5개를 변경하지 않고 개별 MCP Print로 출력했다.\n"
                f"{link}\n## 개별 입력과 Print 출처\n### exam-01 — test.hwp\n"
                f"- 원본: `samples/test.hwp`; SHA-256 `{source_sha}`.\n"
                f"- Print PDF SHA-256: `{pdf_sha}`.\n"
                f"- MCP job: `{job}`; engine `2020`, 한컴 `11.0.0.9136`.\n"
                "- `pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`, 2쪽.\n"
                "- 원본 저장 메타데이터: `hancom-office-2020` / `11.0.0.8969`.\n")
        verify_exam_print_section(doc, note.encode())
        for original, changed in [
            ("변경하지 않고", "수정한 후"), ("(p.pdf)", "(other.pdf)"),
            ("../../samples/test.hwp", "../../samples/other.hwp"), (link, f"{link}\n{link}"),
            (source_sha, pdf_sha), (pdf_sha, source_sha), ("method=0", "method=1"),
            ("11.0.0.9136", "13.0.0.3901"), ("2쪽.", "1쪽."), (job, "other"),
            ("11.0.0.8969", "8.0.0.8969"),
            ("### exam-01", f"- MCP job: `{job}`\n### exam-01"),
        ]:
            with self.subTest(change=changed), self.assertRaises(ValueError):
                verify_exam_print_section(doc, note.replace(original, changed).encode())
