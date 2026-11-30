import unittest

from linked_print import verify_path_print_table


class PathPrintTableTests(unittest.TestCase):
    job = "00112233-4455-6677-8899-aabbccddeeff"
    header = "| 원본 | 원본 SHA-256 | PDF | PDF SHA-256 | 쪽수 |"
    direct = "실제 출력: 한컴 `11.0.0.9136`, Windows `hwp-managed-direct-dll-host`, `pdf_print_method: 0`, `pdf_output_mode: hancom2020_pdf_driver_one_up`, `input_preprocess: none`."
    mixed = ("실제 backend: `hwp-managed-direct-dll-host`, `pdf_print_method: 0`, `input_preprocess: none`.\n"
             "2020 출력 경로: `hancom2020_pdf_driver_one_up`; 2024: `frame_print_to_pdf_ex_one_up`.")
    doc = dict(input="samples/a.hwp", pdf="pdf/a.pdf", reference_evidence="pdf/README.md",
               source_sha256="1"*64, pdf_sha256="2"*64, pages=2, print_job=job, hancom="2020")

    def table(self, mixed):
        row = f"| `samples/a.hwp` | `{'1'*64}` | `a.pdf` | `{'2'*64}` | 2 |"
        if mixed:
            return f"{self.mixed}\n{self.header} 실제 한컴 버전 | MCP job |\n|---|---|---|---|---:|---|---|\n{row} 13.0.0.3901 | `{self.job}` |"
        return f"{self.direct}\n{self.header} MCP job |\n|---|---|---|---|---:|---|\n{row} `{self.job}` |"

    def test_both_forms_bind_the_actual_engine_and_each_path(self):
        for mixed, engine in ((False, "2020"), (True, "2024")):
            doc = dict(self.doc, hancom=engine)
            table = self.table(mixed)
            verify_path_print_table(doc, table.encode())
            for change in (dict(hancom="2020" if mixed else "2024"), dict(input="samples/alias.hwp"),
                           dict(pdf="pdf/other/a.pdf"), dict(pdf_sha256="3"*64), dict(pages=1)):
                with self.subTest(mixed=mixed, change=change), self.assertRaises(ValueError):
                    verify_path_print_table(doc | change, table.encode())
            row = table.splitlines()[-1]
            for invalid in (table.replace("input_preprocess: none", "input_preprocess: sanitized"),
                            table + "\n" + row.replace("a.hwp", "b.hwp"),
                            table + "\n" + row.replace(self.job, "11111111-1111-4111-8111-111111111111"),
                            table.replace("hancom2020_pdf_driver_one_up", "export")):
                with self.subTest(mixed=mixed), self.assertRaises(ValueError):
                    verify_path_print_table(doc, invalid.encode())

    def test_hwp3_markdown_job_can_be_measured_without_a_saved_product(self):
        from hashlib import sha256
        from preserved_print import verify_archived_hwp3

        source = b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05" + b"test"
        doc = dict(self.doc, source_sha256=sha256(source).hexdigest(), reference_revision="b" * 40)
        scope = ("- 원본은 저장소의 기존 `samples/` 입력이다. RHWP 재저장 파일을 원본으로 바꾸지 않았다.\n"
                 "- 기본 원본 용지·방향, 한 쪽씩 Print 출력을 사용했다.\n")
        data = (scope + self.table(False).replace("1" * 64, doc["source_sha256"])).encode()
        read = lambda rev, path: source
        verify_archived_hwp3(doc, data, read)
        with self.assertRaises(ValueError):
            verify_archived_hwp3(doc, data.replace(scope.encode(), b""), read)
        with self.assertRaises(ValueError):
            verify_archived_hwp3(dict(doc, compat="2022"), data, read)
