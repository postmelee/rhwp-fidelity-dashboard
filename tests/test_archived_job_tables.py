"""A job ID and matching file names cannot transfer a Print run to a different original."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from archived_next10_formula import split_command
import archived_number_shapes_hwp as number_shapes
import archived_page_border_hwp as page_border
import archived_picture_controls as pictures
import archived_scattered_table_hwp as scattered_table
from archived_topology_hwp import FOLDER as TOPOLOGY_FOLDER, REPORT as TOPOLOGY_REPORT, matches as topology_matches, own_print
from archived_job_tables import (
    ACTIVE_FIELD_FOLDER, ACTIVE_FIELD_PRINT,
    ADAPTER_PRINT, ADAPTER_PRINT_INPUTS, PARTIAL_TABLE_INPUT, PARTIAL_TABLE_PDF, PARTIAL_TABLE_PRINT,
    CAPTION_LADDER_ARCHIVED_INPUT, CAPTION_LADDER_INPUT, CAPTION_LADDER_PDF, CAPTION_LADDER_REPORT,
    NUMBERING_PRINT_REPORT, NUMBERING_PRINT_ROOT,
    RESIDUAL_2024_PRINT_REPORT, RESIDUAL_2024_PRINT_ROOT, TRANSFORM_PRINT_REPORT, TRANSFORM_PRINT_ROOT,
    PASTE_INPUTS, PASTE_JOBS, PASTE_PDFS, PASTE_PRINT,
    HATCH_REVIEW_MODE, HATCH_REVIEW_REPORT, verify_hatch_review_print,
    LINE_SEG_MARKER_RECEIPTS, LINE_SEG_PRINTED_REVISION, LINE_SEG_MARKER_PATHS, verify_line_seg_marker_print,
    SAMPLE16_PRINT_INPUT, SAMPLE16_PRINT_SHA, SAMPLE16_PRINT_TABLE, sample16_print_alias,
    CAPTIONS, CELL_CONTROLS, CELL_ORIGINALS, COLOR_CONTROLS, CROP_INPUTS, CROP_REPORT, SAVED, TABLES,
    CARET_AXIS_FOLDER, CARET_AXIS_REPORT, CARET_AXIS_TABLE,
    GROUP_GEOMETRY_FOLDER, GROUP_GEOMETRY_PRINT,
    ISSUE665_INPUTS, ISSUE665_NOTES, ISSUE665_PRINT,
    MANUAL_FORM_SCRIPTS,
    MANUAL_MULTILINE_INPUTS, MANUAL_MULTILINE_PRINT,
    MANUAL_HWP3_FOLDER, MANUAL_HWP3_GENERATOR_SHA, MANUAL_HWP3_INPUT, MANUAL_HWP3_PDF, MANUAL_HWP3_SHA,
    PAGE_IMAGE_INPUT, PAGE_IMAGE_ROOT, PAGE_IMAGE_SCRIPTS,
    INERT_HWP5_INPUTS, INERT_HWP5_PRINT, LEGACY_HWP3_INPUT, LEGACY_HWP3_PDF, LEGACY_HWP3_RESOURCE_TEST,
    LEGACY_HWP3_RESOURCE_TEST_SHA, LEGACY_HWP3_SHA, NESTED_EDGE_INPUTS, NESTED_EDGE_PRINT,
    NESTED_BOUNDARY_PRINT, RESOURCE_RESTORED, RESOURCE_RESTORED_RECEIPTS, TEXTBOX_PRINT, TITLE_PAGE_PRINT,
    SQUARE_WRAP_JOBS, SQUARE_WRAP_PRINT, SQUARE_WRAP_REVIEW,
    SUCCESSOR_FOLDER, SUCCESSOR_INPUTS, SUCCESSOR_REPORT,
    SAVED_FONT_INPUTS, SAVED_FONT_PDFS, SAVED_FONT_REVIEW, SAVED_FONT_STAGE2, SAVED_FONT_STAGE3,
    issue665_print_case, verify_archived_table_row, verify_end_run_report, verify_inert_hwp5_print, verify_issue665_print,
    verify_caret_axis_print,
    verify_archived_hwp_adapter_or_table,
    verify_caption_ladder_print, verify_path_independent_hwpx,
    verify_numbering_print,
    verify_residual_2024_hwpx_print, verify_transform_print, verify_paste_print,
    verify_legacy_hwp3_print,
    verify_manual_form_print, verify_manual_hwp3_print, verify_manual_multiline_print, verify_original_nested_frame,
    verify_page_image_print,
    verify_restored_resource_print,
    verify_saved_color_print, verify_saved_font_print, verify_saved_input_print,
    verify_nested_boundary_print, verify_square_wrap_print, verify_title_page_print,
    verify_successor_spacing_print,
)


class ArchivedJobTables(unittest.TestCase):
    job = "7406833f-6967-4017-8f61-704919008318"

    def test_topology_hwp_requires_its_own_independent_print(self):
        path = f"{TOPOLOGY_FOLDER}/edited/colspan-into.hwp"
        original = dict(input="edited/colspan-into.hwp", sha256="a" * 64,
                        reproducedSha256="a" * 64, identical=True)
        receipt = dict(printedInput=path, printedInputSha256=original["sha256"], source="automated Hancom Print",
                       engine="2020", hancomVersion="11.0.0.9136", printMethod=0,
                       outputMode="hancom2020_pdf_driver_one_up", pageCount=1)
        archive = {"generatedInputs": [original], "independentPrints": [receipt]}
        self.assertTrue(topology_matches(TOPOLOGY_REPORT, path))
        self.assertFalse(topology_matches(TOPOLOGY_REPORT, path + "x"))
        self.assertEqual(own_print(archive, path), (original, receipt))
        archive["independentPrints"] = [dict(receipt, printedInput=path + "x")]
        with self.assertRaises(ValueError):
            own_print(archive, path)

    def test_next10_formula_allows_only_reviewed_table_commands(self):
        self.assertEqual(split_command("=AVG(A6:C6)??%.2f,;;2.00"), ("=AVG(A6:C6)", "%.2f,", "2.00"))
        for command in ("=SUM(OtherSheet!A6)??%g,;;1", "=DATE(2026)??%g,;;1", "=A6??%s;;anything"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                split_command(command)

    def test_number_shapes_archive_cannot_claim_the_save_patch_as_the_print_version(self):
        source = f"{number_shapes.SOURCE_ROOT}/numbering.hwp"
        self.assertTrue(number_shapes.matches(number_shapes.REPORT, source))
        self.assertFalse(number_shapes.matches(number_shapes.REPORT, source + "x"))
        doc = dict(input=source, pdf=f"{number_shapes.PDF_ROOT}/numbering-hancom-mac-12.30.pdf",
                   reference_evidence=number_shapes.REPORT, reference_revision="a" * 40, pages=6,
                   hancom="2022", hancom_version="12.30.0.6544", compat="2022",
                   print_method="not recorded", print_mode="not recorded", input_preprocess="not recorded")
        with self.assertRaisesRegex(ValueError, "patch and settings unrecorded"):
            number_shapes.verify_print(doc, b"", lambda *_: self.fail("An invented patch may not read assets"))

    def test_original_picture_controls_keep_both_references_on_the_embedded_images(self):
        first = bytearray(91)
        second = bytearray(91)
        first[71] = 1
        second[71] = 2
        parent = [(85, bytes(first)), (85, bytes(second))]
        self.assertTrue(pictures.matches(pictures.REPORT, pictures.LINK))
        self.assertFalse(pictures.matches(pictures.REPORT, pictures.BASE))
        self.assertEqual([data[71] for _, data in pictures.picture_body(parent, insert_link=True)], [2, 3])
        self.assertEqual([len(data) for _, data in pictures.picture_body(parent, insert_link=False)], [95, 94])
        with self.assertRaisesRegex(ValueError, "two ordered embedded pictures"):
            pictures.picture_body(list(reversed(parent)), insert_link=True)

    def test_page_border_print_rejects_a_nearby_document_and_a_different_print_job(self):
        input_path = f"{page_border.FOLDER}/body-double-w1-hancom-2020.hwp"
        self.assertTrue(page_border.matches(page_border.REPORT, input_path))
        self.assertFalse(page_border.matches(page_border.REPORT, input_path.replace("-w1-", "-w2-")))
        doc = dict(input=input_path, pdf=f"{page_border.FOLDER}/body-double-w1-print-2020.pdf",
                   reference_evidence=page_border.REPORT, reference_revision="a" * 40, source_sha256="b" * 64,
                   pdf_sha256="c" * 64, pages=1, hancom="2020", hancom_version="11.0.0.9136",
                   print_method=0, print_mode="hancom2020_pdf_driver_one_up", input_preprocess="not recorded",
                   compat="2022", job_id=self.job)
        quote = chr(96)
        note = (f"engine 2020 / 한컴 11.0.0.9136 / PrintMethod 0 / one-up, 각 전체 한 쪽\n"
                f"| body-double-w1 | {self.job} | 12bc400d-7969-44ef-a04f-a1c53fc23056 | "
                f"{quote}{doc['source_sha256']}{quote} | {quote}{doc['pdf_sha256']}{quote} |\n")
        with self.assertRaisesRegex(ValueError, "does not bind"):
            page_border.verify_print(doc, note.encode(), lambda *_: self.fail("The mismatched job cannot read assets"))

    def test_scattered_table_requires_the_pdf_committed_with_the_original(self):
        source, pdf = b"original HWP", b"frozen independently printed PDF"
        note = f"HWP 입력은 `{scattered_table.INPUT}`, 독립 Print는 `{scattered_table.PDF}`이며 compat2024를 사용한다."
        doc = dict(input=scattered_table.INPUT, pdf=scattered_table.PDF, reference_evidence=scattered_table.REPORT,
                   source_sha256=sha256(source).hexdigest(), pdf_sha256=sha256(pdf).hexdigest(),
                   reference_revision="a" * 40, pages=52, hancom="2024", hancom_version="13.0.0.3622",
                   print_method="not recorded", print_mode="not recorded", input_preprocess="not recorded", compat="2024")
        assets = {(doc["reference_revision"], doc["input"]): source, (doc["reference_revision"], doc["pdf"]): pdf,
                  (scattered_table.ORIGINAL_PAIR, doc["input"]): source,
                  (scattered_table.ORIGINAL_PAIR, doc["pdf"]): b"another PDF beside the original"}
        with self.assertRaises(ValueError):
            scattered_table.verify_print(doc, note.encode(), lambda revision, path: assets[revision, path])

    def test_marker_archival_binding_requires_printed_input_identity(self):
        source = sorted(LINE_SEG_MARKER_PATHS)[0]
        doc = {"input": source, "reference_revision": "a" * 40, "reference_evidence": LINE_SEG_MARKER_RECEIPTS,
               "printed_source_revision": LINE_SEG_PRINTED_REVISION, "printed_source_sha256": "b" * 64,
               "hancom": "2020", "hancom_version": "11.0.0.9136", "print_mode": "hancom2020_pdf_driver_one_up",
               "input_preprocess": "scripts_disabled", "compat": "2022", "pages": 1, "print_method": 0,
               "pdf": "pdf/original.pdf", "pdf_sha256": "c" * 64, "pdf_bytes": 64, "job_id": self.job}
        raw = json.dumps({"outputs": [{"input": source, "input_sha256": "d" * 64, "pdf": doc["pdf"],
                                      "pdf_sha256": doc["pdf_sha256"], "bytes": 64, "job_id": self.job,
                                      "result": {"pdf_print_method": 0}}]})
        with self.assertRaisesRegex(ValueError, "does not match the submitted predecessor"):
            verify_line_seg_marker_print(doc, raw, lambda *_: self.fail("Unexpected asset read"))

    def test_sample16_legacy_names_use_only_the_reviewed_original_print(self):
        for path in ("samples/hwp3-sample16-hwp5-2010.hwp",
                     "mydocs/pr/assets/issue7445/hwp3-sample16-hwp5-2010.hwp"):
            with self.subTest(path=path):
                self.assertTrue(sample16_print_alias(SAMPLE16_PRINT_TABLE, path, SAMPLE16_PRINT_INPUT, SAMPLE16_PRINT_SHA))
                self.assertFalse(sample16_print_alias(SAMPLE16_PRINT_TABLE, path, SAMPLE16_PRINT_INPUT, "0" * 64))
        self.assertFalse(sample16_print_alias(SAMPLE16_PRINT_TABLE, "samples/copy.hwp",
                                              SAMPLE16_PRINT_INPUT, SAMPLE16_PRINT_SHA))

    def test_hatch_review_does_not_transfer_the_other_format_pdf(self):
        source = "samples/issue8978/fill-patterns-0-6.hwp"
        reference = "pdf/issue8978/hancom-print/fill-patterns-0-6-2024.pdf"
        receipt = {"key": "hatch-hwp", "pr": 9964, "hwp": {"path": source, "sha256": "a" * 64},
                   "pdf": {"path": reference, "sha256": "b" * 64}, "Creator": "Hwp 2024 13.0.0.4225",
                   "Producer": "Hancom PDF 1.3.0.550", "Pages": "1", "Page size": "595 x 841 pts (A4)"}
        document = {"input": source, "reference_revision": "c" * 40, "source_sha256": "a" * 64,
                    "pdf": "pdf/issue8978/hancom-print/fill-patterns-0-6.hancom2024-2024.pdf", "pdf_sha256": "d" * 64,
                    "hancom": "2024", "hancom_version": "13.0.0.4225", "print_mode": HATCH_REVIEW_MODE,
                    "print_method": "not recorded", "input_preprocess": "not recorded", "pages": 1,
                    "print_note": HATCH_REVIEW_REPORT}
        with self.assertRaisesRegex(ValueError, "different original or desktop PDF"):
            verify_hatch_review_print(document, json.dumps([receipt]), lambda *_: self.fail("Unexpected asset read"))

    def test_paste_print_does_not_transfer_the_other_fixture_pdf_or_job(self):
        name = "pr7508-internal-paste"
        source = f"{PASTE_INPUTS}/{name}.hwp"
        pdf = f"{PASTE_PDFS}/{name}-2020.pdf"
        doc = dict(input=source, pdf=pdf, reference_evidence=PASTE_PRINT, reference_revision="a" * 40,
                   source_sha256="b" * 64, pdf_sha256="c" * 64, hancom="2020", hancom_version="11.0.0.9136",
                   compat="2022", pages=1, print_mode="hancom2020_pdf_driver_one_up",
                   print_method=0, input_preprocess="not recorded", job_id=PASTE_JOBS[name])
        jobs = ", ".join(f"`{job}`" for job in PASTE_JOBS.values())
        receipt = (f"- [{name}.hwp](../../../{source}), SHA-256 `{doc['source_sha256']}` → "
                   f"[독립 Print PDF](../../../{pdf}), SHA-256 `{doc['pdf_sha256']}`.\n"
                   "`engine=2020`, 실제 한컴11.0.0.9136, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`"
                   f"; job {jobs}이다.\n").encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_self_contained_hwp") as resources:
            verify_paste_print(doc, receipt, b"archived original", lambda rev, path: b"stock")
        resources.assert_called_once()
        with self.assertRaisesRegex(ValueError, "conditions differ"):
            verify_paste_print(dict(doc, job_id=PASTE_JOBS["pr7508-foreign-paste"]), receipt, b"", None)
        with self.assertRaisesRegex(ValueError, "does not identify"):
            verify_paste_print(dict(doc, pdf_sha256="d" * 64), receipt, b"", None)

    def test_transform_receipt_binds_original_pdf_and_installed_version(self):
        source = "tests/fixtures/hancom_rotated/rotated.hwp"
        pdf = f"{TRANSFORM_PRINT_ROOT}/rotated-hwp-2024.pdf"
        doc = dict(input=source, pdf=pdf, reference_evidence=TRANSFORM_PRINT_REPORT, reference_revision="a" * 40,
                   source_sha256="b" * 64, pdf_sha256="c" * 64, hancom="2024", hancom_version="13.0.0.3901",
                   compat="2022", pages=1, print_mode="frame_print_to_pdf_ex_one_up",
                   print_method=0, input_preprocess="not recorded")
        receipt = ("PDF를 실제 한컴 Print start/status/download로 확보했다. 용지·방향·100%·전쪽·1-up을 유지하고\n"
                   f"| `{source}` | `{doc['source_sha256']}` | `{pdf}` | `{doc['pdf_sha256']}` | "
                   "2024 (13.0.0.3901) / frame_print_to_pdf_ex_one_up method 0 / 1 |\n").encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_self_contained_hwp") as resources:
            verify_transform_print(doc, receipt, b"fixed original", lambda revision, path: b"stock")
        self.assertEqual(resources.call_args.args[1]["DocOptions/_LinkDoc"], bytes(524))
        with self.assertRaisesRegex(ValueError, "Print conditions differ"):
            verify_transform_print(dict(doc, hancom_version="13.0.0.4225"), receipt, b"", None)
        with self.assertRaisesRegex(ValueError, "does not identify"):
            verify_transform_print(dict(doc, pdf_sha256="d" * 64), receipt, b"", None)

    def test_versioned_2024_receipt_binds_the_original_and_preprocessing(self):
        name = "3232693_employment_support_criteria.hwpx"
        path = f"samples/issue6025/{name}"
        pdf = "7822-original-2024.pdf"
        doc = dict(input=path, pdf=f"{RESIDUAL_2024_PRINT_ROOT}/{pdf}", reference_evidence=RESIDUAL_2024_PRINT_REPORT,
                   source_sha256="a" * 64, pdf_sha256="b" * 64, hancom="2024", hancom_version="13.0.0.4225",
                   compat="2022", pages=4, print_mode="one-up", print_method=0, input_preprocess="none", job_id=self.job)
        receipt = (f"쪽당 한 장씩 출력했다. 인쇄 방식은 모두 `0`이다.\n"
                   f"| #7822 HWPX | [{name}](../../{path}) `{doc['source_sha256']}` | "
                   f"[{pdf}]({pdf}) `{doc['pdf_sha256']}` | 4 | 13.0.0.4225 · `none` | {self.job} |\n").encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_path_independent_hwpx") as resources:
            verify_residual_2024_hwpx_print(doc, receipt, b"fixed original")
        resources.assert_called_once_with(b"fixed original")
        with self.assertRaisesRegex(ValueError, "receipt does not identify"):
            verify_residual_2024_hwpx_print(dict(doc, pdf_sha256="c" * 64), receipt, b"fixed original")
        with self.assertRaisesRegex(ValueError, "Print conditions differ"):
            verify_residual_2024_hwpx_print(dict(doc, input_preprocess="scripts_disabled"), receipt, b"fixed original")

    def test_numbering_print_requires_review_to_match_the_receipt_pair(self):
        source = "tests/fixtures/numbering_levels/levels.hwpx"
        pdf = "pdf/semanticist21-20261105/pr8527/levels-hwpx-2020.pdf"
        label = "8527-levels-hwpx-2022"
        mode = "hancom2020_pdf_driver_one_up"
        doc = dict(input=source, pdf=pdf, print_mode=mode, print_method=0, job_id=self.job,
                   hancom="2020", hancom_version="11.0.0.9136", input_preprocess="not recorded",
                   source_sha256="a" * 64, pdf_sha256="b" * 64, compat="2022", pages=1,
                   reference_evidence=NUMBERING_PRINT_REPORT, reference_revision="3" * 40)
        receipt = f"| {pdf} | `{doc['pdf_sha256']}` | 2020 / 11.0.0.9136 | 0 / {mode} | `{self.job}` |\n"
        measured = (f"### {label}\n\n- 원본: [{source}]({source}), SHA-256 `{doc['source_sha256']}`.\n"
                    f"- 독립 Print PDF: [{pdf}]({pdf}), SHA-256 `{doc['pdf_sha256']}`.\n")
        review = f"| [source](../../../{source}) | 1 | [{label}](scores.tsv) | — | [PDF](../../../{pdf}) |\n"
        inventory = {f"{NUMBERING_PRINT_ROOT}/measurements.md": measured,
                     "mydocs/pr/archives/pr_8527_review.md": review}

        def read(_revision, path):
            return inventory[path].encode()

        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_path_independent_hwpx") as verify_resources:
            verify_numbering_print(doc, receipt.encode(), b"source", read)
            verify_resources.assert_called_once_with(b"source")
            inventory["mydocs/pr/archives/pr_8527_review.md"] = review.replace("levels-hwpx-2020.pdf", "different.pdf")
            with self.assertRaisesRegex(ValueError, "does not attest the same original and PDF"):
                verify_numbering_print(doc, receipt.encode(), b"source", read)

    def test_caption_ladder_print_requires_the_same_archived_original(self):
        source = b"frozen bytes"
        doc = dict(input=CAPTION_LADDER_INPUT, pdf=CAPTION_LADDER_PDF, reference_evidence=CAPTION_LADDER_REPORT,
                   reference_revision="a" * 40, source_sha256=sha256(source).hexdigest(), pdf_sha256="b" * 64,
                   pages=32, hancom="2024", hancom_version="13.0.0.3901", compat="2022",
                   print_method="not recorded", print_mode="not recorded", input_preprocess="not recorded")
        raw = (f"- 원본 `{CAPTION_LADDER_ARCHIVED_INPUT}` · SHA-256 `{doc['source_sha256']}`\n"
               "- 한컴 2024 13.0.0.3901 Hancom PDF Print · 32쪽\n"
               f"  `{CAPTION_LADDER_PDF}` · SHA-256 `{doc['pdf_sha256']}`").encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_path_independent_hwpx") as verify_resources:
            verify_caption_ladder_print(doc, raw, source, lambda _revision, _path: source)
            verify_resources.assert_called_once_with(source)
            with self.assertRaisesRegex(ValueError, "SHA-256|hash|digest"):
                verify_caption_ladder_print(doc, raw, source, lambda _revision, _path: b"other bytes")

    def test_caption_ladder_rejects_document_links_and_filename_fields(self):
        for xml, error in (('<root><linkinfo path="another.hwpx"/></root>', "links another document"),
                           ('<root><fieldBegin type="FILE_NAME"/></root>', "context-dependent objects"),
                           ('<root><page filename="original.hwpx"/></root>', "named document"),
                           ('<root><linkinfo path=""/></root>', None)):
            with self.subTest(xml=xml):
                data = BytesIO()
                with ZipFile(data, "w") as package:
                    package.writestr("Contents/header.xml", xml)
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        verify_path_independent_hwpx(data.getvalue())
                else:
                    verify_path_independent_hwpx(data.getvalue())

    def test_adapter_and_partial_table_prints_cannot_mix_archive_conditions(self):
        source = b"archived HWP"
        path = min(ADAPTER_PRINT_INPUTS)
        pdf = f"pdf/pr7559_review/{Path(path).stem}-2020.pdf"
        params = dict(source_sha256=sha256(source).hexdigest(), pdf_sha256="b" * 64, pdf_bytes=12, job_id=self.job,
                      hancom="2020", hancom_version="11.0.0.9136", print_mode="hancom2020_pdf_driver_one_up",
                      print_method=0, compat="2022")
        printed = dict(engine="2020", hancom_version=params["hancom_version"], pdf_output_mode=params["print_mode"],
                       pdf_print_method=0)
        adapter = dict(params, input=path, pdf=pdf, reference_evidence=ADAPTER_PRINT, pages=1,
                       input_preprocess="scripts_disabled")
        row = dict(input=dict(path=path, sha256=params["source_sha256"], bytes=len(source)),
                   pdf=dict(path=pdf, sha256=params["pdf_sha256"], bytes=params["pdf_bytes"]),
                   print=dict(printed, job_id=self.job, input_preprocess="scripts_disabled", pdf_page_count=1,
                              backend="hwp-managed-direct-dll-host"))
        archive = dict(byte_copies_only=True, new_document_generation=0, records=[row])
        table = dict(params, input=PARTIAL_TABLE_INPUT, pdf=PARTIAL_TABLE_PDF, reference_evidence=PARTIAL_TABLE_PRINT,
                     pages=2, input_preprocess="not recorded")
        receipt = dict(input=table["input"], input_sha256=params["source_sha256"], pdf_sha256=params["pdf_sha256"],
                       job_id=self.job, status="succeeded", engine="2020", result=dict(printed, bytes=params["pdf_bytes"]))
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_factory_hwp") as resources:
            verify_archived_hwp_adapter_or_table(adapter, json.dumps(archive).encode(), source, None)
            verify_archived_hwp_adapter_or_table(table, json.dumps([receipt]).encode(), source, None)
            self.assertEqual(resources.call_count, 2)
            with self.assertRaises(ValueError):
                verify_archived_hwp_adapter_or_table(dict(table, input_preprocess="scripts_disabled"),
                                                     json.dumps([receipt]).encode(), source, None)
            row["print"]["pdf_print_method"] = False
            with self.assertRaises(ValueError):
                verify_archived_hwp_adapter_or_table(adapter, json.dumps(archive).encode(), source, None)

    def test_manual_multiline_print_uses_the_2022_metadata_despite_the_pdf_filename(self):
        path = min(MANUAL_MULTILINE_INPUTS)
        pdf = path.removesuffix(".hwpx") + "-2020.pdf"
        source = b"manual HWPX form"
        doc = dict(input=path, pdf=pdf, source_sha256=sha256(source).hexdigest(), pdf_sha256="b" * 64,
                   pdf_bytes=19, pages=1, hancom="2022", hancom_version="12.0.0.4605", print_mode="not recorded",
                   print_method="not recorded", input_preprocess="not recorded", compat="2022",
                   reference_evidence=MANUAL_MULTILINE_PRINT)
        note = (
            "사용자가 두 HWPX를 내용을 바꾸지 않고 한컴의 파일 → 인쇄(Print) → PDF로 출력했습니다.\n"
            "두 PDF의 실제 Creator는 `Hwp 2022 12.0.0.4605`, Producer는 `Hancom PDF 1.3.0.550`입니다.\n"
            f"| `{Path(path).name}` | {len(source)} | `{doc['source_sha256']}` |\n"
            f"| `{Path(pdf).name}` | {doc['pdf_bytes']} | `{doc['pdf_sha256']}` |\n"
        ).encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as check_resources:
            verify_manual_multiline_print(doc, note, source)
            check_resources.assert_called_once_with(source, MANUAL_FORM_SCRIPTS, max_script_bytes=1024)
            for changed in ({"hancom": "2020"}, {"print_method": 0}, {"pdf_sha256": "c" * 64}):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_manual_multiline_print(dict(doc, **changed), note, source)

    def test_caret_axis_print_preserves_the_original_format_and_unknown_preprocessing(self):
        path = f"{CARET_AXIS_FOLDER}/test.hwpx"
        pdf = "pdf/issue7819_char_overlap_caret_axis/test-hwpx-2020.pdf"
        source = b"saved HWPX fixture"
        doc = dict(input=path, pdf=pdf, source_sha256="a" * 64, pdf_sha256="b" * 64, pages=1,
                   hancom="2020", hancom_version="11.0.0.9136", print_mode="hancom2020_pdf_driver_one_up",
                   print_method=0, input_preprocess="not recorded", compat="2022", reference_revision="fixed",
                   reference_evidence=CARET_AXIS_REPORT)
        note = ("입력 22개와 각 입력을 실제 한컴 2020에서 Print한 PDF 22개\n"
                "11.0.0.9136·PrintMethod 0·`hancom2020_pdf_driver_one_up`\n"
                f"[입력과 PDF](../../../{CARET_AXIS_TABLE})").encode()
        table = ["input\tinput_sha256\tpdf\tpdf_sha256\tpages",
                 f"{path}\t{doc['source_sha256']}\t{pdf}\t{doc['pdf_sha256']}\t1"]
        table += [f"other-{number}\ta\tpdf\tb\t1" for number in range(21)]

        def read(revision, location):
            self.assertEqual((revision, location), ("fixed", CARET_AXIS_TABLE))
            return "\n".join(table).encode()

        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as check_resources:
            verify_caret_axis_print(doc, note, source, read)
            check_resources.assert_called_once_with(source)
            for changes in ({"pdf": pdf.replace("-hwpx-", "-hwp-")}, {"input_preprocess": "none"}, {"job_id": self.job}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    verify_caret_axis_print(dict(doc, **changes), note, source, read)
            table[-1] = table[1]
            with self.assertRaises(ValueError):
                verify_caret_axis_print(doc, note, source, read)

    def test_successor_spacing_requires_same_saved_input_and_archived_print_job(self):
        stem = "split-successor-before-0-hwpx"
        path = f"{SUCCESSOR_FOLDER}/inputs/{stem}.hwpx"
        pdf = f"pdf/computed-successor-spacing/{stem}-2020.pdf"
        source = b"saved HWPX fixture"
        doc = dict(input=path, pdf=pdf, source_sha256=sha256(source).hexdigest(), pdf_sha256="b" * 64,
                   hancom="2020", hancom_version="11.0.0.9136", compat="2022", print_method=0,
                   print_mode="hancom2020_pdf_driver_one_up", input_preprocess="scripts_disabled",
                   reference_revision="fixed", reference_evidence=SUCCESSOR_REPORT, pages=SUCCESSOR_INPUTS[path],
                   job_id=self.job)
        note = ("각 입력 자체를 MCP의 **한컴 2020 11.0.0.9136**, `PrintMethod=0`, 1-up으로\n"
                "인쇄했다. PDF는 `pdf/computed-successor-spacing/`에 보존한다. 인쇄 경로는\n"
                "`hancom2020_pdf_driver_one_up`이며 입력 전처리는 `scripts_disabled`다.\n")
        row = f"| `{stem}` | 2 | `{self.job}` | `{doc['source_sha256']}` | `{doc['pdf_sha256']}` |"
        archived = dict(input=path, input_sha256=doc["source_sha256"], pdf=pdf,
                        pdf_sha256=doc["pdf_sha256"], page_count=2)

        def read(revision, location):
            self.assertEqual((revision, location), ("fixed", f"{SUCCESSOR_FOLDER}/spacing_coordinates.json"))
            return json.dumps({stem: archived}).encode()

        raw = (note + row).encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as check_resources:
            verify_successor_spacing_print(doc, raw, source, read)
            check_resources.assert_called_once_with(source)
            for changes in ({"input_preprocess": "none"}, {"print_method": False}, {"pdf_sha256": "a" * 64}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    verify_successor_spacing_print(dict(doc, **changes), raw, source, read)
            archived["page_count"] = 3
            with self.assertRaises(ValueError):
                verify_successor_spacing_print(doc, raw, source, read)

    def test_manual_hwp3_print_requires_the_exact_generated_specimen(self):
        source = b"HWP Document File V3.00"
        doc = dict(input=MANUAL_HWP3_INPUT, source_sha256=MANUAL_HWP3_SHA, pdf=MANUAL_HWP3_PDF,
                   pdf_sha256="b" * 64, pdf_bytes=10, pages=1, hancom="2020", hancom_version="11.0.0.9166",
                   compat="2022", print_mode="not recorded", print_method="not recorded",
                   input_preprocess="not recorded", reference_revision="fixed")
        receipt = dict(kind="independent Hancom Print supplied by maintainer",
                       attestation="User reports normal manual document open and direct PDF printing",
                       input=doc["input"], inputSHA256=doc["source_sha256"], referencePdf=doc["pdf"],
                       pdfSHA256=doc["pdf_sha256"], pageCount=1, pdfBytes=10,
                       creator="Hwp 2020 11.0.0.9166", producer="Hancom PDF 1.3.0.550")
        manifest = dict(input=doc["input"], sha256=doc["source_sha256"], bytes=len(source))

        def read(revision, path):
            self.assertEqual((revision, path), ("fixed", f"{MANUAL_HWP3_FOLDER}/specimen-source.json"))
            return json.dumps(manifest).encode()

        raw = json.dumps(receipt).encode()
        with patch("archived_job_tables.checked_asset") as generator:
            verify_manual_hwp3_print(doc, raw, source, read)
            generator.assert_called_once_with(read, "fixed", f"{MANUAL_HWP3_FOLDER}/create-specimen.py",
                                              MANUAL_HWP3_GENERATOR_SHA)
            for change in ({"hancom_version": "11.0.0.9136"}, {"print_method": 0}, {"job_id": self.job}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    verify_manual_hwp3_print(dict(doc, **change), raw, source, read)
            manifest["bytes"] += 1
            with self.assertRaises(ValueError):
                verify_manual_hwp3_print(doc, raw, source, read)

    def test_manual_form_print_requires_exact_human_attestation(self):
        path = "samples/hwpx/form-01.hwpx"
        pdf = "samples/hwpx/form-01-2024.pdf"
        doc = dict(input=path, pdf=pdf, source_sha256="a" * 64, pdf_sha256="b" * 64, pages=1,
                   hancom="2024", hancom_version="13.0.0.3901", print_mode="not recorded",
                   print_method="not recorded", input_preprocess="not recorded", compat="2022")
        manual = "한컴 파일 → 인쇄(Print) → PDF 출력본이라고 확인했다."
        report = (
            f"# Review\n\n## 수동 기준 PDF의 Print 출처 확인 — 2026-10-05\n\n{manual}\n"
            f"- `{pdf}` SHA-256 `{doc['pdf_sha256']}`.\n\n## Final comparison\n"
            f"- [form-01.hwpx](../../../{path}), SHA-256 `{doc['source_sha256']}` → "
            f"[독립 Print PDF](../../../{pdf}), SHA-256 `{doc['pdf_sha256']}`.\n"
        )
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as check_resources:
            verify_manual_form_print(doc, report.encode(), b"fixture")
            check_resources.assert_called_once_with(b"fixture", MANUAL_FORM_SCRIPTS, max_script_bytes=1024)
            for change in ({"source_sha256": "c" * 64}, {"print_method": 0}, {"job_id": self.job}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    verify_manual_form_print(dict(doc, **change), report.encode(), b"fixture")
            with self.assertRaises(ValueError):
                verify_manual_form_print(doc, report.replace(manual, "PDF comparison").encode(), b"fixture")

    def test_page_image_requires_the_attested_input_and_manual_print(self):
        source = b"page-image fixture"
        doc = dict(input=PAGE_IMAGE_INPUT, pdf=PAGE_IMAGE_INPUT.removesuffix(".hwpx") + "-2020.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pages=1,
                   hancom="2020", hancom_version="11.0.0.9166", print_mode="not recorded", print_method="not recorded",
                   input_preprocess="not recorded", compat="2022", reference_revision="fixed")
        note = (f"한컴 2020 11.0.0.9166 Print 1쪽이며 SHA-256 `{doc['pdf_sha256']}`다. "
                "자동 변환의 매크로 거절과 수동 정상 출력은 구분한다.").encode()
        inputs = [dict(key="api-page-image", input=doc["input"], input_sha256=doc["source_sha256"],
                       pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"])]

        def read_manifest(revision, path):
            self.assertEqual((revision, path), ("fixed", f"{PAGE_IMAGE_ROOT}/verification-inputs.json"))
            return json.dumps(inputs).encode()

        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as verify_resources:
            verify_page_image_print(doc, note, source, read_manifest)
            verify_resources.assert_called_once_with(source, PAGE_IMAGE_SCRIPTS)
            with self.assertRaisesRegex(ValueError, "manual page-image Print"):
                verify_page_image_print(dict(doc, job_id=self.job), note, source, read_manifest)
            inputs[0]["input_sha256"] = "b" * 64
            with self.assertRaisesRegex(ValueError, "reviewed input and PDF digests"):
                verify_page_image_print(doc, note, source, read_manifest)

    def test_issue665_generated_fixture_requires_its_own_print(self):
        source = b"generated test fixture"
        name = "shared-boxed-generated"
        mode = "frame_print_to_pdf_ex_one_up"
        doc = dict(input=f"{ISSUE665_INPUTS}/generated/shared-boxed.hwpx", pdf=f"pdf/issue665/{name}-2024.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pdf_bytes=95, pages=1,
                   hancom="2024", hancom_version="13.0.0.3901", print_mode=mode, print_method=0,
                   input_preprocess="not recorded", compat="2024", job_id=self.job,
                   reference_revision="fixed", reference_evidence=ISSUE665_PRINT)
        jobs = {name: dict(engine="2024", status="succeeded", job_id=self.job,
                           result=dict(engine="2024", hancom_version="13.0.0.3901", pdf_print_method=0,
                                       pdf_output_mode=mode, sha256=None, output_bytes=None, page_count=None),
                           local_pdf=dict(sha256=doc["pdf_sha256"], bytes=95, pages=1))}
        note = ("독립 기준 HWPX는 새 builder 출력에서 복사하지 않고\n"
                "측정일 2026-11-02, 96 DPI, Print profile, compat 2024")
        hashes = f"{doc['source_sha256']}  {doc['input']}\n{doc['pdf_sha256']}  {doc['pdf']}\n"
        paired = [dict(case=name, input=doc["input"], input_sha256=doc["source_sha256"],
                       pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"], backend=b) for b in ("native", "wasm")]

        def read_companion(revision, path):
            self.assertEqual(revision, "fixed")
            return {f"{ISSUE665_NOTES}/README.md": note, f"{ISSUE665_NOTES}/inputs.sha256": hashes,
                    f"{ISSUE665_NOTES}/devel-comparison.json": json.dumps({"runs": paired})}[path].encode()

        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as verify_resources:
            verify_issue665_print(doc, json.dumps(jobs).encode(), source, read_companion)
            verify_resources.assert_called_once_with(source)
            paired[0]["input_sha256"] = "b" * 64
            with self.assertRaisesRegex(ValueError, "original review links a different Print"):
                verify_issue665_print(doc, json.dumps(jobs).encode(), source, read_companion)
        self.assertIsNone(issue665_print_case(f"{ISSUE665_INPUTS}/generated/runs-roundtrip.hwpx"))

    def test_square_wrap_print_requires_the_original_job_and_reviewed_source(self):
        stem = "tac_picture_square_textbox"
        source = b"square-wrap fixture"
        doc = dict(input=f"samples/issue8282/{stem}.hwpx", pdf=f"pdf/issue8282/{stem}-2020.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pages=1,
                   hancom="2020", hancom_version="11.0.0.9136", print_mode="hancom2020_pdf_driver_one_up",
                   print_method=0, input_preprocess="not recorded", compat="2022", job_id=SQUARE_WRAP_JOBS[stem],
                   reference_evidence=SQUARE_WRAP_PRINT)
        note = (f"한컴 2020 Print PDF\n| `{stem}` | `{doc['source_sha256']}` | `{doc['pdf_sha256']}` |\n").encode()

        def read_original(revision, path):
            self.assertEqual((revision, path), (SQUARE_WRAP_REVIEW, doc["input"]))
            return source

        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_content") as verify_resources:
            verify_square_wrap_print(doc, note, source, read_original)
            verify_resources.assert_called_once_with(source)
            with self.assertRaisesRegex(ValueError, "Unrecognized square-wrap Print conditions"):
                verify_square_wrap_print(dict(doc, job_id=self.job), note, source, read_original)
            with self.assertRaises(ValueError):
                verify_square_wrap_print(doc, note, source, lambda *_: b"different original")

    def test_nested_boundary_print_requires_the_archived_job_and_both_source_hashes(self):
        source = b"synthetic nested table"
        doc = dict(input="tests/fixtures/issue7419-boundaries/page-height-28000.hwpx",
                   pdf="pdf/issue7419/page-height-28000-print-2024.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pages=3, pdf_bytes=14366,
                   hancom="2024", hancom_version="13.0.0.3901", print_mode="frame_print_to_pdf_ex_one_up",
                   print_method=0, input_preprocess="not recorded", compat="2024", job_id=self.job,
                   reference_revision="fixed", reference_evidence=NESTED_BOUNDARY_PRINT)
        note = ("세 job 모두 succeeded/download success\n"
                "`hancom_version=13.0.0.3901`, `worker_bits=32`, `backend=hwp-managed-direct-dll-host`\n"
                "`pdf_print_method=0`, `pdf_output_mode=frame_print_to_pdf_ex_one_up`\n"
                f"| page-height-28000.hwpx | {self.job} | 3 / 14,366 |\n"
                f"| [page-height-28000-print-2024.pdf](../../{doc['pdf']}) | `{doc['pdf_sha256']}` |\n")
        archive = {"files": [{"path": doc["input"], "sha256": doc["source_sha256"], "matchesExecutedBytes": True},
                             {"path": doc["pdf"], "sha256": doc["pdf_sha256"], "matchesExecutedBytes": True}]}

        def read_test_asset(_revision, _path):
            return json.dumps(archive).encode()

        with patch("archived_job_tables.layout_source", return_value="2024"), \
                patch("archived_job_tables.verify_content") as verify_resources:
            verify_nested_boundary_print(doc, note.encode(), source, read_test_asset)
            verify_resources.assert_called_once_with(source)
            with self.assertRaisesRegex(ValueError, "attest the original Print"):
                verify_nested_boundary_print(doc, note.replace(self.job, "another job").encode(), source, read_test_asset)
            archive["files"][0]["matchesExecutedBytes"] = False
            with self.assertRaisesRegex(ValueError, "execution file differs"):
                verify_nested_boundary_print(doc, note.encode(), source, read_test_asset)

    def test_title_page_print_binds_separate_jobs_and_requires_an_inert_saved_input(self):
        source = b"title page fixture"
        doc = dict(input="tests/fixtures/pr8144/nine-leading-empty.hwp",
                   pdf="pdf/title_page_start/maintainer/nine-leading-empty-2024.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pages=1, pdf_bytes=10,
                   hancom="2024", hancom_version="13.0.0.3901", print_mode="frame_print_to_pdf_ex_one_up",
                   print_method=0, input_preprocess="scripts_disabled", compat="2024", job_id=self.job,
                   reference_revision="fixed", reference_evidence=TITLE_PAGE_PRINT)
        saved = {"target": "hwp", "status": "success", "job_id": "983a63a2-10ec-4219-95be-0b29b357e54f"}
        printed = dict(job_id=self.job, input_filename="nine-leading-empty.hwp", target="pdf",
                       mime_type="application/pdf", engine="2024", hancom_version="13.0.0.3901",
                       pdf_print_method=0, pdf_output_mode=doc["print_mode"], input_preprocess="scripts_disabled",
                       sha256=doc["pdf_sha256"], pdf_page_count=1, size=10, status="success",
                       font_scope={"status": "verified"})

        def archive(save, result):
            return json.dumps({"hancom_outputs": [
                {"path": doc["input"], "sha256": doc["source_sha256"], "job": save},
                {"path": doc["pdf"], "sha256": doc["pdf_sha256"], "job": result},
            ]}).encode()

        def read_test_asset(_revision, _path):
            return b"default asset"

        with patch("archived_job_tables.layout_source", return_value="2024"), \
                patch("archived_job_tables.verify_self_contained_hwp") as check_resources:
            verify_title_page_print(doc, archive(saved, printed), source, read_test_asset)
            self.assertEqual(check_resources.call_args.args[1]["DocOptions/_LinkDoc"], bytes(520) + bytes([1, 0, 0, 0]))
            for changed in (dict(input_filename="same-host-full-row.hwp"), dict(pdf_print_method=False),
                            dict(input_preprocess="none"), dict(pdf_page_count=2)):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_title_page_print(doc, archive(saved, dict(printed, **changed)), source, read_test_asset)
            with self.assertRaises(ValueError):
                verify_title_page_print(doc, archive(dict(saved, job_id=self.job), printed), source, read_test_asset)

    def test_archived_hwp5_scripts_disabled_binds_the_saved_bytes_to_the_pdf(self):
        source = b"fixture"
        doc = dict(input=min(INERT_HWP5_INPUTS), reference_evidence=INERT_HWP5_PRINT, pdf="pdf/test.pdf",
                   source_sha256=sha256(source).hexdigest(),
                   pdf_sha256="a" * 64, pages=3, job_id=self.job, hancom="2020", hancom_version="11.0.0.9136",
                   print_mode="hancom2020_pdf_driver_one_up", print_method=0, input_preprocess="scripts_disabled",
                   compat="2022", pdf_bytes=10)
        row = dict(input=doc["input"], input_sha256=doc["source_sha256"], pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"],
                   pages=3, job_id=self.job, engine="2020", hancom_version=doc["hancom_version"],
                   pdf_output_mode=doc["print_mode"], pdf_print_method=0, input_preprocess="scripts_disabled", bytes=10)
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_factory_hwp") as verify_resources:
            verify_inert_hwp5_print(doc, json.dumps({"records": [row]}).encode(), source, None)
            verify_resources.assert_called_once_with(doc, source, None)
            for changed in (dict(input_preprocess="none"), dict(input_sha256="c" * 64), dict(pdf_print_method=False)):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_inert_hwp5_print(doc, json.dumps({"records": [dict(row, **changed)]}).encode(), source, None)

    def test_nested_edge_print_uses_its_own_archived_2024_profile(self):
        source = b"stored nested input"
        doc = dict(input=min(NESTED_EDGE_INPUTS), reference_evidence=NESTED_EDGE_PRINT, pdf="pdf/test.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="a" * 64, pages=1, job_id=self.job,
                   hancom="2024", hancom_version="13.0.0.3901", print_mode="frame_print_to_pdf_ex_one_up",
                   print_method=0, input_preprocess="scripts_disabled", compat="2022", pdf_bytes=10)
        row = dict(input=doc["input"], input_sha256=doc["source_sha256"], pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"],
                   pdf_page_count=1, job_id=self.job, engine="2024", hancom_version=doc["hancom_version"],
                   pdf_output_mode=doc["print_mode"], pdf_print_method=0, input_preprocess="scripts_disabled", bytes=10)
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_factory_hwp") as check_resources:
            verify_inert_hwp5_print(doc, json.dumps([row]).encode(), source, None)
            check_resources.assert_called_once_with(doc, source, None)
            for changed in (dict(pdf_page_count=2), dict(engine="2020"), dict(pdf_output_mode="hancom2020_pdf_driver_one_up")):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_inert_hwp5_print(doc, json.dumps([dict(row, **changed)]).encode(), source, None)

    def test_group_antialiasing_receipt_binds_relative_source_and_pdf_to_its_archive(self):
        source = b"stored group input"
        input_name = "inputs/hwp/pr8041-case-1-before.hwp"
        pdf_name = "pdf/hwp/pr8041-case-1-before-2020.pdf"
        doc = dict(input=f"{GROUP_GEOMETRY_FOLDER}/{input_name}", reference_evidence=GROUP_GEOMETRY_PRINT,
                   pdf=f"{GROUP_GEOMETRY_FOLDER}/{pdf_name}", source_sha256=sha256(source).hexdigest(),
                   pdf_sha256="a" * 64, pages=1, job_id=self.job, hancom="2020", hancom_version="11.0.0.9136",
                   print_mode="hancom2020_pdf_driver_one_up", print_method=0,
                   input_preprocess="scripts_disabled", compat="2022", pdf_bytes=10)
        row = {"input": input_name, "pdf": pdf_name, "input_sha256": doc["source_sha256"],
               "pdf_sha256": doc["pdf_sha256"], "backends": {"native": {"whole_pages": 1}, "wasm": {"whole_pages": 1}},
               "print": {"engine": "2020", "hancom_version": doc["hancom_version"], "job_id": self.job,
                         "pdf_output_mode": doc["print_mode"], "pdf_print_method": 0, "input_preprocess": "scripts_disabled"}}
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_factory_hwp") as check_resources:
            verify_inert_hwp5_print(doc, json.dumps({"cases": {"before": row}}).encode(), source, None)
            check_resources.assert_called_once_with(doc, source, None)
            row["pdf"] = "pdf/hwp/pr8041-case-2-before-2020.pdf"
            with self.assertRaises(ValueError):
                verify_inert_hwp5_print(doc, json.dumps({"cases": {"before": row}}).encode(), source, None)

    def test_active_field_print_preserves_each_saved_paths_job_and_pdf(self):
        source = b"same bytes saved to two paths"
        input_name = "inputs/group-after.hwp"
        pdf_name = "pdf/group-after-hwp-2020.pdf"
        doc = dict(input=f"{ACTIVE_FIELD_FOLDER}/{input_name}", reference_evidence=ACTIVE_FIELD_PRINT,
                   pdf=f"{ACTIVE_FIELD_FOLDER}/{pdf_name}", source_sha256=sha256(source).hexdigest(),
                   pdf_sha256="a" * 64, pages=1, job_id=self.job, hancom="2020", hancom_version="11.0.0.9136",
                   print_mode="hancom2020_pdf_driver_one_up", print_method=0, input_preprocess="scripts_disabled",
                   compat="2022", pdf_bytes=10)
        entry = dict(input=input_name, pdf=pdf_name, input_sha256=doc["source_sha256"], pdf_sha256=doc["pdf_sha256"],
                     job_id=self.job, backends={"native": {"whole_pages": 1}, "wasm": {"whole_pages": 1}},
                     print=dict(engine="2020", hancom_version=doc["hancom_version"],
                                pdf_output_mode=doc["print_mode"], pdf_print_method=0,
                                input_preprocess="scripts_disabled"))
        duplicate = dict(entry, input="inputs/ungroup-before.hwp", job_id="6184ff00-5227-4871-a891-824dffc37076",
                         pdf="pdf/ungroup-before-hwp-2020.pdf", pdf_sha256="b" * 64)
        raw = json.dumps({"cases": {"after": entry, "before": duplicate}}).encode()
        with patch("archived_job_tables.layout_source", return_value="2022"), \
                patch("archived_job_tables.verify_factory_hwp") as check_resources:
            verify_inert_hwp5_print(doc, raw, source, None)
            check_resources.assert_called_once_with(doc, source, None)
            for field in ("job_id", "pdf_sha256"):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    verify_inert_hwp5_print(dict(doc, **{field: duplicate[field]}), raw, source, None)

    def test_legacy_hwp3_print_is_bound_to_the_reviewed_format_and_resources(self):
        source = b"HWP Document File V3.00"
        row = dict(source=LEGACY_HWP3_INPUT, source_sha256=LEGACY_HWP3_SHA, pdf=LEGACY_HWP3_PDF,
                   pdf_sha256="a" * 64, pages=36, job_id=self.job, engine="2020", hancom_version="11.0.0.9136",
                   output_mode="hancom2020_pdf_driver_one_up", print_method=0)
        raw = json.dumps(row).encode()
        doc = dict(input=row["source"], source_sha256=row["source_sha256"], pdf=row["pdf"],
                   pdf_sha256=row["pdf_sha256"], pages=36, job_id=self.job, hancom=row["engine"],
                   hancom_version=row["hancom_version"], print_mode=row["output_mode"], print_method=0,
                   compat="2022", input_preprocess="not recorded", reference_revision="b" * 40)
        with patch("archived_job_tables.checked_asset") as test_evidence:
            verify_legacy_hwp3_print(doc, raw, source, None)
            test_evidence.assert_called_once_with(None, doc["reference_revision"], LEGACY_HWP3_RESOURCE_TEST,
                                                  LEGACY_HWP3_RESOURCE_TEST_SHA)
            with self.assertRaises(ValueError):
                verify_legacy_hwp3_print(doc, raw, b"HWP Document File", None)
            for changed in (dict(source_sha256="c" * 64), dict(pages=35), dict(input_preprocess="scripts_disabled")):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_legacy_hwp3_print(dict(doc, **changed), raw, source, None)

    def test_saved_textbox_alias_requires_the_same_original_and_print_mode(self):
        source = b"stored HWP fixture"
        original = "tests/fixtures/pr8309/textbox-saved-default.hwp"
        pdf = "pdf/pr8309/textbox-saved-default-2024.pdf"
        row = dict(input=original, input_sha256=sha256(source).hexdigest(), pdf=pdf, pdf_sha256="b" * 64,
                   job_id=self.job, status="succeeded", engine="2024", hancom_version="13.0.0.3901",
                   pdf_print_method=0, pdf_output_mode="frame_print_to_pdf_ex_one_up")
        doc = dict(reference_evidence=TEXTBOX_PRINT, reference_revision="a" * 40,
                   input="tests/fixtures/pr8309-latest/textbox-saved-top.hwp", source_sha256=row["input_sha256"],
                   pdf=pdf, pdf_sha256=row["pdf_sha256"], job_id=self.job, pages=1, compat="2024",
                   hancom=row["engine"], hancom_version=row["hancom_version"], print_method=0,
                   print_mode=row["pdf_output_mode"], input_preprocess="not recorded")

        def read(_revision, path):
            return source if path == original else b"factory blank snippet"

        with patch("archived_job_tables.layout_source", return_value="2024"), \
                patch("hwp_print_alias.verify_self_contained_hwp") as check_resources:
            verify_saved_input_print(doc, json.dumps([row]).encode(), source, read)
            self.assertTrue(check_resources.called)
            for changed in (dict(input=original.replace("default", "center")), dict(pdf_sha256="c" * 64),
                            dict(print_method=False), dict(input_preprocess="none")):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verify_saved_input_print(dict(doc, **changed), json.dumps([row]).encode(), source, read)
            with self.assertRaises(ValueError):
                verify_saved_input_print(doc, json.dumps([row, row]).encode(), source, read)
            with self.assertRaises(ValueError):
                verify_saved_input_print(doc, json.dumps([row]).encode(), source, lambda *_: b"changed")

    def test_saved_color_print_attestation_is_exact_and_uses_blank_stream_check(self):
        source = b"stored document"
        stem = "hancom-color-probe-2024"
        doc = dict(reference_revision="1" * 40, input=f"{COLOR_CONTROLS}/{stem}.hwp", pdf=f"pdf/issue7751/{stem}.pdf",
                   source_sha256=sha256(source).hexdigest(), pdf_sha256="b" * 64, pdf_bytes=32, pages=1, compat="2024",
                   hancom="2024", hancom_version="13.0.0.3901", print_method=0, print_mode="frame_print_to_pdf_ex_one_up",
                   input_preprocess="not recorded", job_id=self.job)
        row = (f"| `{stem}` | [{len(source)}bytes](../../{doc['input']}) / `{doc['source_sha256']}` | "
               f"[32bytes]({stem}.pdf) / `{doc['pdf_sha256']}` | `24fd08eb-4746-41b2-bc8f-d382235d7011` | `{self.job}` |\n")
        note = ("한컴2024 `13.0.0.3901`, `PrintMethod=0`,\n`frame_print_to_pdf_ex_one_up`, 각1쪽.\n"
                "**그 저장된 바이트**를 독립 Print PDF로 인쇄했다.\n\n"
                "| 이름 | 입력 HWP / SHA-256 | Print PDF / SHA-256 | 한컴 저장 job | 한컴 인쇄 job |\n"
                "| --- | --- | --- | --- | --- |\n" + row)
        read = lambda _rev, filename: filename.encode()
        with patch("archived_job_tables.layout_source", return_value="2024"), \
             patch("hwp_print_alias.verify_self_contained_hwp") as verify:
            verify_saved_color_print(doc, note.encode(), source, read)
            self.assertEqual(verify.call_args.args[0], source)
            self.assertEqual(verify.call_args.args[1]["DocOptions/_LinkDoc"], bytes(524))
            for invalid in (note + row, note.replace("PrintMethod=0", "PrintMethod=1"),
                            note.replace("[32bytes]", "[33bytes]")):
                with self.assertRaises(ValueError):
                    verify_saved_color_print(doc, invalid.encode(), source, read)
            with self.assertRaises(ValueError):
                verify_saved_color_print(dict(doc, input_preprocess="none"), note.encode(), source, read)

    def test_restored_resource_preserves_the_hwp_receipt_and_file_hashes(self):
        source, pdf = "resource-restored.hwp", "resource-restored-hwp-hancom2024.pdf"
        receipt = ("input_format\tjob_id\tengine\thancom_version\tinput_preprocess\tpdf_print_method\tpdf_output_mode\tpages\n"
                   f"hwp\t{self.job}\t2024\t13.0.0.3901\tnone\t0\tframe_print_to_pdf_ex_one_up\t162\n").encode()
        input_sha, pdf_sha = "a" * 64, "b" * 64
        files = {RESOURCE_RESTORED_RECEIPTS: receipt, f"{RESOURCE_RESTORED}/files.tsv": (
            f"file\trole\tbytes\tsha256\n{source}\tinput\t12\t{input_sha}\n{pdf}\tPrint\t32\t{pdf_sha}\n").encode()}
        doc = dict(input=f"{RESOURCE_RESTORED}/{source}", pdf=f"{RESOURCE_RESTORED}/{pdf}", source_sha256=input_sha,
                   pdf_sha256=pdf_sha, pdf_bytes=32, compat="2024", hancom="2024", hancom_version="13.0.0.3901",
                   print_method=0, print_mode="frame_print_to_pdf_ex_one_up", input_preprocess="none", pages=162,
                   reference_revision="1" * 40, print_note=RESOURCE_RESTORED_RECEIPTS,
                   print_note_sha256=sha256(receipt).hexdigest(), job_id=self.job)
        note = (f"여기의 `resource-restored.*`와 Print는 **실제 편집 복원본**이다. "
                f"| [HWP]({source}) | [한컴2024 PDF]({pdf}) |").encode()
        verify_restored_resource_print(doc, note, lambda _, path: files[path])
        for field, value in (("input", f"{RESOURCE_RESTORED}/resource-restored.hwpx"),
                             ("job_id", "24fd08eb-4746-41b2-bc8f-d382235d7011"), ("pdf_sha256", "c" * 64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_restored_resource_print(dict(doc, **{field: value}), note, lambda _, path: files[path])

    def test_saved_fonts_require_exact_pairs_in_both_archived_tables(self):
        source = f"{SAVED_FONT_INPUTS}/body-list-typed-hwpx.hwpx"
        pdf = f"{SAVED_FONT_PDFS}/body-list-typed-hwpx-2020.pdf"
        input_sha, pdf_sha = "a" * 64, "b" * 64
        stage2 = ("backend\tgroup\tinput_sha256\treference_sha256\n"
                  f"native\tcandidate-prints\t{input_sha}\t{pdf_sha}\n"
                  f"wasm\tcandidate-prints\t{input_sha}\t{pdf_sha}\n").encode()
        stage3 = ("backend\trasterizer\tinput_repository_path\treference_repository_path\tinput_sha256\treference_sha256\n"
                  f"native\tpng\t{source}\t{pdf}\t{input_sha}\t{pdf_sha}\n"
                  f"wasm\tpng\t{source}\t{pdf}\t{input_sha}\t{pdf_sha}\n").encode()
        review = "최종 저장본18개는 2단계 독립 Print 입력과 SHA-256이 같아 Print를 재사용했다.".encode()
        note = ("변경한 실제 Native 저장본과 Studio 편집·undo/redo 뒤 저장본을 각각 Hancom2020 Print했다.\n"
                "바이트가 같은 입력만 SHA-256으로 alias 처리했다.\n"
                "actual engine2020, Hancom `11.0.0.9136`, `pdf_print_method=0`,\n"
                "`hancom2020_pdf_driver_one_up`을 확인했다.").encode()
        doc = dict(reference_revision="c" * 40, input=source, pdf=pdf, source_sha256=input_sha, pdf_sha256=pdf_sha,
                   print_note=SAVED_FONT_STAGE3, print_note_sha256=sha256(stage3).hexdigest(),
                   hancom="2020", hancom_version="11.0.0.9136", print_method=0,
                   print_mode="hancom2020_pdf_driver_one_up", input_preprocess="none", compat="2022", pages=1)
        files = {SAVED_FONT_STAGE2: stage2, SAVED_FONT_STAGE3: stage3, SAVED_FONT_REVIEW: review}
        read = lambda _rev, name: files[name]
        verify_saved_font_print(doc, note, read)
        files[SAVED_FONT_STAGE2] += f"wasm\tcandidate-prints\t{input_sha}\t{'d' * 64}\n".encode()
        with self.assertRaisesRegex(ValueError, "both archived Print tables"):
            verify_saved_font_print(doc, note, read)
        files[SAVED_FONT_STAGE2] = stage2
        files[SAVED_FONT_STAGE3] = stage3.replace(pdf.encode(), b"pdf/issue8109/print/earlier-edition-2020.pdf")
        with self.assertRaisesRegex(ValueError, "both archived Print tables"):
            verify_saved_font_print(dict(doc, print_note_sha256=sha256(files[SAVED_FONT_STAGE3]).hexdigest()), note, read)

    def example(self, note, source, page_count=1):
        header, product, version, mode, conditions = TABLES[note]
        row = dict(reference_evidence=note, hancom=product, hancom_version=version, print_mode=mode,
                   input=source, pdf="pdf/doc.pdf", source_sha256="a"*64, pdf_sha256="b"*64,
                   pages=page_count, job_id=self.job)
        body = ("\n".join(conditions) + "\n\n" + header + "\n|---|---|---|---|---|\n")
        return row, body

    def test_caption_uses_the_table_directory_and_scripts_disabled(self):
        path = str(Path(CAPTIONS).parent / "doc.hwp")
        row, body = self.example(CAPTIONS, path)
        row["input_preprocess"] = "scripts_disabled"
        line = f"| `doc.hwp` | `{'a'*64}` | [doc.pdf](../../../pdf/doc.pdf) | `{'b'*64}` | `{self.job}` |\n"
        verify_archived_table_row(row, (body + line).encode())
        for fields in ({"input": "samples/doc.hwp"}, {"input_preprocess": "none"}, {"pages": 2}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                verify_archived_table_row(dict(row, **fields), (body + line).encode())
        with self.assertRaises(ValueError):
            verify_archived_table_row(row, (body + line + line).encode())

    def test_only_resized_controls_inherit_the_shared_build(self):
        root = Path(CELL_CONTROLS).parent
        for subdir, accepted in (("inputs/controls", True), ("samples", False)):
            path = str(root / subdir / "width.hwpx")
            row, body = self.example(CELL_CONTROLS, path)
            row["input_preprocess"] = "none"
            line = (f"| [width.hwpx]({subdir}/width.hwpx) / [PDF](../../../../pdf/doc.pdf) "
                    f"| `{'a'*64}` | `{'b'*64}` | `{self.job}` |")
            if accepted:
                verify_archived_table_row(row, (body + line).encode())
            else:
                with self.assertRaises(ValueError):
                    verify_archived_table_row(row, (body + line).encode())

    def test_original_cell_axis_rows_bind_both_links_to_the_exact_job(self):
        source, label = next(iter(CELL_ORIGINALS.items()))
        row, _ = self.example(CELL_CONTROLS, source)
        row["input_preprocess"] = "none"
        leaf = Path(source).name
        body = (
            "보존 입력을 수정하지 않은 채 MCP의 한컴 2020 Print로 출력했다.\n"
            "실제 제품 버전은 `11.0.0.9136`, engine `2020`, `pdf_print_method=0`, `input_preprocess=none`\n"
            "\n| 입력 | 입력 SHA-256 | PDF SHA-256 | Print job ID |\n|---|---|---|---|\n"
            f"| `{label}` | `{'a'*64}` | `{'b'*64}` | `{self.job}` |\n\n"
            f"- {label}: [HWPX](inputs/{leaf}) /\n  [독립 Print PDF](../../../../pdf/doc.pdf)\n"
        )
        verify_archived_table_row(row, body.encode())
        for item, alternative in ((leaf, "other.hwpx"), ("doc.pdf", "other.pdf"),
                                  ("`pdf_print_method=0`", "`pdf_print_method=1`")):
            with self.subTest(field=item), self.assertRaises(ValueError):
                verify_archived_table_row(row, body.replace(item, alternative).encode())

    def test_crop_report_does_not_borrow_another_passages_mode(self):
        row = dict(reference_evidence=CROP_REPORT, input=f"{CROP_INPUTS}/line-cache-candidate.hwpx",
                   pdf="pdf/issue8136/cache.pdf", source_sha256="a"*64, pdf_sha256="b"*64, hancom="2020",
                   hancom_version="11.0.0.9136", print_mode="not recorded", input_preprocess="none", pages=12)
        body = (
            f"[실제 저장본](../assets/issue_8136/followup8438-crop/line-cache-candidate.hwpx)의 SHA-256은 `{'a'*64}`다.\n"
            "`export-hwpx --verify --verify-pages`는 IR 차이 0건과 전후 12쪽을 보고했다.\n\n"
            "저장본 자체를 한컴 2020 `11.0.0.9136`에서 전처리 없이 Print한\n"
            f"[PDF](../../../pdf/issue8136/cache.pdf)의 SHA-256은 `{'b'*64}`이며, Print method 0, one-up이다.\n\n"
            "A different document reported `pdf_output_mode=hancom2020_pdf_driver_one_up`."
        ).encode()
        verify_archived_table_row(row, body)
        for changed in (dict(pages=11), dict(print_mode="hancom2020_pdf_driver_one_up"),
                        dict(pdf="pdf/issue8136/other.pdf"), dict(input_preprocess="scripts_disabled")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify_archived_table_row(dict(row, **changed), body)

    def test_end_run_independent_one_up_does_not_invent_a_method_number(self):
        root = "samples/issue7626"
        row = dict(input=f"{root}/end-run-two-lines.hwp", pdf="pdf/issue7626/end-run-two-lines-hwp-2020.pdf",
                   source_sha256="a"*64, pdf_sha256="b"*64, hancom="2020", hancom_version="11.0.0.9136",
                   print_mode="one-up", print_method="not recorded", input_preprocess="none", pages=2)
        report = ("한컴2020 `11.0.0.9136`, 전처리 없음, session0, 1-up Print의 독립 PDF다.\n"
                  f"| `{row['input']}` | `{'a'*64}` |\n| `{row['pdf']}` | `{'b'*64}` |\n").encode()
        note = ("원본 HWPX의 한컴 2020 1-up Print 출력, 2쪽\n재저장 HWP 자체의 한컴 2020 1-up Print 출력, 2쪽\n"
                "두 형식 각각의 독립 1-up Print는 `pdf/issue7626/end-run-two-lines-{hwpx,hwp}-2020.pdf`에 보존한다.\n"
                f"`{'a'*64}` `{'b'*64}`\n").encode()
        verify_end_run_report(row, report, note)
        for changed in (dict(print_method=0), dict(pdf="pdf/issue7626/end-run-two-lines-hwpx-2020.pdf"), dict(pages=1)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify_end_run_report(dict(row, **changed), report, note)

    def test_saved_document_has_its_own_path_and_print_page_count(self):
        path = str(Path(SAVED).parent / "saved.hwpx")
        row, body = self.example(SAVED, path, 29)
        row["input_preprocess"] = "not recorded"
        line = (f"| [저장 HWPX](saved.hwpx) | `{'a'*64}` | [29쪽](../../../../../pdf/doc.pdf) "
                f"| `{'b'*64}` | `{self.job}` |")
        verify_archived_table_row(row, (body + line).encode())
        for old, new in (("saved.hwpx", "original.hwp"), ("29쪽", "28쪽"), ("13.0.0.3901", "13.0.0.4000")):
            with self.subTest(field=old), self.assertRaises(ValueError):
                verify_archived_table_row(row, (body + line).replace(old, new).encode())

    def test_nested_frame_hwp_preprocessing_cannot_be_applied_to_the_original_hwpx(self):
        row = dict(input="samples/issue1949_giant_cell_nested_tables_perf.hwpx",
                   pdf="pdf/issue1949-original-print-20261024/original-hwpx-2020.pdf",
                   source_sha256="a"*64, pdf_sha256="b"*64, job_id=self.job,
                   hancom="2020", hancom_version="11.0.0.9136", print_mode="hancom2020_pdf_driver_one_up",
                   print_method=0, input_preprocess="none", pages=115, compat="2022")
        report = ("둘 다 원문 그대로 PrintMethod=0 전체 출력이다.\n"
                  f"- `{row['input']}`: SHA-256 `{row['source_sha256']}`.\n"
                  f"  기준: [`original-hwpx-2020.pdf`](../../{row['pdf']}),\n"
                  f"  SHA-256 `{row['pdf_sha256']}`, engine 2020, 115쪽.\n  MCP job `{self.job}`.\n").encode()
        note = (f"| HWPX | 2020 `11.0.0.9136` | 115 | `{self.job}` | `{row['pdf_sha256']}` |\n"
                "둘 다 PrintMethod 0이다. 2024는 `frame_print_to_pdf_ex_one_up`, 2020은\n"
                "`hancom2020_pdf_driver_one_up`이다. HWP는 알려진 빈 스크립트 placeholder를\n"
                "해시 대조한 후 비활성화했고, HWPX에는 스크립트가 없다. 원본은 변경하지 않았다.\n").encode()
        verify_original_nested_frame(row, report, note)
        with self.assertRaises(ValueError):
            verify_original_nested_frame(dict(row, input_preprocess="scripts_disabled"), report, note)
        with self.assertRaises(ValueError):
            verify_original_nested_frame(row, report, note.replace(b"| HWPX |", b"| HWP |"))
