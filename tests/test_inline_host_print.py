import unittest

from linked_print import verify_inline_host_print


class InlineHostPrintTest(unittest.TestCase):
    def test_original_edit_job_and_sha_table(self):
        base = "pdf/example/"
        source = "inline-host-2020/long-prefix.hwpx"
        pdf = "inline-host-2020/long-prefix-2020.pdf"
        doc = dict(input=base+source, pdf=base+pdf, reference_evidence=base+"sources.md",
                   source_sha256="a"*64, pdf_sha256="b"*64, hancom="2020",
                   print_job="6360e253-211d-4d0b-a82c-0d0ba7d2b7d5", pages=1)
        job = f"| long-prefix | 90 | 85 | {doc['print_job']} |"
        note = ("# Inputs\n\n## 편집 입력과 독립 기준\n"
                "MCP 성공 결과의 engine/profile은 2020, 한컴 버전은 `11.0.0.9136`, `input_preprocess=none`,\n"
                "`pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`이다. 모두 1쪽이다.\n"
                f"{job}\n| {source} | `{doc['source_sha256']}` |\n| {pdf} | `{doc['pdf_sha256']}` |")
        verify_inline_host_print(doc, note.encode())
        for original, changed in ((job, job + "\n" + job.replace("long-prefix", "short-prefix")),
                                  ("none", "scripts_disabled"), (pdf, "different.pdf"),
                                  (doc["source_sha256"], doc["pdf_sha256"]), (job, "## Later section\n" + job)):
            with self.subTest(original=original), self.assertRaises(ValueError):
                verify_inline_host_print(doc, note.replace(original, changed).encode())
