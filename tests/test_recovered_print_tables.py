from io import BytesIO
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from recovered_print_tables import NOV3, check_source_and_conditions, verify_content


class RecoveredPrintTables(unittest.TestCase):
    def test_desktop_2024_table_binds_paths_and_layout(self):
        doc = {"reference_evidence": NOV3, "input": "tests/fixtures/example/picture.hwpx",
               "pdf": "pdf/verification/picture-2024.pdf", "source_sha256": "a" * 64,
               "pdf_sha256": "b" * 64, "pages": 1, "hancom": "2024", "hancom_version": "13.0.0.3901",
               "print_mode": "frame_print_to_pdf_ex_one_up", "print_method": 0,
               "input_preprocess": "none", "compat": "2024"}
        line = (f"| `{doc['input']}` | `{doc['source_sha256']}` | `{doc['pdf']}` | `{doc['pdf_sha256']}` | "
                "2024 (13.0.0.3901) / frame_print_to_pdf_ex_one_up method 0 / 1 |\n")
        intro = "용지·방향·100%·전쪽·1-up을 유지하고 원본 스크립트를 실행하지 않았다.\n"
        check_source_and_conditions(doc, (intro + line).encode())
        for changed in ({"compat": "2022"}, {"pdf": "pdf/other/picture-2024.pdf"},
                        {"input_preprocess": "scripts_disabled"}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_source_and_conditions(dict(doc, **changed), (intro + line).encode())
        with self.assertRaises(ValueError):
            check_source_and_conditions(doc, (intro + line * 2).encode())

    def test_equation_text_is_allowed_without_external_binary_dependencies(self):
        def make_package(contents):
            result = BytesIO()
            with ZipFile(result, "w") as archive:
                archive.writestr("Contents/section0.xml", contents)
            return result.getvalue()

        equation = ('<equation xmlns="http://www.hancom.co.kr/hwpml/2011/paragraph">'
                    "<script>a+b</script></equation>")
        verify_content(make_package(equation))
        for contents in ('<img href="https://example.invalid/picture.png"/>',
                         '<img href="../picture.png"/>', "<script>a+b</script>"):
            with self.subTest(contents=contents), self.assertRaises(ValueError):
                verify_content(make_package(contents))
