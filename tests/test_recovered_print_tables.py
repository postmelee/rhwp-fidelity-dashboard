from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from recovered_print_tables import MICROSOFT_ONE_UP, NOV3, TITLE_DESKTOP, check_source_and_conditions, verify_content
from supplemental_print_notes import (ARROW_PAIRS, ARROW_PRINT, LINE, LINE_MODE, OUTLINE_PRINT, SCAFFOLD_PRINT,
                                      SCAFFOLD_WRAP, STORAGE_JOBS, STORAGE_PRINT, STORAGE_ROOT, TAC_EDIT_INPUTS,
                                      TAC_EDIT_PRINT)


class RecoveredPrintTables(unittest.TestCase):
    def test_scripts_disabled_control_can_admit_only_checked_inert_parts(self):
        def package(script_name, payload, path=None):
            stream = BytesIO()
            with ZipFile(stream, "w") as archive:
                archive.writestr(script_name, payload)
                if path:
                    archive.writestr("Contents/header.xml", f'<header><bindata href="{path}" /></header>')
            return stream.getvalue()

        part = "Scripts/sourceScripts.js"
        content = b"known inert callback"
        allow = {part: sha256(content).hexdigest()}
        verify_content(package(part, content), allow)
        with self.assertRaisesRegex(ValueError, "script package part"):
            verify_content(package(part, content))
        with self.assertRaisesRegex(ValueError, "script package part"):
            verify_content(package(part, b"changed"), allow)
        with self.assertRaisesRegex(ValueError, "script package part"):
            verify_content(package("Scripts/headerScripts.js", content), allow)
        with self.assertRaisesRegex(ValueError, "external binary resource"):
            verify_content(package(part, content, "../outside.jpg"), allow)

    def test_stored_child_line_print_cannot_swap_jobs_for_equal_rasters(self):
        stem, other = STORAGE_JOBS
        source_sha, pdf_sha = "a" * 64, "b" * 64
        pdf_name = f"{stem}-print-2024.pdf"
        doc = {"reference_evidence": STORAGE_PRINT, "input": f"{STORAGE_ROOT}/{stem}.hwpx",
               "pdf": f"pdf/issue7419/{pdf_name}", "job_id": STORAGE_JOBS[stem],
               "source_sha256": source_sha, "pdf_sha256": pdf_sha, "pages": 2,
               "hancom": "2024", "hancom_version": "13.0.0.3901", "print_mode": "frame_print_to_pdf_ex_one_up",
               "print_method": 0, "input_preprocess": "none", "compat": "2024"}
        note = ("\n" * 8 + "한컴2024 13.0.0.3901\n"
                "각 최종 입력을 한컴2024의 PrintMethod0, `frame_print_to_pdf_ex_one_up`으로 직접 출력했다.\n"
                f"Print job은 각각 `{STORAGE_JOBS[stem]}`, `{STORAGE_JOBS[other]}`다.\n두 PDF는 각각2쪽\n"
                f"| {stem}.hwpx | 20 | `{source_sha}` |\n| {pdf_name} | 30 | `{pdf_sha}` |\n")
        check_source_and_conditions(doc, note.encode())
        with self.assertRaisesRegex(ValueError, "job does not match"):
            check_source_and_conditions({**doc, "job_id": STORAGE_JOBS[other]}, note.encode())
        with self.assertRaisesRegex(ValueError, "hashes do not match"):
            check_source_and_conditions(doc, note.replace(pdf_name, f"{other}-print-2024.pdf").encode())

    def test_arrow_print_row_binds_both_relative_paths_and_digests(self):
        source, pdf = next(iter(ARROW_PAIRS.items()))
        source_sha, pdf_sha = "a" * 64, "b" * 64
        doc = {"reference_evidence": ARROW_PRINT, "input": source, "pdf": pdf,
               "source_sha256": source_sha, "pdf_sha256": pdf_sha, "pages": 1,
               "hancom": "2020", "hancom_version": "11.0.0.9136", "print_mode": "hancom2020_pdf_driver_one_up",
               "print_method": 0, "input_preprocess": "none", "compat": "2022"}
        note = ("\n\n기존 samples 입력은 원래 경로를 재사용한다. 검증에 사용한 한컴 Print PDF와 바이트가 동일\n"
                "\nHancom 2020 11.0.0.9136, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`\n" + "\n" * 10
                + f"| sizes-1 | [control-1.hwpx](arrow-controls/control-1.hwpx) | "
                  f"[sizes-1-2020.pdf](reference/sizes-1-2020.pdf) | `{source_sha}` | `{pdf_sha}` |\n")
        check_source_and_conditions(doc, note.encode())
        swapped = note.replace("reference/sizes-1-2020.pdf", "reference/sizes-2-2020.pdf")
        with self.assertRaisesRegex(ValueError, "exact paths and digests"):
            check_source_and_conditions(doc, swapped.encode())

    def test_original_tac_edit_cannot_use_the_edited_print_digest(self):
        original, edited = TAC_EDIT_INPUTS
        original_sha, edited_sha, original_pdf_sha, edited_pdf_sha = (digit * 64 for digit in "abcd")
        original_job = TAC_EDIT_INPUTS[original][3]
        edited_job = TAC_EDIT_INPUTS[edited][3]
        doc = {"reference_evidence": TAC_EDIT_PRINT, "input": original,
               "pdf": "mydocs/pr/assets/pr_8085/original_hancom2020_print.pdf",
               "source_sha256": original_sha, "pdf_sha256": original_pdf_sha, "pages": 1,
               "hancom": "2020", "hancom_version": "11.0.0.9136", "print_mode": "hancom2020_pdf_driver_one_up",
               "print_method": 0, "input_preprocess": "none", "compat": "2022"}
        note = ("\n" * 79 + f"원본 `{original_sha}`, 편집 HWPX `{edited_sha}`\n"
                "실제 한컴 버전은 `11.0.0.9136`\n"
                "`pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`\n"
                "용지 재지정 없이 원본 A4, 전체 1쪽을 인쇄했다.\n"
                f"| 원본 HWPX / `{original_job}` | `{original_pdf_sha}` | 1 |\n"
                f"| 편집 HWPX / `{edited_job}` | `{edited_pdf_sha}` | 1 |\n")
        check_source_and_conditions(doc, note.encode())
        with self.assertRaisesRegex(ValueError, "exact original or edited input"):
            check_source_and_conditions({**doc, "pdf_sha256": edited_pdf_sha}, note.encode())

    def test_scaffold_after_print_does_not_admit_before_digest(self):
        input_path = f"{SCAFFOLD_WRAP}/inputs/after/cellwrap.hwpx"
        pdf = "pdf/issue-8424/cellwrap-2024.pdf"
        printed_sha, before_sha, pdf_sha = (digit * 64 for digit in "abc")
        doc = {"reference_evidence": SCAFFOLD_PRINT, "input": input_path, "pdf": pdf,
               "source_sha256": printed_sha, "pdf_sha256": pdf_sha, "pages": 1,
               "hancom": "2024", "hancom_version": "13.0.0.3901", "print_mode": "frame_print_to_pdf_ex_one_up",
               "print_method": 0, "input_preprocess": "none", "compat": "2024"}
        note = ("\n" * 11 + f"| cellwrap | `scaffold` | `{printed_sha}` | `{before_sha}` |\n"
                "독립 기준은 **수정 후 HWPX**를 한컴오피스 2024 `13.0.0.3901`에서\n"
                "`pdf_print_method: 0`, `pdf_output_mode: frame_print_to_pdf_ex_one_up`\n"
                f"| `{pdf}` | `{pdf_sha}` | 1 |\n")
        check_source_and_conditions(doc, note.encode())
        with self.assertRaisesRegex(ValueError, "printed source edition"):
            check_source_and_conditions({**doc, "source_sha256": before_sha}, note.encode())
        with self.assertRaisesRegex(ValueError, "does not identify this source"):
            check_source_and_conditions({**doc, "input": input_path.replace("/after/", "/before/")}, note.encode())

    def test_title_desktop_print_requires_pinned_driver_and_exact_input_row(self):
        source = "samples/title-table-then-inline-table.hwpx"
        pdf = "pdf/title_page_start/title-table-then-inline-table-hwpx-2024.pdf"
        doc = {"reference_evidence": TITLE_DESKTOP, "input": source, "pdf": pdf,
               "source_sha256": "a" * 64, "pdf_sha256": "b" * 64, "pages": 1,
               "hancom": "2024", "hancom_version": "13.0.0.711", "print_mode": MICROSOFT_ONE_UP,
               "print_method": "not recorded", "input_preprocess": "none", "compat": "2024"}
        note = ("한글 2024 `13.0.0.711`, 자동화(`HWPFrame.HwpObject`)의 `Print` 액션\n"
                "프린터 `Microsoft Print to PDF`, 파일로 인쇄, 전체 범위, 1부, 한 장에 한 쪽 100%.\n"
                "각 PDF는 아래 표본 파일 바이트 그대로를 연 출력이다.\n"
                f"| `{source}` | `{doc['source_sha256']}` | `{Path(pdf).name}` | `{doc['pdf_sha256']}` |\n")
        check_source_and_conditions(doc, note.encode())
        with self.assertRaisesRegex(ValueError, "conditions or paired digests differ"):
            check_source_and_conditions({**doc, "print_mode": "frame_print_to_pdf_ex_one_up"}, note.encode())
        with self.assertRaisesRegex(ValueError, "conditions or paired digests differ"):
            check_source_and_conditions(doc, note.replace(doc["pdf_sha256"], "c" * 64).encode())

    def test_outline_provenance_requires_both_digests_on_one_table_row(self):
        doc = {"reference_evidence": OUTLINE_PRINT,
               "input": "mydocs/pr/assets/scaffold_outline_numbering/scaffold_outline_a.hwpx",
               "pdf": "pdf/issue8540/scaffold_outline_a-2024.pdf", "source_sha256": "a" * 64,
               "pdf_sha256": "b" * 64, "pages": 1, "hancom": "2024", "hancom_version": "13.0.0.3901",
               "print_mode": "frame_print_to_pdf_ex_one_up", "print_method": 0,
               "input_preprocess": "none", "compat": "2024"}
        statements = ("\n\nHWPX를 수정하지 않고 HWP 2024 MCP\n두 작업 모두 `succeeded`\n"
                      "`13.0.0.3901`, `pdf_print_method: 0`\n`pdf_output_mode: frame_print_to_pdf_ex_one_up`, 전체 1쪽\n")
        matching = statements + f"| A | `{doc['source_sha256']}` | `{doc['pdf_sha256']}` |\n"
        check_source_and_conditions(doc, matching.encode())
        split = statements + f"| A | `{doc['source_sha256']}` | `{'c' * 64}` |\n| B | `{'d' * 64}` | `{doc['pdf_sha256']}` |\n"
        with self.assertRaisesRegex(ValueError, "does not bind these source and PDF digests"):
            check_source_and_conditions(doc, split.encode())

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

    def test_supplemental_note_uses_the_section_for_the_exact_pair(self):
        doc = {"reference_evidence": f"{LINE}/README.md", "input": f"{LINE}/line-width-boundary-probe.hwpx",
               "pdf": f"{LINE}/line-width-boundary-probe-2024.pdf", "source_sha256": "a" * 64,
               "pdf_sha256": "b" * 64, "pages": 2, "hancom": "2024", "hancom_version": "13.0.0.3901",
               "print_mode": "frame_print_to_pdf_ex_one_up", "print_method": 0,
               "input_preprocess": "none", "compat": "2024"}
        lines = ["\n"] * 24
        lines[6] = LINE_MODE + "\n"
        lines[18:24] = ["## line-width-boundary-probe.hwpx\n", f"입력 SHA-256: `{doc['source_sha256']}`\n",
                        "기준 PDF: line-width-boundary-probe-2024.pdf\n", f"PDF SHA-256: `{doc['pdf_sha256']}`\n",
                        "\n", "한컴: `13.0.0.3901`, 2쪽\n"]
        note = "".join(lines).encode()
        check_source_and_conditions(doc, note)
        for changed in ({"compat": "2022"}, {"pdf": f"{LINE}/line-width-probe-2024.pdf"}, {"pages": 3}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_source_and_conditions(dict(doc, **changed), note)
        lines[14], lines[21] = lines[21], lines[14]
        with self.assertRaises(ValueError):
            check_source_and_conditions(doc, "".join(lines).encode())
