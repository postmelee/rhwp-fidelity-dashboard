import unittest

from linked_print import verify_caption_print


class CaptionPrintTest(unittest.TestCase):
    def test_per_input_preprocessing_and_print_row(self):
        job = "4938216b-8d99-471e-8ac4-1b32a9431c8c"
        doc = dict(input="tests/fixtures/captions/test.hwpx", pdf="pdf/captions/print.pdf",
                   reference_evidence="tests/fixtures/captions/README.md", source_sha256="a"*64,
                   pdf_sha256="b"*64, hancom="2020", print_job=job, pages=1)
        row = (f"| `test.hwpx` | `{doc['source_sha256']}` | [print.pdf](../../../pdf/captions/print.pdf) | "
               f"`{doc['pdf_sha256']}` | `{job}` |")
        note = ("독립 기준은 Hancom2020 11.0.0.9136 / managed direct DLL host / 32bit,\n"
                "Print method0 / hancom2020_pdf_driver_one_up이다. 입력 전처리는\n"
                "HWPX는none, HWP는scripts_disabled이며 모두1쪽이다.\n"
                f"{row}\n\n## 실제 전처리 모드\n- `test-hwpx`: `none`\n- `test-hwp`: `scripts_disabled`")
        verify_caption_print(doc, note.encode())
        for original, changed in (("test-hwpx", "other-hwpx"), ("`: `none`", "`: `scripts_disabled`"),
                                  (row, row + "\n" + row), ("11.0.0.9136", "13.0"), ("../../../", "../../"),
                                  (doc["source_sha256"], "c"*64), (doc["pdf_sha256"], "d"*64)):
            with self.subTest(original=original), self.assertRaises(ValueError):
                verify_caption_print(doc, note.replace(original, changed).encode())
