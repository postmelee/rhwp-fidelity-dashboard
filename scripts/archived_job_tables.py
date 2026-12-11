"""Authenticate original paths and desktop Print conditions in archived reviews."""
import csv
from hashlib import sha256
import json
from io import BytesIO, StringIO
import posixpath
import re
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import ZipFile
import zlib

from archived_9074_annotations import ARCHIVED_ANNOTATION_TYPES, ArchivedAnnotations
import archived_coanchored_hwp
import archived_form_title_hwp
import archived_next10_hwp
import archived_reviewed_image_original_prints
import archived_no_lineseg_hwp
import archived_integration_prints
import archived_worklife_original_print
import archived_equation_saved_prints
import archived_font_and_layout_controls
import archived_october05_prints
import archived_october08_prints
import archived_october19_prints
import archived_issue7620_cellbreak_prints
import archived_pr7704_reflow_prints
import archived_preservation_control_prints
import archived_regression_2024_prints
import archived_leading_tracking_print
import archived_independent_layout_diagnostics
import archived_equation_exam_original_prints
import archived_november_authored_table_prints
import archived_november_page_layout_prints
import archived_october_method0_originals
import archived_origin_marker_print
import archived_rowbreak_desktop_print
import archived_pr7468_original_prints
import archived_issue7445_picture_original_prints
import archived_8136_7593_original_prints
import archived_8153_8438_7445_original_prints
import archived_7653_7655_6551_original_prints
import archived_5734_6776_original_prints
import archived_7618_7998_original_prints
import archived_7619_square_original_prints
import archived_9081_microsoft_original_prints
import archived_8976_9064_9065_desktop_prints
import archived_7611_masked_vpos_print
import archived_7727_edited_save_print
import archived_8658_9201_original_prints
import archived_9167_footnote_prints
import archived_8165_rebase_original_prints
import archived_8642_report838_original
import archived_3307_outline_original
import archived_7617_boundary_hwpx
import archived_hml_exambank_saved_prints
import archived_7642_border_pattern_independent_prints
import archived_6029_icao_original_print
import archived_8364_caption_original_prints
import archived_7344_reviewed_original_prints
import archived_8955_line_break_original_prints
import archived_7216_7232_9060_original_prints
import archived_7218_7234_8282_original_prints
import archived_task2097_original_print
import archived_december_terminal_prints
import archived_issue10041_original_prints
import archived_pr9071_margin_prints
import archived_task1749_prints
import archived_legacy_chart_prints
import archived_semanticist_20261015
import archived_next10_edited_hwp
import archived_number_shapes_hwp
import archived_7642_shapes
import archived_page_border_hwp
import archived_picture_controls
import archived_scattered_table_hwp
import archived_topology_hwp
from archived_declaration_hwp import HWP_DECLARATION_PRINTS, verify_declaration_hwp, verify_declaration_pdf
from archived_hwpx_controls import verified_filled_field_nodes
from archived_split_print import split_print_preprocess, verify_split_print
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import JOB, MODES, checked_asset, layout_source, relative
from recovered_print_tables import RECOVERED_NOTES, verify_content, verify_recovered_print


CAPTIONS = "tests/fixtures/issue1470_authored_caption_numbering/README.md"
TITLE_PAGE_PRINT = "mydocs/pr/assets/pr_8144/provenance.json"
TITLE_PAGE_CONTROLS = {
    "nine-leading-empty-page-break": 2,
    "nine-leading-empty": 1,
    "same-host-full-row": 1,
    "same-host-with-spare-width": 1,
}
NESTED_BOUNDARY_PRINT = "mydocs/working/task_m100_7419_stage7.md"
NESTED_BOUNDARY_INPUTS = "mydocs/pr/assets/pr8286_8226_integration/resync/inputs-commit-verification.json"
NESTED_BOUNDARY_PAGES = {"page-height-28000": 3, "partial-nested-width-wrap": 2, "partial-nested-wrapper": 2}
SQUARE_WRAP_PRINT = "mydocs/pr/assets/issue_8282/integration-planet6897/README.md"
# PR #8402's Print evidence names these jobs and the exact 2020 one-up conditions.
SQUARE_WRAP_REVIEW = "1990cf5db31d8ecf7ea512000076c5c119e8aa64"
SQUARE_WRAP_JOBS = {
    "tac_picture_square_textbox": "c4a2d004-d8fa-4cd4-8284-850a30ba3e4a",
    "tac_picture_square_textbox_overlap": "792e6191-8725-434c-b8b1-1d938269b8a4",
    "tac_picture_square_picture_overlap": "925eabc3-9c0d-44b5-8d09-f65deb34a884",
}
ISSUE665_NOTES = "mydocs/tech/investigations/issue-665"
ISSUE665_PRINT = f"{ISSUE665_NOTES}/print-provenance.json"
ISSUE665_INPUTS = "tests/fixtures/issue665"
ISSUE665_REFERENCES = {"above", "below", "between", "format-bmp", "format-gif", "format-jpg", "format-tif",
                       "inline", "mixed", "runs", "shared-boxed"}
PAGE_IMAGE_REVIEW = "mydocs/pr/archives/pr_7661_review.md"
PAGE_IMAGE_ROOT = "tests/fixtures/issue7661_backgrounds"
PAGE_IMAGE_INPUT = f"{PAGE_IMAGE_ROOT}/verification/api-page-image.hwpx"
PAGE_IMAGE_SCRIPTS = {
    "Scripts/headerScripts.js": "f23abe459e32a899af2081e05752afe193fb00489405be94799b3658b7d5688f",
    "Scripts/sourceScripts.js": "b183762f7dbf29e929380375746fa20260925f89cbfa284a29cf7ab611b8f77a",
}
MANUAL_FORM_REVIEW = "mydocs/pr/archives/pr_7578_review.md"
MANUAL_FORM_INPUTS = {"samples/hwpx/form-01.hwpx", "tests/fixtures/form-password/edit-password.hwpx"}
MANUAL_MULTILINE_FOLDER = "mydocs/pr/assets/pr_7589_form_multiline"
MANUAL_MULTILINE_PRINT = f"{MANUAL_MULTILINE_FOLDER}/README.md"
MANUAL_MULTILINE_INPUTS = {
    f"{MANUAL_MULTILINE_FOLDER}/pr7589-multiline-{option}.hwpx" for option in ("false", "true")
}
# Both forms have empty document-open/new callbacks and the same local combo-box click handler.
MANUAL_FORM_SCRIPTS = {
    "Scripts/headerScripts": "e1499bcdb67ecf9731a18a647c761edf7dc14769ca3beac08422bf8bcb81e3ee",
    "Scripts/sourceScripts": "4a801411eb58e9b61996667532ab1e0a584639178e52f65109267bdd99d976ae",
}
EDIT_BOUNDARY_REVIEW = "mydocs/pr/assets/pr9063/evidence.md"
EDIT_BOUNDARY_PRINTS = {
    "samples/issue8660/picture_in_front_after_table_fits_6px.hwp": (1, "Hwp 2020 8824.32768.0.1986"),
    "samples/issue8660/rect_top_and_bottom_over_12px.hwp": (2, "Hwp 2020 34.32768.0.0"),
    "mydocs/pr/assets/pr9063/correction-inputs/wasm-hwpx-edit.hwp": (2, "Hwp 2020 2907.35480.0.0"),
}
SUCCESSOR_FOLDER = "mydocs/pr/assets/computed_successor_spacing_20261025"
SUCCESSOR_REPORT = f"{SUCCESSOR_FOLDER}/README.md"
SUCCESSOR_INPUTS = {
    f"{SUCCESSOR_FOLDER}/inputs/split-successor-{spacing}-{fmt}.{fmt}": pages
    for spacing, pages in (("before-0", 2), ("before-30000", 2), ("before-105000", 2),
                           ("multiline-before-105000", 3))
    for fmt in ("hwp", "hwpx")
}
CARET_AXIS_FOLDER = "tests/fixtures/char_overlap_caret_axis"
CARET_AXIS_REPORT = f"{CARET_AXIS_FOLDER}/README.md"
CARET_AXIS_TABLE = "mydocs/pr/assets/issue_7819_caret_axis/source_evidence.tsv"
CARET_AXIS_PDF_CREATORS = {
    f"{CARET_AXIS_FOLDER}/nonbmp-endnote-true.hwp": "Hwp 2020 65.82.0.87",
    f"{CARET_AXIS_FOLDER}/same-anchor-terminal-false-note-first-false-right.hwpx": "Hwp 2020 0.35840.0.0",
    f"{CARET_AXIS_FOLDER}/single-payload.hwp": "Hwp 2020 433.0.0.4",
}
POINT_SUPPLIER_FOLDER = "mydocs/pr/assets/verified_point_suppliers_20261025"
POINT_SUPPLIER_PRINT = f"{POINT_SUPPLIER_FOLDER}/README.md"
POINT_SUPPLIER_STEMS = {"arial", "gulim", "hcr-batang"}
ADAPTER_FOLDER = "mydocs/pr/assets/computed_empty_host_line_20261020/public_api_originals"
ADAPTER_PRINT = f"{ADAPTER_FOLDER}/provenance.json"
ADAPTER_PRINT_INPUTS = {f"{ADAPTER_FOLDER}/inputs/{part}-adapter-hwp.hwp" for part in ("offset", "padding")}
PARTIAL_TABLE_PRINT = "mydocs/pr/assets/hyunmyungjanelee-20261106/desktop-reference-results.json"
PARTIAL_TABLE_INPUT = "samples/issue8579/partial_table_control_only_para.hwp"
PARTIAL_TABLE_PDF = "pdf/issue8579/partial_table_control_only_para-2020.pdf"
CAPTION_LADDER_REPORT = "mydocs/pr/archives/pr_9214_review.md"
CAPTION_LADDER_INPUT = "samples/issue6044/156513948.hwpx"
CAPTION_LADDER_ARCHIVED_INPUT = "samples/issue9213/labor-survey-2022h1-caption-ladder.hwpx"
CAPTION_LADDER_PDF = "pdf/issue9213/labor-survey-2022h1-caption-ladder-2024.pdf"
REFLOWED_CELL_REPORT = "mydocs/pr/archives/pr_9004_review.md"
REFLOWED_CELL_INPUT = "samples/issue8995/reflowed_cell_tac_after_spaces.hwpx"
REFLOWED_CELL_PDF = "pdf/issue8995/reflowed_cell_tac_after_spaces-2020.pdf"
BITMAP_PALETTE_REPORT = "mydocs/pr/assets/issue7642/bitmap_visible_palette_20261019/README.md"
BITMAP_PALETTE_ROOT = "pdf/issue7642-bitmap-crop-palette-print-20261019/bitmap-crop-palette-controls"
NUMBERING_PRINT_ROOT = "mydocs/pr/assets/semanticist21_20261105/validation-r6"
NUMBERING_PRINT_REPORT = f"{NUMBERING_PRINT_ROOT}/print-sources.md"
RESIDUAL_2024_PRINT_ROOT = "pdf/issues7813_8100"
RESIDUAL_2024_PRINT_REPORT = f"{RESIDUAL_2024_PRINT_ROOT}/README.md"
PASTE_PRINT = "mydocs/pr/archives/pr_7508_review_20261005.md"
PASTE_INPUTS = "mydocs/pr/assets/semanticist21-20261005/pr7508"
PASTE_PDFS = "pdf/semanticist21-20261005/pr7508/mcp"
PASTE_JOBS = {
    "pr7508-internal-paste": "f4c76394-d428-4ed2-b3d1-9fa0470f3cfc",
    "pr7508-foreign-paste": "d00f95fe-f68a-44a9-8628-d4cfe80fb138",
}
GIANT_CELL_INPUT = "samples/issue1949_giant_cell_nested_tables_perf.hwp"
GIANT_CELL_PDF = "pdf/issue1949-original-print-20261024/original-hwp-2024.pdf"
GIANT_CELL_JOB = "ae492a86-fbf1-403e-a0c9-4e07e3ec16cc"
SAMPLE16_PRINT_TABLE = "mydocs/pr/archives/pr_7600_review_impl.md"
SAMPLE16_PRINT_NOTE = "mydocs/pr/assets/stored_shape_host_frame_20261020/README.md"
SAMPLE16_PRINT_INPUT = "samples/hwp3-sample16-hwp5.hwp"
SAMPLE16_PRINT_ALIAS = "mydocs/pr/assets/issue7445/hwp3-sample16-hwp5.hwp"
SAMPLE16_PRINT_ALIASES = (SAMPLE16_PRINT_ALIAS, "samples/hwp3-sample16-hwp5-2010.hwp",
                          "mydocs/pr/assets/issue7445/hwp3-sample16-hwp5-2010.hwp")
SAMPLE16_PRINT_SHA = "6a3cdf2c148bf39f40ab06e847767e7f722543fce59e6ee4328ef44b835f3f45"
SAMPLE16_PRINT_PDF = "mydocs/pr/assets/pr_7600_control_print_20261006/input-17-hwp3-sample16-hwp5-2024.pdf"
SAMPLE16_PRINT_JOB = "228402de-7723-4344-8823-9a71a65c2ead"
SAMPLE16_ALIAS_POLICY = "reviewed-sample16-hwp-v1"
CONTROL_7600_PRINTS = {
    "samples/3-09월_교육_통합_2022.hwp": (
        1, 23, 23, "40c81c4e-94c4-4949-9139-840389147099", "d451ffbc72e8c84433f380c0cbcc8472f23286d53dce4b793a4bbb82f8715108"),
    "samples/3-09월_교육_통합_2022.hwpx": (2, 23, 23, "7fb180e8-77a5-47bc-bb39-4bad74738062",
                                             "b3ed3d5c4f0f95f9a8990b17720da3bef566b5a36174153aa3def28fd46e6029"),
    "samples/3-09월_교육_통합_2023.hwp": (
        3, 20, 20, "ec4e2d74-ad11-4f59-9b20-e84df82dbb38", "47a503ea0e92a63ee58b552e661fbde27f8a611afffd67e822be5928319e3c87"),
    "samples/3-09월_교육_통합_2024-구분선아래20.hwp": (
        4, 23, 23, "ef0fc6d0-23f4-4741-9deb-4c30a6e50263", "ea72a6875ad512e90cac8a6b84e18c1af45290c7212adbbad2e9bad04468fc7e"),
    "samples/3-09월_교육_통합_2024-구분선아래20구분선위20.hwp": (
        5, 23, 23, "8f6a8721-a89f-457a-a61f-8615637e2591", "d190d0fdbc974028b02c7cb4f3c3476880e512184698168fc497cee653d1327e"),
    "samples/3-09월_교육_통합_2024-구분선아래20구분선위20.hwpx": (6, 23, 23, "ec29c101-6145-48a8-a5c5-b1044659f4d5",
                                                              "7225b57700091542b12e8a3b9930e6a87c33420235221f367caddad13b330a3b"),
    "samples/3-09월_교육_통합_2024-미주사이20.hwp": (
        7, 24, 24, "b17db545-d449-442b-a8f7-1d27d9950dcc", "d306a1025776e56766227e1c2f53d0deda9f1b7ec1ff314dbdfdd323bb800d3e"),
    "samples/3-10월_교육_통합_2022.hwp": (
        8, 18, 18, "15b90e11-d4b7-45f6-847a-baf3d0a67891", "5197fc670bb1783edd859a0fdfcddddd2a421aeb819cabae5887f47827942d55"),
    "samples/3-11월_실전_통합_2022.hwp": (
        9, 21, 21, "cc8b4953-2dbd-4bfd-b46a-4a3db2d8fc30", "bc8bccbb954c337d813d1af96f4e3047242124c2f2939163e282634eb721accd"),
    "samples/3-11월_실전_통합_2024-구분선없음구분선위20미주사이20구분선아래20.hwp": (
        10, 23, 22, "6ecebecb-7e6f-418a-8964-f126c12897cb", "58edc88128ce8703d64c9dd21f996e1eb270e1da597f891f02988eb58f693bee"),
    "samples/3-11월_실전_통합_2024-구분선위0미주사이0구분선아래0.hwp": (
        11, 21, 21, "c80861fa-691f-4707-9295-2154f1a55f59", "0c53a6b07d896f63cab4f27a165600bfda4ec6ef1a38e74fb6b3f5c546f03ffc"),
    "samples/3-11월_실전_통합_2024-구분선위0미주사이7구분선아래2.hwp": (
        12, 21, 21, "405acaad-e56e-4918-b2c5-078718d66841", "a36cc04295f866ceb28c9a3eac6f0838fea6cdc9c709b73737e7c8e848350e7e"),
    "samples/3-11월_실전_통합_2024-구분선위0미주사이7구분선아래20.hwp": (
        13, 21, 21, "601c0352-2e86-4170-8bf8-f0ef92a98c0b", "e2e4bef95e8c756ac187bcc23b289efe8a7d38b9b287afc3a476175f0f412518"),
    "samples/3-11월_실전_통합_2024-구분선위20미주사이0구분선아래20.hwp": (
        14, 21, 21, "09e82f65-e333-4bb7-a2a6-2cc68fbb2e38", "edc5f4329f54bd97ee3702a8d56f3a5cf75f202949353490741e85a779ff6835"),
    "samples/3-11월_실전_통합_2024-구분선위20미주사이7구분선아래2.hwp": (
        15, 21, 21, "7c995fc0-505b-4fec-b76b-e5109db308ea", "b37d336c226abfbbd0728af36739492512df2aeab450f265f89431c39d9f9907"),
    "samples/3-11월_실전_통합_2024-구분선위9미주사이8구분선아래7.hwp": (
        16, 21, 21, "4ae4bd30-54bc-433b-9728-a1f5d9fc0717", "e253973c09aab7d533a492cb2c51d4b799245a8cf1220d69a985e23c4f30bac2"),
    "samples/test-image.hwp": (18, 5, 5, "0b39bf1a-dd27-4737-8e94-43e49bc9dbfc",
                               "a854b822c3150d9731b8ba0687160b2120be1078fc5c91221566a15176de3e20"),
    "samples/수식-문자처럼취급-아님.hwp": (19, 1, 1, "17eb2cf2-ac78-444a-9367-5aaf5325b11a",
                                          "52b883d8de746d260cc434d1511d460535d54200259a39ae096486439457fae9"),
}
CONTROL_7600_OPTIONS = ("모두 `pdf_print_method=0`·1-up 출력이며 입력 preprocessing은\n"
                        "없다. engine 2020의 실제 빌드는 11.0.0.9136, engine 2024는 13.0.0.3901이다.")
CONTROL_7600_HANCOM_2020 = {1, 3, 8, 9}
# These exact default templates contain document bindings and, in the first variant, an empty New handler.
CONTROL_7600_SCRIPTS = dict.fromkeys(CONTROL_7600_HANCOM_2020, "1aa01fb10197cfd3ef4406d62e34b98717d4793e9e756c9e0cf32a1c055612c9")
CONTROL_7600_SCRIPTS.update(dict.fromkeys({4, 5, 7, 16}, "63bd6cef5092b8a28754c36955fdc9e753fa6b7d5fe4a323d20609d31e7c5dc0"))
TRANSFORM_PRINT_ROOT = "pdf/semanticist21-20261103"
TRANSFORM_PRINT_REPORT = f"{TRANSFORM_PRINT_ROOT}/print-provenance.md"
TRANSFORM_PRINTS = {
    "tests/fixtures/header_overflow/header-overflow.hwp": (
        "header-overflow-hwp-2020.pdf", "2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up"),
    "tests/fixtures/hancom_rotated/rotated.hwp": (
        "rotated-hwp-2024.pdf", "2024", "13.0.0.3901", "frame_print_to_pdf_ex_one_up"),
}
RESIDUAL_2024_HWPX = {
    "samples/issue6025/3232693_employment_support_criteria.hwpx": (7822, 4),
    "samples/issue6854/22037757-chuncheon-personnel-rule-annex13.hwpx": (7834, 15),
}
NUMBERING_PRINT_CASES = {
    "tests/fixtures/numbering_levels/levels.hwp": 8527,
    "tests/fixtures/numbering_levels/levels.hwpx": 8527,
    "tests/fixtures/numbering_char_shape/follow-end-20pt.hwp": 8528,
    "tests/fixtures/numbering_char_shape/follow-two-sizes.hwp": 8528,
    "tests/fixtures/numbering_char_shape/follow-two-sizes.hwpx": 8528,
    "tests/fixtures/page_number_position/hancom-page-number-top.hwpx": 8577,
    "tests/fixtures/page_number_position/hancom-page-number-mid.hwpx": 8586,
    "tests/fixtures/page_number_position/hancom-page-number-sections.hwpx": 8586,
    "tests/fixtures/section_split/hancom-two-sections.hwp": 8541,
    "tests/fixtures/section_split/hancom-two-sections.hwpx": 8541,
    "mydocs/pr/assets/line-seg-start-outside-control/rhwp-after.hwp": 8549,
    "mydocs/pr/assets/emptied-paragraph-para-text/rhwp-after.hwp": 8602,
    "samples/dutmal/hancom-mac-dutmal.hwpx": 8616,
}
CELL_CONTROLS = "mydocs/pr/assets/pr_7833_cell_axis_diagnostic_20261025/README.md"
CELL_ORIGINALS = {
    str(PurePosixPath(CELL_CONTROLS).parent / "inputs" / f"flat-{flat}-tables-true-format-2.hwpx"): label
    for flat, label in (("true", "flat"), ("false", "nested"))
}
CELL_MEDAL = "samples/issue5785/medal_cells_ws_host_inline.hwpx"
SAVED = "mydocs/pr/assets/issue_8373/followup8438/print-sources.md"
CROP_REPORT = "mydocs/pr/archives/pr_8316_review.md"
CROP_INPUTS = "mydocs/pr/assets/issue_8136/followup8438-crop"
END_RUN_REPORT = "mydocs/pr/archives/pr_7643_review.md"
END_RUN_NOTE = "samples/issue7626/README.md"
END_RUN_INPUTS = {"sample-document.hwpx", "hancom-resaved.hwp", "end-run-two-lines.hwpx", "end-run-two-lines.hwp"}
PI2_REPORT = "mydocs/working/task_m100_3587_stage18.md"
TABLE_ORIGINAL_REPORT = "samples/issue6639/README.md"
NESTED_FRAME_REPORT = "mydocs/working/task_semanticist21_20261024_edit_frame_coordinate_space.md"
NESTED_FRAME_NOTE = "mydocs/working/task_semanticist21_20261024_nested_saved_frame_owner.md"
SAVED_FONT_REPORT = "mydocs/working/task_m100_8109_stage2.md"
SAVED_FONT_STAGE2 = "mydocs/pr/assets/issue_8109/stage2/inputs.tsv"
SAVED_FONT_STAGE3 = "mydocs/pr/assets/issue_8109/stage3/inputs.tsv"
SAVED_FONT_REVIEW = "mydocs/working/task_m100_8109_stage3.md"
SAVED_FONT_INPUTS = "tests/fixtures/issue_8109_saved_fonts"
SAVED_FONT_PDFS = "pdf/issue8109/print"
RESOURCE_RESTORED = "mydocs/pr/assets/issue_7998/submission-20261021"
RESOURCE_RESTORED_NOTE = f"{RESOURCE_RESTORED}/README.md"
RESOURCE_RESTORED_RECEIPTS = f"{RESOURCE_RESTORED}/hancom-print.tsv"
COLOR_CONTROLS = "tests/fixtures/issue_7751_color_controls"
COLOR_PRINT_REPORT = "pdf/issue7751/README.md"
COLOR_PRINT_STEMS = {"hancom-color-probe-2024", "hancom-color-probe-cross-2024", "hancom-color-probe-boundary-2024",
                     "hancom-blackwhite-zero-2024", "hancom-blackwhite-axis-probe-2024"}
TEXTBOX_PRINT = "mydocs/pr/assets/pr8309-maintainer-20261102/saved-print-execution.json"
NESTED_SAVED_PRINT = "mydocs/pr/assets/pr8300-maintainer-20261101/print-execution.json"
SAVED_INPUT_REPORTS = {TEXTBOX_PRINT, NESTED_SAVED_PRINT}
LEGACY_HWP3_PRINT = "mydocs/pr/assets/issue8219/sample4/evidence.json"
LEGACY_HWP3_INPUT = "samples/hwp3-sample4.hwp"
LEGACY_HWP3_PDF = "pdf/hwp3-sample4-2020.pdf"
LEGACY_HWP3_SHA = "f25a3ec30f54e045a492e9a9c97efaac8628e3b5fde024418bee743e6fdcebc4"
LEGACY_HWP3_RESOURCE_TEST = "tests/cases/issue_8218_hwp3_link_bindata_order.rs"
LEGACY_HWP3_RESOURCE_TEST_SHA = "079c575f4bc0a2d148dcb00614261d68f15b383ac6fd08093b1ac86ef4d6aeb1"
MANUAL_HWP3_FOLDER = "mydocs/pr/assets/pr9070"
MANUAL_HWP3_PRINT = f"{MANUAL_HWP3_FOLDER}/manual-print-provenance.json"
MANUAL_HWP3_INPUT = "samples/pr9070/hwp3-linechar-specimen.hwp"
MANUAL_HWP3_SHA = "a20917ea3e4b0d27f3b041078dfae3a2050d0606058bada6fe48fc6a876061a2"
MANUAL_HWP3_PDF = "pdf/pr9070/hwp3-linechar-specimen-2020.pdf"
MANUAL_HWP3_GENERATOR_SHA = "1ffa4ca742cf08d3134e5e11425097d03d3c150a49eff3e86f222f04cba1acb6"
INERT_HWP5_PRINT = "mydocs/pr/assets/all_open_prs_20261116/mcp-print-references.json"
NESTED_EDGE_PRINT = "mydocs/pr/assets/pr8340-maintainer-20261101/print-execution.json"
ORIGINAL_PAPER_FOLDER = "tests/fixtures/issue4138/original-print-paper"
ORIGINAL_PAPER_PRINT = f"{ORIGINAL_PAPER_FOLDER}/print-oracle.json"
ORIGINAL_PAPER_INPUTS = {f"{ORIGINAL_PAPER_FOLDER}/{stem}.hwp" for stem in ("a4", "a5", "linear-mixed", "after-fill")}
GROUP_GEOMETRY_PRINT = "mydocs/pr/assets/semanticist21_group_geometry_20261021/provenance.json"
GROUP_GEOMETRY_FOLDER = str(PurePosixPath(GROUP_GEOMETRY_PRINT).parent)
ACTIVE_FIELD_FOLDER = "mydocs/pr/assets/active_field_group_owner_20261021"
ACTIVE_FIELD_PRINT = f"{ACTIVE_FIELD_FOLDER}/provenance.json"
ACTIVE_FIELD_INPUTS = {
    f"{ACTIVE_FIELD_FOLDER}/inputs/{action}-{phase}.hwp"
    for action in ("group", "ungroup") for phase in ("before", "after")
}
LOCAL_FIELD_GEOMETRY = {
    f"{GROUP_GEOMETRY_FOLDER}/inputs/hwp/pr7588-pr8042-{action}-{angle}.hwp"
    for action in ("group", "ungroup") for angle in (0, 30)
}
LOCAL_FIELD_TEXTBOXES = {
    "mydocs/pr/assets/johndoekim-20261116/issue9058/field_end_slot_textbox_with_cursor.hwp",
    "mydocs/pr/assets/johndoekim-20261116/issue9058/field_end_slot_textbox_with_text.hwp",
    "samples/issue9082/textbox_filled_field_tac_tables.hwp",
}
GROUP_PRINT_FOLDERS = {GROUP_GEOMETRY_PRINT: GROUP_GEOMETRY_FOLDER, ACTIVE_FIELD_PRINT: ACTIVE_FIELD_FOLDER}
INERT_HWP5_REPORTS = {INERT_HWP5_PRINT, NESTED_EDGE_PRINT, ORIGINAL_PAPER_PRINT, *GROUP_PRINT_FOLDERS}
INERT_HWP5_INPUTS = {
    "samples/approval_cell/approval-cell-stamp-rows.hwp",
    "samples/photo_caption_rows/photo-caption-rows-page-end.hwp",
    "samples/square_floor_empty_lead/approval-stamp-cell.hwp",
    "samples/square_floor_empty_lead/cell-label-below-picture-after-empty-anchor.hwp",
    "samples/square_photo_rows/square-photo-row-split.hwp",
    "samples/square_photo_rows/square-photo-rows.hwp",
    "samples/title_flow_photo/title-flow-photo-row.hwp",
}
NESTED_EDGE_INPUTS = {
    "mydocs/pr/assets/pr8340-maintainer-20261101/inputs/nested-same-line-before-line.hwp",
    "mydocs/pr/assets/pr8340-maintainer-20261101/inputs/nested-width-wrap-before-line.hwp",
}

# The mode and preprocessing strings below are limited to the corresponding table's evidence.
TABLES = {
    CAPTIONS: ("| 입력 | 입력 SHA256 | 독립 Print PDF | PDF SHA256 | 변환 job |",
               "2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up",
               ("Hancom2020 11.0.0.9136 / managed direct DLL host / 32bit",
                "Print method0 / hancom2020_pdf_driver_one_up", "HWPX는none, HWP는scripts_disabled")),
    CELL_CONTROLS: ("| 입력 / Print PDF | 입력 SHA-256 | PDF SHA-256 | Print job |",
                    "2020", "11.0.0.9136", "not recorded",
                    ("다섯 크기 대조군은 flat 원본의 TAC 개체 선언 크기만 바꾸었으며",
                     "모두 한컴2020 `11.0.0.9136`·PrintMethod0·preprocess none의 한 쪽 출력이다.")),
    SAVED: ("| 입력 | 입력 SHA-256 | Print PDF | PDF SHA-256 | 작업 ID |",
            "2024", "13.0.0.3901", "frame_print_to_pdf_ex_one_up",
            ("두 PDF는 같은 실제 입력을 HWP 2024 MCP 비동기", "한컴 버전은 13.0.0.3901",
             "`pdf_print_method`는 0", "`pdf_output_mode`는 `frame_print_to_pdf_ex_one_up`")),
}


def verify_crop_report(doc, raw):
    """Bind each saved input and independent PDF within its own report passage."""
    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    root = str(PurePosixPath(CROP_REPORT).parent)
    local_src, local_pdf = (posixpath.relpath(path, root) for path in (source, pdf))
    src_sha, pdf_sha = doc["source_sha256"], doc["pdf_sha256"]
    if source == f"{CROP_INPUTS}/pr8316-crop-roundtrip.hwpx":
        mode = "hancom2020_pdf_driver_one_up"
        passage = (f"같은 [RHWP 저장 HWPX]({local_src}) (SHA-256 `{src_sha}`)를 한컴 2020 MCP에서 "
                   f"전처리 없이 Print로 출력한 [독립 PDF]({local_pdf}) (SHA-256 `{pdf_sha}`)는 "
                   "12쪽이다. MCP는 제품 `11.0.0.9136`, `pdf_print_method=0`, "
                   "`pdf_output_mode=hancom2020_pdf_driver_one_up`을 보고했다.")
    elif source == f"{CROP_INPUTS}/line-cache-candidate.hwpx":
        mode = "not recorded"
        passage = (f"[실제 저장본]({local_src})의 SHA-256은 `{src_sha}`다. `export-hwpx --verify --verify-pages`는 "
                   "IR 차이 0건과 전후 12쪽을 보고했다. 저장본 자체를 한컴 2020 `11.0.0.9136`에서 "
                   f"전처리 없이 Print한 [PDF]({local_pdf})의 SHA-256은 `{pdf_sha}`이며, Print method 0, one-up이다.")
    else:
        raise ValueError("Unrecognized input in the archived crop report")
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["pages"])
            != ("2020", "11.0.0.9136", mode, "none", 12)
            or " ".join(raw.decode().split()).count(passage) != 1):
        raise ValueError("Crop report does not attest this exact original-input Print")


def verify_archived_table_row(doc, raw):
    note = doc["reference_evidence"]
    if note == CROP_REPORT:
        return verify_crop_report(doc, raw)
    if note not in TABLES:
        raise ValueError("Unrecognized desktop Print table")
    header, product, version, mode, conditions = TABLES[note]
    original = CELL_ORIGINALS.get(doc["input"]) if note == CELL_CONTROLS else None
    if original:
        header = "| 입력 | 입력 SHA-256 | PDF SHA-256 | Print job ID |"
        conditions = ("보존 입력을 수정하지 않은 채 MCP의 한컴 2020 Print로 출력했다.",
                      "실제 제품 버전은 `11.0.0.9136`, engine `2020`, `pdf_print_method=0`, `input_preprocess=none`")
    text = raw.decode()
    sections = text.split("\n" + header + "\n")
    if len(sections) != 2 or not all(s in " ".join(sections[0].split()) for s in conditions):
        raise ValueError("Reviewed Print table or its desktop conditions are missing")
    if type(doc["pages"]) is not int or doc["pages"] < 1:
        raise ValueError("Invalid Print page count")
    if (doc["hancom"], doc["hancom_version"], doc["print_mode"]) != (product, version, mode):
        raise ValueError("Print product, build or mode conflicts with its review")
    job = doc["job_id"]
    if not isinstance(job, str) or not JOB.fullmatch(job):
        raise ValueError("Invalid Print job identifier")
    table = sections[1].split("\n\n", 1)[0].splitlines()
    if not table or not re.fullmatch(r"\|(?:\s*-{3,}\s*\|)+", table[0]):
        raise ValueError("Missing Markdown table separator")
    rows = table[1:]
    matches = [line for line in rows if job in line]
    if len(matches) != 1:
        raise ValueError("Expected one Print job within the cited table")
    columns = [v.strip() for v in matches[0].strip("|").split("|")]
    path = PurePosixPath(relative(doc["input"], {".hwp", ".hwpx"}))
    pdf = relative(doc["pdf"], {".pdf"})
    directory = str(PurePosixPath(note).parent)
    local_src = posixpath.relpath(str(path), directory)
    local_pdf = posixpath.relpath(pdf, directory)
    h, p, j = (f"`{doc[field]}`" for field in ("source_sha256", "pdf_sha256", "job_id"))
    if note == CAPTIONS:
        prep = "scripts_disabled" if path.suffix == ".hwp" else "none"
        expected = [f"`{path.name}`", h, f"[{PurePosixPath(pdf).name}]({local_pdf})", p, j]
        valid_source = str(path.parent) == directory and doc["pages"] == 1
    elif note == CELL_CONTROLS:
        prep = "none"
        link = f"[{path.name}]({local_src}) / [PDF]({local_pdf})"
        expected = [f"`{original}`" if original else link, h, p, j]
        valid_source = (original or posixpath.dirname(local_src) == "inputs/controls" or str(path) == CELL_MEDAL)
        valid_source = valid_source and doc["pages"] == 1
        if original:
            # The original rows identify the local names in the links immediately below the table.
            after_table = " ".join(sections[1].partition("\n\n")[2].split())
            valid_source = valid_source and (
                f"- {original}: [HWPX]({local_src}) / [독립 Print PDF]({local_pdf})" in after_table)
    else:
        prep = "not recorded"
        valid_source = len(columns) == 5 and re.fullmatch(r"\[[^\]]+\]\(" + re.escape(local_src) + r"\)", columns[0])
        expected = [columns[0], h, f"[{doc['pages']}쪽]({local_pdf})", p, j]
    if not valid_source or columns != expected or doc["input_preprocess"] != prep:
        raise ValueError("Archived job differs from its input, PDF, digest, pages or preprocessing")


def verify_end_run_report(doc, raw, note):
    """The reviewed one-up output is attested without a numeric Print method."""
    source = PurePosixPath(relative(doc["input"], {".hwp", ".hwpx"}))
    pdf = relative(doc["pdf"], {".pdf"})
    name = source.name
    report = raw.decode()
    sample = " ".join(note.decode().split())
    if (str(source.parent) != "samples/issue7626" or name not in END_RUN_INPUTS
            or pdf != f"pdf/issue7626/{source.stem}-{source.suffix[1:]}-2020.pdf"
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["pages"]) != ("2020", "11.0.0.9136", "one-up", "not recorded", "none", 2)
            or "한컴2020 `11.0.0.9136`, 전처리 없음, session0, 1-up Print의 독립 PDF다." not in report
            or "원본 HWPX의 한컴 2020 1-up Print 출력, 2쪽" not in sample
            or "재저장 HWP 자체의 한컴 2020 1-up Print 출력, 2쪽" not in sample
            or "두 형식 각각의 독립 1-up Print는 `pdf/issue7626/end-run-two-lines-{hwpx,hwp}-2020.pdf`에 보존한다." not in sample):
        raise ValueError("End-run archive does not attest these one-up Print conditions")
    for path, sha in ((str(source), doc["source_sha256"]), (pdf, doc["pdf_sha256"])):
        if f"| `{path}` | `{sha}` |" not in report or f"`{sha}`" not in sample:
            raise ValueError("End-run archive differs from the held file digests")


def verify_pi2_report(doc, raw):
    """The frozen export files add a prefix to the names in the archived hash table."""
    source = PurePosixPath(relative(doc["input"], {".hwp", ".hwpx"}))
    pdf = relative(doc["pdf"], {".pdf"})
    extension = source.suffix[1:]
    report = raw.decode()
    if (str(source) != f"samples/issue3587/d-pi2-import.{extension}"
            or pdf != f"pdf/issue3587/d-pi2-import-{extension}-2020.pdf"
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["pages"]) !=
               ("2020", "12.0.0.4605", "frame_print_to_pdf_ex_one_up", "not recorded", "none", 1)
            or "runtime `12.0.0.4605`, 32-bit, `frame_print_to_pdf_ex_one_up`, 전처리 없음" not in report
            or f"| `pi2-import.{extension}` | `{doc['source_sha256']}` |" not in report
            or f"| `pi2-import-{extension}-2020.pdf` | `{doc['pdf_sha256']}` |" not in report):
        raise ValueError("PI2 archive does not identify this original-input Print")


def verify_table_original_report(doc, raw):
    """Distinguish the original HWP Print from the two edited HWPX outputs."""
    report = raw.decode()
    source = "samples/issue6639/rhwp-table-cell-minimal-repro.hwp"
    pdf = "pdf/issue6639/issue6639-original-160-2020.pdf"
    if ((doc["input"], doc["pdf"]) != (source, pdf)
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["pages"], doc["compat"]) !=
               ("2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up", "not recorded", "none", 1, "2022")
            or "[원본 기준 PDF](../../pdf/issue6639/issue6639-original-160-2020.pdf) | 원본 HWP를 한컴에서 직접 출력" not in report
            or "PDF mode `hancom2020_pdf_driver_one_up`, input_preprocess `none`" not in report
            or f"| `{source}` | 6656 | `{doc['source_sha256']}` |" not in report
            or f"| `{pdf}` | {doc['pdf_bytes']} | `{doc['pdf_sha256']}` |" not in report):
        raise ValueError("Table archive does not attest the unedited HWP Print")


def verify_original_nested_frame(doc, raw, note):
    """Join the original HWPX and Print hashes to that job's mode and preprocessing."""
    source = "samples/issue1949_giant_cell_nested_tables_perf.hwpx"
    pdf = "pdf/issue1949-original-print-20261024/original-hwpx-2020.pdf"
    job = doc["job_id"]
    report = " ".join(raw.decode().split())
    conditions = " ".join(note.decode().split())
    original = (f"- `{source}`: SHA-256 `{doc['source_sha256']}`. "
                f"기준: [`original-hwpx-2020.pdf`](../../{pdf}), "
                f"SHA-256 `{doc['pdf_sha256']}`, engine 2020, 115쪽. MCP job `{job}`.")
    receipt = f"| HWPX | 2020 `11.0.0.9136` | 115 | `{job}` | `{doc['pdf_sha256']}` |"
    prep = ("둘 다 PrintMethod 0이다. 2024는 `frame_print_to_pdf_ex_one_up`, 2020은 "
            "`hancom2020_pdf_driver_one_up`이다. HWP는 알려진 빈 스크립트 placeholder를 "
            "해시 대조한 후 비활성화했고, HWPX에는 스크립트가 없다. 원본은 변경하지 않았다.")
    if ((doc["input"], doc["pdf"]) != (source, pdf) or not isinstance(job, str) or not JOB.fullmatch(job)
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["pages"], doc["compat"]) !=
               ("2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up", 0, "none", 115, "2022")
            or "둘 다 원문 그대로 PrintMethod=0 전체 출력이다." not in report
            or report.count(original) != 1 or conditions.count(receipt) != 1 or prep not in conditions):
        raise ValueError("Nested frame archive does not attest the original HWPX Print")


def verify_saved_font_print(doc, raw, read):
    source, pdf = (PurePosixPath(doc[field]) for field in ("input", "pdf"))
    if (source.parent.as_posix() != SAVED_FONT_INPUTS or source.suffix != ".hwpx"
            or pdf.as_posix() != f"{SAVED_FONT_PDFS}/{source.stem}-2020.pdf" or doc["print_note"] != SAVED_FONT_STAGE3
            or (doc["hancom"], doc["hancom_version"], doc["print_method"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", "11.0.0.9136", 0, MODES["2020"][1], "none", "2022", 1)):
        raise ValueError("Saved-font original HWPX Print conditions differ")
    conditions = " ".join(raw.decode().split())
    assertions = ("변경한 실제 Native 저장본과 Studio 편집·undo/redo 뒤 저장본을 각각 Hancom2020 Print했다.",
                  "바이트가 같은 입력만 SHA-256으로 alias 처리했다.",
                  "actual engine2020, Hancom `11.0.0.9136`, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`을 확인했다.")
    revision = doc["reference_revision"]
    review = " ".join(read(revision, SAVED_FONT_REVIEW).decode().split())
    if (not all(phrase in conditions for phrase in assertions)
            or "최종 저장본18개는 2단계 독립 Print 입력과 SHA-256이 같아 Print를 재사용했다." not in review):
        raise ValueError("Saved-font Print review does not attest the matching saved inputs")
    first = csv.DictReader(StringIO(read(revision, SAVED_FONT_STAGE2).decode()), delimiter="\t")
    second = csv.DictReader(StringIO(checked_asset(read, revision, SAVED_FONT_STAGE3, doc["print_note_sha256"]).decode()),
                            delimiter="\t")
    hashes = doc["source_sha256"], doc["pdf_sha256"]
    backends = ("native", "wasm")
    prior = {(row["backend"], row["reference_sha256"]) for row in first
             if row["group"] == "candidate-prints" and row["input_sha256"] == hashes[0]}
    later = {(row["backend"], row["reference_repository_path"], row["input_sha256"], row["reference_sha256"])
             for row in second if row["rasterizer"] == "png" and row["input_repository_path"] == str(source)}
    if prior != {(backend, hashes[1]) for backend in backends} or later != {
            (backend, str(pdf), *hashes) for backend in backends}:
        raise ValueError("Saved-font input and PDF do not match both archived Print tables")


def verify_restored_resource_print(doc, raw, read):
    source, pdf = "resource-restored.hwp", "resource-restored-hwp-hancom2024.pdf"
    expected_print = ("2024", "13.0.0.3901", "0", MODES["2024"][1], "none", "162")
    fields = ("hancom", "hancom_version", "print_method", "print_mode", "input_preprocess", "pages")
    report = " ".join(raw.decode().split())
    if ((doc["input"], doc["pdf"], doc["print_note"], doc["compat"]) !=
            (f"{RESOURCE_RESTORED}/{source}", f"{RESOURCE_RESTORED}/{pdf}", RESOURCE_RESTORED_RECEIPTS, "2024")
            or tuple(str(doc[field]) for field in fields) != expected_print
            or "여기의 `resource-restored.*`와 Print는 **실제 편집 복원본**이다." not in report
            or f"[HWP]({source}) | [한컴2024 PDF]({pdf})" not in report):
        raise ValueError("Review does not attest the exact saved HWP Print")
    rev = doc["reference_revision"]
    receipt = checked_asset(read, rev, RESOURCE_RESTORED_RECEIPTS, doc["print_note_sha256"])
    candidates = [row for row in csv.DictReader(StringIO(receipt.decode()), delimiter="\t") if row["input_format"] == "hwp"]
    receipt_fields = ("engine", "hancom_version", "pdf_print_method", "pdf_output_mode", "input_preprocess", "pages")
    if (len(candidates) != 1 or not JOB.fullmatch(doc["job_id"]) or candidates[0]["job_id"] != doc["job_id"]
            or tuple(candidates[0][field] for field in receipt_fields) != expected_print):
        raise ValueError("Saved HWP Print receipt differs")
    file_rows = list(csv.DictReader(StringIO(read(rev, f"{RESOURCE_RESTORED}/files.tsv").decode()), delimiter="\t"))
    for file, sha in ((source, doc["source_sha256"]), (pdf, doc["pdf_sha256"])):
        records = [row for row in file_rows if row["file"] == file]
        if len(records) != 1 or records[0]["sha256"] != sha or (file == pdf and int(records[0]["bytes"]) != doc["pdf_bytes"]):
            raise ValueError("Saved HWP Print file table differs")


def verify_saved_color_print(doc, raw, source, read):
    """Check the original saved input in the published independent Print report."""
    from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp

    path = PurePosixPath(relative(doc["input"], {".hwp"}, (COLOR_CONTROLS,)))
    pdf = relative(doc["pdf"], {".pdf"}, ("pdf/issue7751",))
    if (str(path.parent) != COLOR_CONTROLS or path.stem not in COLOR_PRINT_STEMS
            or pdf != f"pdf/issue7751/{path.stem}.pdf"
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2024", "13.0.0.3901", MODES["2024"][1], "not recorded", "2024", 1)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or not JOB.fullmatch(doc["job_id"]) or layout_source(source, doc) != doc["compat"]):
        raise ValueError("Archived color fixture Print conditions differ")
    header = "| 이름 | 입력 HWP / SHA-256 | Print PDF / SHA-256 | 한컴 저장 job | 한컴 인쇄 job |"
    text = raw.decode("utf-8")
    evidence, marker, table = text.partition("\n" + header + "\n")
    conditions = ("한컴2024 `13.0.0.3901`, `PrintMethod=0`, `frame_print_to_pdf_ex_one_up`, 각1쪽.",
                  "**그 저장된 바이트**를 독립 Print PDF로 인쇄했다.")
    if not marker or not all(s in " ".join(evidence.split()) for s in conditions):
        raise ValueError("Missing archived same-input color Print attestation")
    directory = str(PurePosixPath(COLOR_PRINT_REPORT).parent)
    columns = [f"`{path.stem}`", f"[{len(source)}bytes]({posixpath.relpath(str(path), directory)}) / `{doc['source_sha256']}`",
               f"[{doc['pdf_bytes']}bytes]({posixpath.relpath(pdf, directory)}) / `{doc['pdf_sha256']}`"]
    job = f"`{doc['job_id']}`"
    rows = [[part.strip() for part in line.strip("|").split("|")]
            for line in table.partition("\n\n")[0].splitlines()[1:]]
    matches = [row for row in rows if row and (row[0] == columns[0] or job in row)]
    if (len(matches) != 1 or len(matches[0]) != 5 or matches[0][:3] != columns or matches[0][4] != job
            or matches[0][3] == job or not re.fullmatch(r"`" + JOB.pattern + r"`", matches[0][3])):
        raise ValueError("Archived color Print receipt does not match the saved file and PDF")
    # The old report did not record preprocessing. This input has the empty
    # default script programs and Hancom 2024's zero-filled link stream.
    blank = {stream: (bytes(524) if stream == "DocOptions/_LinkDoc" else
                      read(doc["reference_revision"], "src/parser/hwpx/blank2010_assets/" + filename))
             for stream, filename in BLANK_STREAMS.items()}
    verify_self_contained_hwp(source, blank)


def verify_factory_hwp(doc, source, read):
    """Check empty factory scripts, an inert link stream, and embedded resources."""
    from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp

    blank = {stream: read(doc["reference_revision"], "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    if doc.get("reference_evidence") == ORIGINAL_PAPER_PRINT and doc["input"] in ORIGINAL_PAPER_INPUTS:
        blank["DocOptions/_LinkDoc"] = bytes(524)
    if doc.get("reference_evidence") == GROUP_GEOMETRY_PRINT and doc["input"] in LOCAL_FIELD_GEOMETRY:
        return verify_self_contained_hwp(source, blank, local_field_sha256=
                                         "0c7a976f03fe133275dea863a30550d74f2959f30c6a402d7833183727356aa7")
    if doc.get("reference_evidence") == ACTIVE_FIELD_PRINT and doc["input"] in ACTIVE_FIELD_INPUTS:
        return verify_self_contained_hwp(source, blank, local_field_sha256=
                                         "c7a039afac83d3035338b5f5fbaaabbdfe30674279c124d11c3e2c97ba4436c7")
    if doc.get("reference_evidence") == INERT_HWP5_PRINT and doc["input"] in LOCAL_FIELD_TEXTBOXES:
        import olefile

        stream = "Scripts/DefaultJScript"
        with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as opened:
            script = opened.openstream(stream).read(137)
        if sha256(script).hexdigest() != "039580e3aadc69199e16093c2e9137e073439d01936150bd7606bf1f6c549d06":
            raise ValueError("The archived factory script declarations and empty callback differ")
        blank[stream] = script
        blank["DocOptions/_LinkDoc"] = bytes(524)
        return verify_self_contained_hwp(source, blank, local_field_sha256=
                                         "bddcc165a70d1e9f8abf90de969447e20bb2ba6e7f8ad9aac468bb62c3bca76a")
    verify_self_contained_hwp(source, blank)


def verify_saved_input_print(doc, raw, source, read):
    path = PurePosixPath(relative(doc["input"], {".hwp"}))
    if doc["reference_evidence"] == TEXTBOX_PRINT:
        match = re.fullmatch(r"textbox-saved-(default|top|center|bottom)", path.stem)
        if str(path.parent) not in {"tests/fixtures/pr8309", "tests/fixtures/pr8309-latest"} or not match:
            raise ValueError("Unknown archived textbox input")
        case = "default" if match[1] == "top" else match[1]
        original = f"tests/fixtures/pr8309/textbox-saved-{case}.hwp"
        pdf = f"pdf/pr8309/textbox-saved-{case}-2024.pdf"
        candidates = [row for row in json.loads(raw) if row["input"] == original or row["job_id"] == doc["job_id"]]
        expected_engine = "2024"
    else:
        parent = PurePosixPath(NESTED_SAVED_PRINT).parent / "created"
        if path.parent != parent or path.stem not in {"nested-empty", "nested-mid"}:
            raise ValueError("Unknown archived nested saved input")
        original = str(path)
        pdf = f"pdf/issue8262/{path.stem}-hwp-2020.pdf"
        candidates = []
        for row in json.loads(raw):
            if row["input"] != original and row["jobId"] != doc["job_id"]:
                continue
            if row["studioSavedSha256"] != row["inputSha256"] or row["downloaded"] is not True:
                raise ValueError("Nested Print used different saved bytes")
            candidates.append({"input": row["input"], "input_sha256": row["inputSha256"],
                               "pdf": row["pdf"], "pdf_sha256": row["pdfSha256"],
                               "job_id": row["jobId"], "status": row["status"], **row["printExecution"]})
        expected_engine = "2020"

    condition = (expected_engine, "13.0.0.3901" if expected_engine == "2024" else "11.0.0.9136",
                 MODES[expected_engine][1], "not recorded", 1)
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["pages"])
            != condition or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or doc["pdf"] != pdf or layout_source(source, doc) != doc["compat"]
            or not JOB.fullmatch(doc["job_id"]) or len(candidates) != 1):
        raise ValueError("Archived saved-input Print conditions differ")
    row, = candidates
    expected = {"input": original, "input_sha256": doc["source_sha256"], "pdf": pdf,
                "pdf_sha256": doc["pdf_sha256"], "job_id": doc["job_id"], "status": "succeeded",
                "engine": expected_engine, "hancom_version": condition[1], "pdf_output_mode": condition[2],
                "pdf_print_method": 0}
    if (any(row.get(key) != value for key, value in expected.items())
            or type(row["pdf_print_method"]) is not int
            or checked_asset(read, doc["reference_revision"], original, doc["source_sha256"]) != source):
        raise ValueError("Archived original saved input or receipt differs")
    verify_factory_hwp(doc, source, read)


def verify_legacy_hwp3_print(doc, raw, source, read):
    """Bind the legacy format to the reviewed source and embedded-picture regression."""
    params = ("2020", "11.0.0.9136", MODES["2020"][1])
    if ((doc["input"], doc["pdf"], doc["source_sha256"]) != (LEGACY_HWP3_INPUT, LEGACY_HWP3_PDF, LEGACY_HWP3_SHA)
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"]) != params
            or (doc["compat"], doc["input_preprocess"], doc["pages"]) != ("2022", "not recorded", 36)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or not source.startswith(b"HWP Document File V3.00") or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Archived legacy HWP3 Print conditions differ")
    expected = dict(source=LEGACY_HWP3_INPUT, source_sha256=LEGACY_HWP3_SHA, pdf=LEGACY_HWP3_PDF,
                    pdf_sha256=doc["pdf_sha256"], pages=36, job_id=doc["job_id"], engine=params[0],
                    hancom_version=params[1], output_mode=params[2], print_method=0)
    row = json.loads(raw)
    if any(row.get(key) != value for key, value in expected.items()) or type(row["print_method"]) is not int:
        raise ValueError("Legacy HWP3 Print receipt differs")
    checked_asset(read, doc["reference_revision"], LEGACY_HWP3_RESOURCE_TEST, LEGACY_HWP3_RESOURCE_TEST_SHA)


def manual_hwp3_print_report(report, source):
    return report == MANUAL_HWP3_PRINT and source == MANUAL_HWP3_INPUT


def verify_manual_hwp3_print(doc, raw, source, read):
    if ((doc["input"], doc["pdf"], doc["source_sha256"]) != (MANUAL_HWP3_INPUT, MANUAL_HWP3_PDF, MANUAL_HWP3_SHA)
            or (doc["hancom"], doc["hancom_version"], doc["compat"], doc["pages"]) != ("2020", "11.0.0.9166", "2022", 1)
            or any(doc[key] != "not recorded" for key in ("print_mode", "print_method", "input_preprocess"))
            or doc.get("job_id") is not None or not source.startswith(b"HWP Document File V3.00")):
        raise ValueError("Unrecognized manual HWP3 Print case or conditions")
    expected = {
        "kind": "independent Hancom Print supplied by maintainer",
        "attestation": "User reports normal manual document open and direct PDF printing",
        "input": doc["input"], "inputSHA256": doc["source_sha256"], "referencePdf": doc["pdf"],
        "pdfSHA256": doc["pdf_sha256"], "pageCount": 1, "pdfBytes": doc["pdf_bytes"],
        "creator": "Hwp 2020 11.0.0.9166", "producer": "Hancom PDF 1.3.0.550",
    }
    receipt = json.loads(raw)
    if any(receipt.get(key) != value for key, value in expected.items()) or type(receipt["pageCount"]) is not int:
        raise ValueError("The operator's HWP3 Print does not match the frozen input and PDF")
    revision = doc["reference_revision"]
    # The generator builds the reviewed standalone specimen from literal glyph records.
    checked_asset(read, revision, f"{MANUAL_HWP3_FOLDER}/create-specimen.py", MANUAL_HWP3_GENERATOR_SHA)
    specimen = json.loads(read(revision, f"{MANUAL_HWP3_FOLDER}/specimen-source.json"))
    if (specimen["input"], specimen["sha256"], specimen["bytes"]) != (doc["input"], MANUAL_HWP3_SHA, len(source)):
        raise ValueError("The standalone synthetic specimen manifest differs")


def inert_hwp5_report(report, path):
    if report == NESTED_EDGE_PRINT:
        return path in NESTED_EDGE_INPUTS
    if report == ORIGINAL_PAPER_PRINT:
        return path in ORIGINAL_PAPER_INPUTS
    if report == GROUP_GEOMETRY_PRINT:
        return path in LOCAL_FIELD_GEOMETRY or (
            path.startswith(f"{GROUP_GEOMETRY_FOLDER}/inputs/hwp/pr8041-case-") and path.endswith(".hwp"))
    if report == ACTIVE_FIELD_PRINT:
        return path in ACTIVE_FIELD_INPUTS
    if report == INERT_HWP5_PRINT:
        return path in INERT_HWP5_INPUTS or path in LOCAL_FIELD_TEXTBOXES or (path.endswith(".hwp") and path.startswith((
            "samples/textbox_stored_table/textbox_stored_", "samples/textbox_tb_table/textbox_tb_table_")))
    return False


def verify_inert_hwp5_print(doc, raw, source, read):
    report = doc["reference_evidence"]
    collection = json.loads(raw)
    if report == NESTED_EDGE_PRINT:
        engine, version, pages_field = "2024", "13.0.0.3901", "pdf_page_count"
        records = collection
    elif report == ORIGINAL_PAPER_PRINT:
        engine, version, pages_field = "2024", "13.0.0.3901", "pdf_page_count"
        records = []
        for entry in collection:
            if entry["input"] not in ORIGINAL_PAPER_INPUTS:
                continue
            printed = entry["print_producer"]
            if (not JOB.fullmatch(entry["save_job"]) or entry["save_job"] == entry["print_job"]
                    or printed["backend"] != "hwp-managed-direct-dll-host"
                    or entry["page_count"] != printed["pdf_page_count"]):
                raise ValueError("Original-paper receipt lacks a separate, recorded Print")
            records.append(dict(printed, job_id=entry["print_job"], input=entry["input"],
                                input_sha256=entry["input_sha256"], pdf=entry["pdf"], pdf_sha256=entry["pdf_sha256"]))
    elif report in GROUP_PRINT_FOLDERS:
        engine, version, pages_field = "2020", "11.0.0.9136", "pages"
        folder = GROUP_PRINT_FOLDERS[report]
        records = []
        for entry in collection["cases"].values():
            input_path = f"{folder}/{entry['input']}"
            if not inert_hwp5_report(report, input_path):
                continue
            pages = entry["backends"]["native"]["whole_pages"]
            if pages != entry["backends"]["wasm"]["whole_pages"]:
                raise ValueError("The archived geometry page counts disagree")
            printed = entry["print"]
            job = entry["job_id"] if report == ACTIVE_FIELD_PRINT else printed["job_id"]
            records.append(dict(printed, input=input_path, input_sha256=entry["input_sha256"], job_id=job,
                                pdf=f"{folder}/{entry['pdf']}", pdf_sha256=entry["pdf_sha256"], pages=pages))
    else:
        engine, version, pages_field = "2020", "11.0.0.9136", "pages"
        records = collection["records"]
    mode = MODES[engine][1]
    if (not inert_hwp5_report(report, doc["input"])
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"])
            != (engine, version, mode, "scripts_disabled")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or layout_source(source, doc) != doc["compat"] or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Archived blank-script HWP Print conditions differ")
    rows = [row for row in records if row["input"] == doc["input"] or row["job_id"] == doc["job_id"]]
    expected = dict(input=doc["input"], input_sha256=doc["source_sha256"], pdf=doc["pdf"],
                    pdf_sha256=doc["pdf_sha256"], job_id=doc["job_id"], engine=engine,
                    hancom_version=version, pdf_output_mode=mode, input_preprocess="scripts_disabled",
                    pdf_print_method=0)
    if report not in GROUP_PRINT_FOLDERS and report != ORIGINAL_PAPER_PRINT:
        expected["bytes"] = doc["pdf_bytes"]
    expected[pages_field] = doc["pages"]
    if (len(rows) != 1 or any(rows[0].get(key) != value for key, value in expected.items())
            or type(rows[0]["pdf_print_method"]) is not int):
        raise ValueError("Archived blank-script HWP Print receipt differs")
    verify_factory_hwp(doc, source, read)


def title_page_print_report(report, source):
    stem = PurePosixPath(source).stem
    return report == TITLE_PAGE_PRINT and stem in TITLE_PAGE_CONTROLS and source == f"tests/fixtures/pr8144/{stem}.hwp"


def nested_boundary_print_report(report, source):
    stem = PurePosixPath(source).stem
    return (report == NESTED_BOUNDARY_PRINT and stem in NESTED_BOUNDARY_PAGES
            and source == f"tests/fixtures/issue7419-boundaries/{stem}.hwpx")


def square_wrap_print_report(report, source):
    stem = PurePosixPath(source).stem
    return (report == SQUARE_WRAP_PRINT and stem in SQUARE_WRAP_JOBS
            and source == f"samples/issue8282/{stem}.hwpx")


def issue665_print_case(source):
    if source == f"{ISSUE665_INPUTS}/generated/shared-boxed.hwpx":
        return "shared-boxed-generated"
    name = PurePosixPath(source).name.removesuffix("-reference.hwpx")
    if name in ISSUE665_REFERENCES and source == f"{ISSUE665_INPUTS}/references/{name}-reference.hwpx":
        return name
    return None


def page_and_table_print_report(report, source):
    return (report == PAGE_IMAGE_REVIEW and source == PAGE_IMAGE_INPUT
            or report == EDIT_BOUNDARY_REVIEW and source in EDIT_BOUNDARY_PRINTS)


def manual_form_print_report(report, source):
    return report == MANUAL_FORM_REVIEW and source in MANUAL_FORM_INPUTS


def manual_multiline_print_report(report, source):
    return report == MANUAL_MULTILINE_PRINT and source in MANUAL_MULTILINE_INPUTS


def verify_manual_multiline_print(doc, raw, source):
    path = doc["input"]
    pdf = path.removesuffix(".hwpx") + "-2020.pdf"
    conditions = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                  doc["input_preprocess"], doc["compat"], doc["pages"])
    if (not manual_multiline_print_report(doc["reference_evidence"], path) or doc["pdf"] != pdf
            or doc.get("job_id") is not None
            or conditions != ("2022", "12.0.0.4605", "not recorded", "not recorded", "not recorded", "2022", 1)):
        raise ValueError("Unrecognized Hancom 2022 multiline form Print case or conditions")
    note = raw.decode()
    if ("사용자가 두 HWPX를 내용을 바꾸지 않고 한컴의 파일 → 인쇄(Print) → PDF로 출력했습니다." not in note
            or "두 PDF의 실제 Creator는 `Hwp 2022 12.0.0.4605`, Producer는 `Hancom PDF 1.3.0.550`" not in note):
        raise ValueError("The multiline form review does not identify the independent Hancom 2022 Print")
    for name, size, sha in ((path, len(source), doc["source_sha256"]), (pdf, doc["pdf_bytes"], doc["pdf_sha256"])):
        line = f"| `{PurePosixPath(name).name}` | {size} | `{sha}` |"
        if note.splitlines().count(line) != 1:
            raise ValueError("The multiline form source or PDF differs from the reviewed bytes")
    verify_content(source, MANUAL_FORM_SCRIPTS, max_script_bytes=1024)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Multiline form saved layout differs")


def successor_spacing_print_report(report, source):
    return report == SUCCESSOR_REPORT and source in SUCCESSOR_INPUTS


def caret_axis_print_report(report, source):
    path = PurePosixPath(source)
    return report == CARET_AXIS_REPORT and str(path.parent) == CARET_AXIS_FOLDER and path.suffix in {".hwp", ".hwpx"}


def point_supplier_print_report(report, source):
    path = PurePosixPath(source)
    return (report == POINT_SUPPLIER_PRINT and str(path.parent) == f"{POINT_SUPPLIER_FOLDER}/inputs"
            and path.suffix == ".hwpx" and path.stem in POINT_SUPPLIER_STEMS)


def adapter_print_report(report, source):
    return report == ADAPTER_PRINT and source in ADAPTER_PRINT_INPUTS


def partial_table_print_report(report, source):
    return report == PARTIAL_TABLE_PRINT and source == PARTIAL_TABLE_INPUT


def caption_ladder_print_report(report, source):
    return report == CAPTION_LADDER_REPORT and source == CAPTION_LADDER_INPUT


def verify_path_independent_hwpx(source, *, local_field_count=0, known_script_hashes=None, validate_contextual_start=None,
                                 accept_empty_layout_field=False):
    """Check that the archived HWPX does not depend on its original path."""
    verify_content(source, known_script_hashes)
    checked_fields = 0
    with ZipFile(BytesIO(source)) as package:
        for part in package.namelist():
            if not part.lower().endswith((".xml", ".hpf", ".rdf")):
                continue
            if package.getinfo(part).file_size > 32 * 1024 * 1024:
                raise ValueError("Archived HWPX has an oversized metadata part")
            try:
                root = ElementTree.fromstring(package.read(part))
            except ElementTree.ParseError as error:
                raise ValueError("Archived HWPX has malformed metadata") from error
            if validate_contextual_start is not None:
                local_nodes = verified_filled_field_nodes(root, validate_contextual_start)
            else:
                local_nodes = verified_filled_field_nodes(root) if local_field_count else set()
            checked_fields += len(local_nodes) // 2
            if accept_empty_layout_field and part == "Contents/header.xml":
                header = "{http://www.hancom.co.kr/hwpml/2011/head}"
                local_nodes.update(field for layout in root.iter(header + "layoutCompatibility")
                                   for field in layout.findall(header + "field")
                                   if not field.attrib and not len(field) and not (field.text or "").strip())
            for node in root.iter():
                tag = node.tag.lower().rsplit("}", 1)[-1]
                if node not in local_nodes and any(kind in tag for kind in ("field", "hyperlink", "ole")):
                    raise ValueError("Archived HWPX contains context-dependent objects")
                if tag == "linkinfo" and (node.get("path") != "" or len(node) or (node.text or "").strip()
                                          or node.attrib.keys() - {"path", "pageInherit", "footnoteInherit"}):
                    raise ValueError("Archived HWPX links another document")
                if any(key.rsplit("}", 1)[-1].lower() in {"documentpath", "filename", "externalpath"} and value
                       for key, value in node.attrib.items()):
                    raise ValueError("Archived HWPX depends on a named document")
    if checked_fields != local_field_count:
        raise ValueError("The archived HWPX has a different number of verified local controls")


def verify_coanchored_hwp_print(doc, raw, read):
    report = archived_coanchored_hwp
    revision = doc["reference_revision"]
    archive = json.loads(raw)
    rows = {}
    for row in archive["sources"]:
        path = posixpath.normpath(posixpath.join(report.FOLDER, row["source"]))
        if path in {report.INPUT, report.TWIN}:
            if path in rows:
                raise ValueError("Duplicate archived #3587 source")
            rows[path] = row

    fmt = {report.INPUT: ("hwp", "scripts_disabled"), report.TWIN: ("hwpx", "none")}
    inputs, pdfs = {}, {}
    mode = MODES["2020"][1]
    for path, (extension, preprocess) in fmt.items():
        row = rows[path]
        printed = row["print"]
        filename = f"c-form-labnote-001-stage11-filled-{extension}-hancom2020.pdf"
        fields = ("engine", "hancom_version", "input_format", "pdf_page_count", "input_preprocess", "pdf_output_mode")
        if (tuple(printed[field] for field in fields) != ("2020", "11.0.0.9136", extension, 2, preprocess, mode)
                or row["pdf"] != filename or type(printed["pdf_print_method"]) is not int
                or printed["pdf_print_method"] != 0 or not JOB.fullmatch(printed["job_id"])):
            raise ValueError("The #3587 Print job conditions differ")
        inputs[path] = checked_asset(read, revision, path, row["source_sha256"])
        pdfs[path] = checked_asset(read, revision, f"{report.FOLDER}/{filename}", row["pdf_sha256"])
        if len(pdfs[path]) != row["pdf_bytes"]:
            raise ValueError("The archived #3587 PDF size differs")

    original = rows[report.INPUT]
    fields = ("pdf", "source_sha256", "pdf_sha256", "pages", "pdf_bytes", "hancom", "hancom_version",
              "input_preprocess", "print_mode", "print_method", "job_id", "compat")
    expected = (f"{report.FOLDER}/{original['pdf']}", original["source_sha256"], original["pdf_sha256"],
                2, len(pdfs[report.INPUT]), "2020", "11.0.0.9136", "scripts_disabled", mode, 0,
                original["print"]["job_id"], "2022")
    if (tuple(doc[field] for field in fields) != expected or type(doc["print_method"]) is not int
            or rows[report.TWIN]["print"]["job_id"] == original["print"]["job_id"]
            or (archive["layout_generation"], archive["dpi"]) != ("2022", 96)):
        raise ValueError("The registered #3587 HWP Print differs from the archive")
    for backend in ("native", "wasm"):
        argv = original["backends"][backend]["command"]
        if (argv[argv.index("--compat") + 1], argv[argv.index("--dpi") + 1]) != ("2022", "96"):
            raise ValueError("The archived #3587 comparison uses a different layout or resolution")
    report.verify_resources(inputs[report.INPUT], revision, read)
    verify_path_independent_hwpx(inputs[report.TWIN], accept_empty_layout_field=True)
    return report.verify_twinned_pages(pdfs[report.INPUT], pdfs[report.TWIN], 2)


def verify_caption_ladder_print(doc, raw, source, read):
    if (not caption_ladder_print_report(doc["reference_evidence"], doc["input"]) or doc["pdf"] != CAPTION_LADDER_PDF
            or doc.get("job_id") is not None
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["compat"], doc["pages"])
            != ("2024", "13.0.0.3901", "not recorded", "not recorded", "not recorded", "2022", 32)):
        raise ValueError("Caption-ladder desktop Print conditions differ")
    note = raw.decode()
    expected = (f"- 원본 `{CAPTION_LADDER_ARCHIVED_INPUT}` · SHA-256 `{doc['source_sha256']}`",
                "- 한컴 2024 13.0.0.3901 Hancom PDF Print · 32쪽",
                f"  `{CAPTION_LADDER_PDF}` · SHA-256 `{doc['pdf_sha256']}`")
    if not all(note.splitlines().count(line) == 1 for line in expected):
        raise ValueError("Caption-ladder report does not identify the original and independent Print")
    archived = checked_asset(read, doc["reference_revision"], CAPTION_LADDER_ARCHIVED_INPUT, doc["source_sha256"])
    if archived != source or layout_source(source, doc) != doc["compat"]:
        raise ValueError("Frozen and archived caption-ladder originals differ")
    verify_path_independent_hwpx(source)


def reflowed_cell_print_report(report, source):
    return report == REFLOWED_CELL_REPORT and source == REFLOWED_CELL_INPUT


def bitmap_palette_print_report(report, source):
    return report == BITMAP_PALETTE_REPORT and source == BITMAP_PALETTE_ROOT + ".hwpx"


def verify_reflowed_cell_print(doc, raw, source):
    expected = ("2022", "12.0.0.4547", "not recorded", "not recorded", "not recorded", "2022", 1)
    if (not reflowed_cell_print_report(doc["reference_evidence"], doc["input"]) or doc["pdf"] != REFLOWED_CELL_PDF
            or doc.get("job_id") is not None or tuple(doc[name] for name in (
                "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")) != expected):
        raise ValueError("Reflowed-cell desktop Print conditions differ")
    review = raw.decode()
    rows = [line for line in review.splitlines() if line.startswith("- `pr9004` 입력 ")]
    expected_text = (doc["input"], doc["pdf"], f"`{doc['source_sha256']}`", f"`{doc['pdf_sha256']}`",
                     "Hwp 2022 12.0.0.4547", "Hancom PDF 1.3.0.547")
    if (len(rows) != 1 or not all(text in rows[0] for text in expected_text)
            or "입력과 PDF는 검토 commit의 파일과 실제 실행 바이트를 대조했다. 기존의 유효한 데스크톱 한컴 Print를 재사용했으며" not in review):
        raise ValueError("Reflowed-cell report does not identify the original and independent Print")
    verify_path_independent_hwpx(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Reflowed-cell saved layout differs")


def verify_bitmap_palette_print(doc, raw, source):
    expected = ("2024", "13.0.0.3901", "one-up", "not recorded", "not recorded", "2022", 1)
    if (not bitmap_palette_print_report(doc["reference_evidence"], doc["input"])
            or doc["pdf"] != BITMAP_PALETTE_ROOT + "-2024.pdf" or doc.get("job_id") is not None
            or tuple(doc[name] for name in (
                "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")) != expected):
        raise ValueError("Bitmap palette Print conditions differ")
    note = raw.decode()
    references = (f"`{doc['input']}`, SHA-256 `{doc['source_sha256']}`.",
                  f"독립 Print `{doc['pdf']}`, SHA-256 `{doc['pdf_sha256']}`.",
                  "팔레트 대조군은 같은512×512 BMP를 다섯 원본 control로 넣고",
                  "한컴2024(13.0.0.3901) MCP Print1-up이며")
    if not all(note.count(reference) == 1 for reference in references):
        raise ValueError("Bitmap palette report does not identify the original and independent Print")
    verify_path_independent_hwpx(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Bitmap palette saved layout differs")


def numbering_print_report(report, source):
    return report == NUMBERING_PRINT_REPORT and source in NUMBERING_PRINT_CASES


def residual_2024_hwpx_print_report(report, source):
    return report == RESIDUAL_2024_PRINT_REPORT and source in RESIDUAL_2024_HWPX


def verify_residual_2024_hwpx_print(doc, raw, source):
    path = doc["input"]
    if not residual_2024_hwpx_print_report(doc["reference_evidence"], path):
        raise ValueError("Unexpected original in the 2024 residual Print archive")
    issue, pages = RESIDUAL_2024_HWPX[path]
    pdf_name = f"{issue}-original-2024.pdf"
    if (doc["pdf"], doc["pages"], doc["compat"], doc["hancom"], doc["hancom_version"], doc["print_mode"],
            doc["print_method"], doc["input_preprocess"]) != (
                f"{RESIDUAL_2024_PRINT_ROOT}/{pdf_name}", pages, "2022", "2024", "13.0.0.4225", "one-up", 0, "none"):
        raise ValueError("Archived 2024 Print conditions differ")
    note = raw.decode()
    expected = [
        f"#{issue} HWPX",
        f"[{PurePosixPath(path).name}](../../{path}) `{doc['source_sha256']}`",
        f"[{pdf_name}]({pdf_name}) `{doc['pdf_sha256']}`",
        str(pages),
        "13.0.0.4225 · `none`",
        doc["job_id"],
    ]
    rows = [[field.strip() for field in line.strip("|").split("|")]
            for line in note.splitlines() if line.startswith("| #")]
    matches = [row for row in rows if row[0] == expected[0] or row[-1].strip("`") == expected[-1]]
    if (len(matches) != 1 or matches[0][:-1] != expected[:-1] or matches[0][-1].strip("`") != expected[-1]
            or not JOB.fullmatch(expected[-1]) or type(doc["print_method"]) is not int
            or "쪽당 한 장씩 출력했다. 인쇄 방식은 모두 `0`이다." not in note):
        raise ValueError("The 2024 Print receipt does not identify the exact original and PDF")
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The 2024 Print original uses a different saved layout")
    verify_path_independent_hwpx(source)


def sample16_print_report(report, source):
    return report == SAMPLE16_PRINT_TABLE and source == SAMPLE16_PRINT_INPUT


def sample16_print_alias(report, source, donor, digest):
    return (sample16_print_report(report, donor) and source in SAMPLE16_PRINT_ALIASES and digest == SAMPLE16_PRINT_SHA)


def control_7600_print_report(report, source):
    return report == SAMPLE16_PRINT_TABLE and source in CONTROL_7600_PRINTS


def verify_control_7600_print(doc, raw, source, read):
    path = doc["input"]
    number, reviewed_pages, pages, job, source_sha = CONTROL_7600_PRINTS[path]
    engine, version, compat = ("2020", "11.0.0.9136", "2022") if number in CONTROL_7600_HANCOM_2020 else (
        "2024", "13.0.0.3901", "2024")
    name = f"input-{number:02d}-{PurePosixPath(path).stem}-{engine}.pdf"
    pdf_link = f"assets/pr_7600_control_print_20261006/{name}"
    expected = (f"mydocs/pr/{pdf_link}", engine, version, "one-up", pages, compat, "none", job, source_sha)
    actual = tuple(doc.get(key) for key in ("pdf", "hancom", "hancom_version", "print_mode", "pages",
                                           "compat", "input_preprocess", "job_id", "source_sha256"))
    if actual != expected or type(doc["print_method"]) is not int or doc["print_method"] != 0:
        raise ValueError("Archived control Print conditions differ")
    pair = (f"| `input-{number:02d}` | [`{path}`](../../../{path}) | [{engine} Print PDF](../{pdf_link}) | "
            f"{reviewed_pages} / {pages} | `{job}` | `{doc['pdf_sha256']}` |")
    table = raw.decode()
    if table.splitlines().count(pair) != 1 or table.count(CONTROL_7600_OPTIONS) != 1:
        raise ValueError("The control Print archive does not identify the original and PDF")
    if path.endswith(".hwpx"):
        verify_path_independent_hwpx(source)
    else:
        revision = doc["reference_revision"]
        blanks = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{file}") for stream, file in BLANK_STREAMS.items()}
        # The education fixtures use the same path-free sentinel as the reviewed stock Hancom controls.
        blanks["DocOptions/_LinkDoc"] = bytes(520) + b"\x01" + bytes(3) if number < 18 else bytes(524)
        if number in CONTROL_7600_SCRIPTS:
            import olefile

            with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as document:
                script = document.openstream("Scripts/DefaultJScript").read(257)
            if len(script) > 256 or sha256(script).hexdigest() != CONTROL_7600_SCRIPTS[number]:
                raise ValueError("The approved inert Hancom script template differs")
            blanks["Scripts/DefaultJScript"] = script
        verify_self_contained_hwp(source, blanks)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The control Print original uses a different saved layout")


def verify_sample16_original_print(doc, raw, source, read):
    if (not sample16_print_report(doc["reference_evidence"], doc["input"])
            or doc.get("print_note") != SAMPLE16_PRINT_NOTE or doc["source_sha256"] != SAMPLE16_PRINT_SHA):
        raise ValueError("Unexpected original for the archived sample16 HWP Print")
    actual = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["pages"],
              doc["compat"], doc["input_preprocess"], doc.get("job_id"))
    if (actual != (SAMPLE16_PRINT_PDF, "2024", "13.0.0.3901", "one-up", 64, "2024", "none", SAMPLE16_PRINT_JOB)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Archived sample16 HWP Print conditions differ")
    pdf_link = SAMPLE16_PRINT_PDF.removeprefix("mydocs/pr/")
    pair = (f"| `input-17` | [`{SAMPLE16_PRINT_INPUT}`](../../../{SAMPLE16_PRINT_INPUT}) | "
            f"[2024 Print PDF](../{pdf_link}) | 65 / 64 | `{SAMPLE16_PRINT_JOB}` | `{doc['pdf_sha256']}` |")
    table = raw.decode()
    if table.splitlines().count(pair) != 1 or table.count(CONTROL_7600_OPTIONS) != 1:
        raise ValueError("The sample16 HWP Print table does not identify the original and PDF")
    revision = doc["reference_revision"]
    note = checked_asset(read, revision, SAMPLE16_PRINT_NOTE, doc["print_note_sha256"]).decode()
    if (note.count(f"| HWP5 원본 | `{SAMPLE16_PRINT_SHA}` |") != 1
            or note.count(f"HWP5의 기존 2024 Print job은 `{SAMPLE16_PRINT_JOB}`이고,") != 1
            or layout_source(source, doc) != doc["compat"]):
        raise ValueError("The sample16 HWP Print note names a different source or job")


def giant_cell_print_report(report, source):
    return report == NESTED_FRAME_REPORT and source == GIANT_CELL_INPUT


def verify_giant_cell_print(doc, raw, source, read):
    if (not giant_cell_print_report(doc["reference_evidence"], doc["input"])
            or doc.get("print_note") != NESTED_FRAME_NOTE):
        raise ValueError("Unexpected original or conditions note for the giant-cell Print")
    actual = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["pages"],
              doc["compat"], doc["input_preprocess"], doc.get("job_id"))
    if (actual != (GIANT_CELL_PDF, "2024", "13.0.0.3901", "frame_print_to_pdf_ex_one_up",
                   115, "2024", "scripts_disabled", GIANT_CELL_JOB)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Archived giant-cell Print conditions differ")
    pair = (f"`{GIANT_CELL_INPUT}`: SHA-256 `{doc['source_sha256']}`.\n"
            f"  기준: [`original-hwp-2024.pdf`](../../{GIANT_CELL_PDF}),\n"
            f"  SHA-256 `{doc['pdf_sha256']}`, engine 2024, 115쪽.\n  MCP job `{GIANT_CELL_JOB}`.")
    if raw.decode().count(pair) != 1:
        raise ValueError("The giant-cell Print archive does not identify the original and PDF")
    revision = doc["reference_revision"]
    note = checked_asset(read, revision, NESTED_FRAME_NOTE, doc["print_note_sha256"]).decode()
    build = f"| HWP | 2024 `13.0.0.3901` | 115 | `{GIANT_CELL_JOB}` | `{doc['pdf_sha256']}` |"
    settings = ("둘 다 PrintMethod 0이다. 2024는 `frame_print_to_pdf_ex_one_up`, 2020은\n"
                "`hancom2020_pdf_driver_one_up`이다. HWP는 알려진 빈 스크립트 placeholder를\n"
                "해시 대조한 후 비활성화했고, HWPX에는 스크립트가 없다. 원본은 변경하지 않았다.")
    if note.splitlines().count(build) != 1 or note.count(settings) != 1:
        raise ValueError("The giant-cell Print job lacks matching installed build or preprocessing evidence")
    blanks = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{file}") for stream, file in BLANK_STREAMS.items()}
    blanks["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(source, blanks)


def paste_print_report(report, source):
    path = PurePosixPath(source)
    return report == PASTE_PRINT and path.suffix == ".hwp" and str(path.parent) == PASTE_INPUTS and path.stem in PASTE_JOBS


def verify_paste_print(doc, raw, source, read):
    path = doc["input"]
    if not paste_print_report(doc["reference_evidence"], path):
        raise ValueError("Unexpected original in the archived paste Print")
    stem = PurePosixPath(path).stem
    pdf = f"{PASTE_PDFS}/{stem}-2020.pdf"
    conditions = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["pages"],
                  doc["compat"], doc["input_preprocess"], doc.get("job_id"))
    if (conditions != (pdf, "2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up",
                       1, "2022", "not recorded", PASTE_JOBS[stem])
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Archived paste Print conditions differ")
    expected_pair = (f"- [{stem}.hwp](../../../{path}), SHA-256 `{doc['source_sha256']}` → "
                     f"[독립 Print PDF](../../../{pdf}), SHA-256 `{doc['pdf_sha256']}`.")
    options = "`engine=2020`, 실제 한컴11.0.0.9136, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`"
    jobs = ", ".join(f"`{job}`" for job in PASTE_JOBS.values())
    note = raw.decode()
    if note.splitlines().count(expected_pair) != 1 or note.count(f"{options}; job {jobs}이다.") != 1:
        raise ValueError("The paste Print archive does not identify this original and PDF")
    revision = doc["reference_revision"]
    blanks = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{file}") for stream, file in BLANK_STREAMS.items()}
    verify_self_contained_hwp(source, blanks)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The paste Print original uses a different saved layout")


def transform_print_report(report, source):
    return report == TRANSFORM_PRINT_REPORT and source in TRANSFORM_PRINTS


def verify_transform_print(doc, raw, source, read):
    path = doc["input"]
    if not transform_print_report(doc["reference_evidence"], path):
        raise ValueError("Unexpected original in the transform Print archive")
    name, engine, version, mode = TRANSFORM_PRINTS[path]
    pdf = f"{TRANSFORM_PRINT_ROOT}/{name}"
    conditions = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"],
                  doc["pages"], doc["compat"], doc["input_preprocess"])
    if (conditions != (pdf, engine, version, mode, 1, "2022", "not recorded")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or doc.get("job_id") is not None):
        raise ValueError("Archived transform Print conditions differ")
    item = (f"| `{path}` | `{doc['source_sha256']}` | `{pdf}` | `{doc['pdf_sha256']}` | "
            f"{engine} ({version}) / {mode} method 0 / 1 |")
    note = raw.decode()
    if (note.splitlines().count(item) != 1
            or "실제 한컴 Print start/status/download로 확보했다." not in note
            or "용지·방향·100%·전쪽·1-up을 유지하고" not in note):
        raise ValueError("The transform Print receipt does not identify the original and PDF")
    revision = doc["reference_revision"]
    blanks = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{filename}")
              for stream, filename in BLANK_STREAMS.items()}
    if name == "rotated-hwp-2024.pdf":
        # This archived fixture stores an empty LinkDoc stream in a different encoding.
        blanks["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(source, blanks)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The transform Print original uses a different saved layout")


def verify_numbering_print(doc, raw, source, read):
    path = doc["input"]
    if not numbering_print_report(doc["reference_evidence"], path):
        raise ValueError("Unexpected archived numbering source")
    number, saved = NUMBERING_PRINT_CASES[path], PurePosixPath(path)
    stem = f"{saved.stem}-{saved.suffix[1:]}"
    pdf = f"pdf/semanticist21-20261105/pr{number}/{stem}-2020.pdf"
    mode = "hancom2020_pdf_driver_one_up"
    if (doc["pdf"] != pdf or not JOB.fullmatch(doc.get("job_id") or "") or type(doc["print_method"]) is not int
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["compat"]) != ("2020", "11.0.0.9136", mode, 0, "not recorded", "2022")):
        raise ValueError("Archived numbering Print conditions differ")
    row = f"| {pdf} | `{doc['pdf_sha256']}` | 2020 / 11.0.0.9136 | 0 / {mode} | `{doc['job_id']}` |"
    if raw.decode().splitlines().count(row) != 1:
        raise ValueError("Archived numbering receipt does not identify this PDF and job")

    revision = doc["reference_revision"]
    measured = read(revision, f"{NUMBERING_PRINT_ROOT}/measurements.md").decode()
    label = f"{number}-{stem}-2022"
    section = re.split(r"^### ", measured, flags=re.M)
    matches = [case for case in section if case.startswith(label + "\n")]
    for title, filename, digest in (("원본", path, doc["source_sha256"]), ("독립 Print PDF", pdf, doc["pdf_sha256"])):
        if (len(matches) != 1 or not any(line.startswith(f"- {title}: [{filename}]")
                                        and f"SHA-256 `{digest}`." in line
                                        for line in matches[0].splitlines())):
            raise ValueError("Archived numbering measurement pairs different bytes")
    review = read(revision, f"mydocs/pr/archives/pr_{number}_review.md").decode()
    lines = [line for line in review.splitlines()
             if f"](../../../{path})" in line and f"](../../../{pdf})" in line]
    if (len(lines) != 1 or not lines[0].startswith("|")
            or lines[0].split("|")[2].strip() != str(doc["pages"]) or label not in lines[0]):
        raise ValueError("Archived numbering review does not attest the same original and PDF")
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Archived numbering source layout differs")
    if saved.suffix == ".hwpx":
        verify_path_independent_hwpx(source)
    else:
        blank = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{file}")
                 for stream, file in BLANK_STREAMS.items()}
        if number not in {8549, 8602}:
            blank["DocOptions/_LinkDoc"] = bytes(524)
        verify_self_contained_hwp(source, blank)


def verify_archived_hwp_adapter_or_table(doc, raw, source, read):
    path, report = doc["input"], doc["reference_evidence"]
    adapter = adapter_print_report(report, path)
    mode = MODES["2020"][1]
    build = "11.0.0.9136"
    expected = dict(engine="2020", hancom_version=build, pdf_output_mode=mode, pdf_print_method=0)
    preprocessing = "scripts_disabled" if adapter else "not recorded"
    pdf = f"pdf/pr7559_review/{PurePosixPath(path).stem}-2020.pdf" if adapter else PARTIAL_TABLE_PDF
    if ((not adapter and not partial_table_print_report(report, path)) or doc["pdf"] != pdf
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", build, mode, preprocessing, "2022", 1 if adapter else 2)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized archived adapter or partial table Print conditions")
    archive = json.loads(raw)
    if adapter:
        if archive["byte_copies_only"] is not True or archive["new_document_generation"] != 0:
            raise ValueError("Adapter archive does not identify byte copies of the original sources")
        rows = [row for row in archive["records"] if row["input"]["path"] == path
                or row["print"]["job_id"] == doc["job_id"]]
        if len(rows) != 1:
            raise ValueError("Adapter archive does not bind a unique Print job")
        row, = rows
        original, paper, receipt = row["input"], row["pdf"], row["print"]
        pair = (original["path"], original["sha256"], original["bytes"], paper["path"], paper["sha256"], paper["bytes"])
        if pair != (path, doc["source_sha256"], len(source), pdf, doc["pdf_sha256"], doc["pdf_bytes"]):
            raise ValueError("Adapter Print source or PDF bytes differ")
        expected.update(job_id=doc["job_id"], input_preprocess=preprocessing, pdf_page_count=1,
                        backend="hwp-managed-direct-dll-host")
    else:
        rows = [row for row in archive if row["input"] == path or row["job_id"] == doc["job_id"]]
        if len(rows) != 1:
            raise ValueError("Partial table archive does not bind a unique Print job")
        row, = rows
        if tuple(row[key] for key in ("input", "input_sha256", "pdf_sha256", "job_id", "status", "engine")) != (
                path, doc["source_sha256"], doc["pdf_sha256"], doc["job_id"], "succeeded", "2020"):
            raise ValueError("Partial table's terminal receipt differs")
        receipt = row["result"]
        expected["bytes"] = doc["pdf_bytes"]
    if (any(receipt.get(key) != value for key, value in expected.items())
            or type(receipt["pdf_print_method"]) is not int):
        raise ValueError("Archived adapter or partial table Print receipt conditions differ")
    verify_factory_hwp(doc, source, read)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Adapter or partial table saved layout differs")


def verify_point_supplier_print(doc, raw, source, read):
    path = doc["input"]
    stem = PurePosixPath(path).stem
    pdf = f"pdf/verified-point-suppliers/{stem}-2020.pdf"
    condition = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["compat"])
    if (not point_supplier_print_report(doc["reference_evidence"], path) or doc["pdf"] != pdf or doc["pages"] != 1
            or condition != ("2020", "11.0.0.9136", MODES["2020"][1], "not recorded", "2022")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized point supplier Print case or conditions")
    note = raw.decode()
    statement = ("한컴 2020 **11.0.0.9136**, `PrintMethod=0`, `hancom2020_pdf_driver_one_up`으로 "
                 "각 입력 자체를 실제 인쇄했다.")
    row = f"| `{stem}.hwpx` | `{doc['job_id']}` |"
    if statement not in " ".join(note.split()) or note.splitlines().count(row) != 1:
        raise ValueError("Point supplier archive does not attest this original job")
    manifest = json.loads(read(doc["reference_revision"], f"{POINT_SUPPLIER_FOLDER}/independent_coordinates.json"))
    expected = manifest[stem]
    if (expected["input_sha256"], expected["pdf_sha256"]) != (doc["source_sha256"], doc["pdf_sha256"]):
        raise ValueError("Point supplier original or Print digest differs")
    verify_content(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Point supplier saved layout differs")


def verify_caret_axis_print(doc, raw, source, read):
    path = PurePosixPath(doc["input"])
    expected_pdf = f"pdf/issue7819_char_overlap_caret_axis/{path.stem}-{path.suffix[1:]}-2020.pdf"
    if (not caret_axis_print_report(doc["reference_evidence"], doc["input"]) or doc["pdf"] != expected_pdf
            or doc.get("job_id") is not None or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", "11.0.0.9136", MODES["2020"][1], "not recorded", "2022", 1)):
        raise ValueError("Unrecognized caret axis Print case or conditions")
    note = " ".join(raw.decode().split())
    if ("입력 22개와 각 입력을 실제 한컴 2020에서 Print한 PDF 22개" not in note
            or "11.0.0.9136·PrintMethod 0·`hancom2020_pdf_driver_one_up`" not in note
            or f"(../../../{CARET_AXIS_TABLE})" not in note):
        raise ValueError("The caret axis archive does not identify original independent Print evidence")
    table = read(doc["reference_revision"], CARET_AXIS_TABLE).decode()
    entries = list(csv.DictReader(StringIO(table), delimiter="\t"))
    if len(entries) != 22 or len({entry["input"] for entry in entries}) != 22:
        raise ValueError("The source evidence does not cover 22 distinct caret axis originals")
    matched = [entry for entry in entries if entry["input"] == doc["input"]]
    expected = (doc["source_sha256"], expected_pdf, doc["pdf_sha256"], "1")
    if len(matched) != 1 or tuple(matched[0][field] for field in ("input_sha256", "pdf", "pdf_sha256", "pages")) != expected:
        raise ValueError("Caret axis Print source, PDF or page count differs from the reviewed evidence")
    if path.suffix == ".hwp":
        verify_factory_hwp(doc, source, read)
    else:
        verify_content(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Caret axis saved layout differs")


def verify_successor_spacing_print(doc, raw, source, read):
    path = doc["input"]
    stem = PurePosixPath(path).stem
    pdf = f"pdf/computed-successor-spacing/{stem}-2020.pdf"
    params = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["compat"])
    if (path not in SUCCESSOR_INPUTS or doc["pdf"] != pdf or doc["pages"] != SUCCESSOR_INPUTS[path]
            or params != ("2020", "11.0.0.9136", MODES["2020"][1], "scripts_disabled", "2022")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized successor spacing Print case or conditions")
    note = raw.decode()
    statement = ("각 입력 자체를 MCP의 **한컴 2020 11.0.0.9136**, `PrintMethod=0`, 1-up으로 "
                 "인쇄했다. PDF는 `pdf/computed-successor-spacing/`에 보존한다. 인쇄 경로는 "
                 "`hancom2020_pdf_driver_one_up`이며 입력 전처리는 `scripts_disabled`다.")
    row = (f"| `{stem}` | {doc['pages']} | `{doc['job_id']}` | "
           f"`{doc['source_sha256']}` | `{doc['pdf_sha256']}` |")
    if statement not in " ".join(note.split()) or note.splitlines().count(row) != 1:
        raise ValueError("Successor spacing Print table differs from the frozen input or job")
    coordinates = "multiline" if doc["pages"] == 3 else "spacing"
    archived = json.loads(read(doc["reference_revision"], f"{SUCCESSOR_FOLDER}/{coordinates}_coordinates.json"))[stem]
    recorded_pages = len(archived["pages"]) if coordinates == "multiline" else archived["page_count"]
    expected = (path, doc["source_sha256"], pdf, doc["pdf_sha256"], doc["pages"])
    if (archived["input"], archived["input_sha256"], archived["pdf"], archived["pdf_sha256"], recorded_pages) != expected:
        raise ValueError("Successor spacing coordinate evidence used different input or PDF bytes")
    if path.endswith(".hwp"):
        verify_factory_hwp(doc, source, read)
    else:
        verify_content(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Successor spacing document uses a different saved layout")


def verify_manual_form_print(doc, raw, source):
    path = doc["input"]
    pdf = path.removesuffix(".hwpx") + "-2024.pdf"
    params = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"], doc["input_preprocess"],
              doc["compat"], doc["pages"])
    if (path not in MANUAL_FORM_INPUTS or doc["pdf"] != pdf or doc.get("job_id") is not None
            or params != ("2024", "13.0.0.3901", "not recorded", "not recorded", "not recorded", "2022", 1)):
        raise ValueError("Unrecognized operator-attested original form or Print conditions")
    note = raw.decode()
    _, heading, passage = note.partition("\n## 수동 기준 PDF의 Print 출처 확인 — 2026-10-05\n")
    manual = passage.partition("\n## ")[0]
    source_row = (f"[{PurePosixPath(path).name}](../../../{path}), SHA-256 `{doc['source_sha256']}` → "
                  f"[독립 Print PDF](../../../{pdf}), SHA-256 `{doc['pdf_sha256']}`.")
    if (not heading or "한컴 파일 → 인쇄(Print) → PDF 출력본이라고 확인했다." not in manual
            or manual.count(f"`{pdf}` SHA-256 `{doc['pdf_sha256']}`.") != 1 or note.count(source_row) != 1):
        raise ValueError("Manual form Print archive does not bind the frozen input and PDF")
    verify_content(source, MANUAL_FORM_SCRIPTS, max_script_bytes=1024)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Manual form Print layout generation differs")


def verify_page_image_print(doc, raw, source, read):
    note = raw.decode()
    if (doc["input"] != PAGE_IMAGE_INPUT or doc["pdf"] != PAGE_IMAGE_INPUT.removesuffix(".hwpx") + "-2020.pdf"
            or doc.get("job_id") is not None
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", "11.0.0.9166", "not recorded", "not recorded", "not recorded",
                                                 "2022", 1)
            or f"한컴 2020 11.0.0.9166 Print 1쪽이며 SHA-256 `{doc['pdf_sha256']}`다." not in note
            or "자동 변환의 매크로 거절과 수동 정상 출력은 구분한다." not in note):
        raise ValueError("The operator review does not identify this manual page-image Print")
    inputs = json.loads(read(doc["reference_revision"], f"{PAGE_IMAGE_ROOT}/verification-inputs.json"))
    matches = [row for row in inputs if row["key"] == "api-page-image"]
    if len(matches) != 1 or tuple(matches[0][key] for key in ("input", "input_sha256", "pdf", "pdf_sha256")) != (
            doc["input"], doc["source_sha256"], doc["pdf"], doc["pdf_sha256"]):
        raise ValueError("Manual Print case differs from the reviewed input and PDF digests")
    verify_content(source, PAGE_IMAGE_SCRIPTS)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Manual Print case has a different saved layout")


def verify_edit_boundary_print(doc, raw, source, read):
    path = doc["input"]
    if (path not in EDIT_BOUNDARY_PRINTS or doc["pages"] != EDIT_BOUNDARY_PRINTS[path][0]
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["compat"])
            != ("2020", "11.0.0.9136", MODES["2020"][1], "not recorded", "2022")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized #9063 Print case or conditions")
    edited = path.startswith("mydocs/")
    heading = "보정 검증의 독립 Print 원장" if edited else "독립 Desktop Print"
    parts = raw.decode().split(f"\n## {heading}\n")
    if len(parts) != 2:
        raise ValueError("The edit-boundary archive has no unique Print table")
    block = parts[1].split("\n## ", 1)[0]
    attestation = ("engine 2020, 한컴 11.0.0.9136, Print method 0 및 one-up을 확인했다." if edited else
                   "실제 한컴 `11.0.0.9136`, Print method `0`, mode `hancom2020_pdf_driver_one_up`.")
    original = f"`{path}`" if edited else PurePosixPath(path).name
    row = (f"| {original} | `{doc['source_sha256']}` | `{doc['job_id']}` | `{doc['pdf']}` | "
           f"`{doc['pdf_sha256']}` | {doc['pdf_bytes']} |")
    if attestation not in block or block.splitlines().count(row) != 1:
        raise ValueError("The edit-boundary archive identifies a different Print or input")
    verify_factory_hwp(doc, source, read)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Edit-boundary Print case has a different saved layout")


def verify_issue665_print(doc, raw, source, read):
    """Bind the authored reference or the separately printed generated fixture to its own job."""
    name = issue665_print_case(doc["input"])
    mode = MODES["2024"][1]
    if (not name or doc["pdf"] != f"pdf/issue665/{name}-2024.pdf"
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2024", "13.0.0.3901", mode, "not recorded", "2024", 1)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized #665 Print case or conditions")
    job = json.loads(raw).get(name, {})
    result, local_pdf = job.get("result", {}), job.get("local_pdf", {})
    if ((job.get("engine"), job.get("status"), job.get("job_id")) != ("2024", "succeeded", doc["job_id"])
            or (result.get("engine"), result.get("hancom_version"), result.get("pdf_print_method"),
                result.get("pdf_output_mode")) != ("2024", "13.0.0.3901", 0, mode)
            or result.get("input_preprocess") is not None
            or result.get("sha256") not in (None, doc["pdf_sha256"])
            or result.get("output_bytes") not in (None, doc["pdf_bytes"])
            or result.get("page_count") not in (None, 1)
            or (local_pdf.get("sha256"), local_pdf.get("bytes"), local_pdf.get("pages"))
            != (doc["pdf_sha256"], doc["pdf_bytes"], 1)):
        raise ValueError("#665 terminal Print or its downloaded PDF differs")

    revision = doc["reference_revision"]
    note = " ".join(read(revision, f"{ISSUE665_NOTES}/README.md").decode().split())
    if ("독립 기준 HWPX는 새 builder 출력에서 복사하지 않고" not in note
            or "측정일 2026-11-02, 96 DPI, Print profile, compat 2024" not in note):
        raise ValueError("#665 review omits the independent inputs or selected compatibility")
    hashes = read(revision, f"{ISSUE665_NOTES}/inputs.sha256").decode().splitlines()
    for path, value in ((doc["input"], doc["source_sha256"]), (doc["pdf"], doc["pdf_sha256"])):
        if hashes.count(f"{value}  {path}") != 1:
            raise ValueError("#665 fixture or downloaded PDF differs from the original review hashes")
    comparison = json.loads(read(revision, f"{ISSUE665_NOTES}/devel-comparison.json"))["runs"]
    paired = [row for row in comparison if row["case"] == name and row["pdf"] == doc["pdf"]
              and row["pdf_sha256"] == doc["pdf_sha256"] and (name != "shared-boxed-generated" or
              (row["input"], row["input_sha256"]) == (doc["input"], doc["source_sha256"]))]
    if len(paired) != 2 or {row["backend"] for row in paired} != {"native", "wasm"}:
        raise ValueError("#665 original review links a different Print PDF or generated input")
    verify_content(source)
    if layout_source(source, doc) != "2022":
        raise ValueError("#665 fixture has a different saved layout generation")


def verify_square_wrap_print(doc, raw, source, read):
    stem = PurePosixPath(doc["input"]).stem
    if (not square_wrap_print_report(doc["reference_evidence"], doc["input"])
            or doc["pdf"] != f"pdf/issue8282/{stem}-2020.pdf" or doc["job_id"] != SQUARE_WRAP_JOBS[stem]
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", "11.0.0.9136", MODES["2020"][1], "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Unrecognized square-wrap Print conditions")
    report = raw.decode()
    row = f"| `{stem}` | `{doc['source_sha256']}` | `{doc['pdf_sha256']}` |"
    if report.count(row) != 1 or "한컴 2020 Print PDF" not in report:
        raise ValueError("Square-wrap Print archive does not bind the input and PDF")
    if source != checked_asset(read, SQUARE_WRAP_REVIEW, doc["input"], doc["source_sha256"]):
        raise ValueError("Square-wrap review used different input bytes")
    verify_content(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Square-wrap saved layout differs")


def verify_nested_boundary_print(doc, raw, source, read):
    """Check the three author-attested repeat Prints against the fixed source bytes."""
    stem = PurePosixPath(doc["input"]).stem
    pdf = f"pdf/issue7419/{stem}-print-2024.pdf"
    mode = MODES["2024"][1]
    if (not nested_boundary_print_report(doc["reference_evidence"], doc["input"])
            or doc["pdf"] != pdf or doc["pages"] != NESTED_BOUNDARY_PAGES[stem]
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"], doc["compat"])
            != ("2024", "13.0.0.3901", mode, "not recorded", "2024")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized nested-boundary Print conditions")

    note = " ".join(raw.decode().split())
    source_line = f"| {stem}.hwpx | {doc['job_id']} | {doc['pages']} / {doc['pdf_bytes']:,} |"
    pdf_line = f"| [{stem}-print-2024.pdf](../../{pdf}) | `{doc['pdf_sha256']}` |"
    if (note.count(source_line) != 1 or note.count(pdf_line) != 1
            or "세 job 모두 succeeded/download success" not in note
            or "`hancom_version=13.0.0.3901`, `worker_bits=32`, `backend=hwp-managed-direct-dll-host`" not in note
            or f"`pdf_print_method=0`, `pdf_output_mode={mode}`" not in note):
        raise ValueError("Nested-boundary archive does not attest the original Print")
    previous = json.loads(read(doc["reference_revision"], NESTED_BOUNDARY_INPUTS))
    for path, digest in ((doc["input"], doc["source_sha256"]), (doc["pdf"], doc["pdf_sha256"])):
        rows = [row for row in previous["files"] if row["path"] == path]
        if len(rows) != 1 or rows[0]["matchesExecutedBytes"] is not True or rows[0]["sha256"] != digest:
            raise ValueError("Nested-boundary execution file differs from the archived hash")
    verify_content(source)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Nested-boundary saved layout differs")


def verify_title_page_print(doc, raw, source, read):
    """Bind the four public title-page controls to their own method-0 Print receipts."""
    stem = PurePosixPath(doc["input"]).stem
    mode = "frame_print_to_pdf_ex_one_up"
    build = "13.0.0.3901"
    if (not title_page_print_report(doc["reference_evidence"], doc["input"])
            or doc["pdf"] != f"pdf/title_page_start/maintainer/{stem}-2024.pdf"
            or doc["pages"] != TITLE_PAGE_CONTROLS[stem] or doc["hancom"] != "2024"
            or doc["hancom_version"] != build or doc["print_mode"] != mode
            or doc["input_preprocess"] != "scripts_disabled" or type(doc["print_method"]) is not int
            or doc["print_method"] != 0 or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized title-page Print conditions")

    records = json.loads(raw)["hancom_outputs"]
    originals = [row for row in records if row["path"] == doc["input"]]
    outputs = [row for row in records if row["path"] == doc["pdf"]]
    if len(originals) != 1 or len(outputs) != 1:
        raise ValueError("Expected one original snapshot and one PDF in the title-page archive")
    original, output = originals[0], outputs[0]
    saved, printed = original["job"], output["job"]
    if (original["sha256"] != doc["source_sha256"] or output["sha256"] != doc["pdf_sha256"]
            or saved.get("target", saved.get("format")) != "hwp" or saved.get("status") != "success"
            or not JOB.fullmatch(saved["job_id"]) or saved["job_id"] == doc["job_id"]):
        raise ValueError("Title-page original and PDF must be bound to separate successful jobs")
    expected = {"job_id": doc["job_id"], "input_filename": f"{stem}.hwp", "target": "pdf",
                "mime_type": "application/pdf", "engine": "2024", "hancom_version": build,
                "pdf_print_method": 0, "pdf_output_mode": mode, "input_preprocess": "scripts_disabled",
                "sha256": doc["pdf_sha256"], "pdf_page_count": doc["pages"], "size": doc["pdf_bytes"],
                "status": "success"}
    if (any(printed.get(key) != value for key, value in expected.items())
            or type(printed["pdf_print_method"]) is not int or printed["font_scope"].get("status") != "verified"):
        raise ValueError("Title-page terminal Print receipt differs")

    revision = doc["reference_revision"]
    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    # Hancom 2024 stores an empty UTF-16 path followed by a DWORD marker of one.
    blank["DocOptions/_LinkDoc"] = bytes(520) + b"\x01\x00\x00\x00"
    verify_self_contained_hwp(source, blank)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Title-page saved layout differs")


HATCH_REVIEW_RECEIPTS = "mydocs/pr/assets/arcsolver_seo_rii_20261207/claims/input-receipts.json"
HATCH_REVIEW_REPORT = "mydocs/pr/archives/pr_9964_review.md"
HATCH_REVIEW_MODE = "desktop Hancom PDF Print, A4"
HATCH_REVIEW_INPUTS = {"samples/issue8978/fill-patterns-0-6.hwp": "hatch-hwp",
                       "samples/issue8978/fill-patterns-0-6.hancom2024.hwpx": "hatch-hwpx"}


def hatch_review_print_report(report, source):
    return report == HATCH_REVIEW_RECEIPTS and source in HATCH_REVIEW_INPUTS


def verify_hatch_review_print(doc, raw, read):
    source_path, revision = doc["input"], doc["reference_revision"]
    if (source_path not in HATCH_REVIEW_INPUTS or doc.get("job_id") is not None
            or doc.get("print_note") != HATCH_REVIEW_REPORT
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["pages"]) != (
                    "2024", "13.0.0.4225", HATCH_REVIEW_MODE, "not recorded", "not recorded", 1)):
        raise ValueError("Conditions differ from the reviewed hatch desktop Print")
    receipt, = [row for row in json.loads(raw) if row.get("key") == HATCH_REVIEW_INPUTS[source_path]]
    if (receipt["pr"], receipt["hwp"], receipt["pdf"], receipt["Creator"], receipt["Producer"],
            receipt["Pages"], receipt["Page size"]) != (
            9964, {"path": source_path, "sha256": doc["source_sha256"]},
            {"path": doc["pdf"], "sha256": doc["pdf_sha256"]}, "Hwp 2024 13.0.0.4225",
            "Hancom PDF 1.3.0.550", "1", "595 x 841 pts (A4)"):
        raise ValueError("The hatch review identifies a different original or desktop PDF")
    report = checked_asset(read, revision, HATCH_REVIEW_REPORT, doc["print_note_sha256"])
    if b"13.0.0.4225" not in report or b"Hancom PDF 1.3.0.550 Print" not in report:
        raise ValueError("The hatch review does not attest the recorded Print build")
    source = checked_asset(read, revision, source_path, doc["source_sha256"])
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The hatch sample has a different saved layout")
    if source_path.endswith(".hwpx"):
        verify_path_independent_hwpx(source)
    else:
        blanks = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
                  for stream, filename in BLANK_STREAMS.items()}
        verify_self_contained_hwp(source, blanks)
    data = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    import pypdfium2

    with pypdfium2.PdfDocument(data) as pdf:
        if (len(pdf) != 1 or len(data) != doc["pdf_bytes"]
                or tuple(round(value) for value in pdf[0].get_size()) != (595, 841)
                or pdf.get_metadata_value("Creator") != receipt["Creator"]
                or pdf.get_metadata_value("Producer") != receipt["Producer"]):
            raise ValueError("The hatch PDF differs from its one-page desktop Print receipt")


LINE_SEG_MARKER_RECEIPTS = "mydocs/working/assets/review_integration_20261026/hancom_print_inputs.json"
LINE_SEG_PRINTED_REVISION = "4a988974738f4e4ea747d0273fb994688ea4da51"
LINE_SEG_MARKER_PATHS = {
    "samples/issue8168/multiline_tac_picture_para_topandbottom_offset_above.hwp",
    "samples/issue8168/multiline_tac_picture_para_topandbottom_offset_below.hwp",
    "samples/issue8168/tac_picture_with_page_relative_topandbottom_textbox.hwp",
}


def line_seg_marker_print_report(report, source):
    return report == LINE_SEG_MARKER_RECEIPTS and source in LINE_SEG_MARKER_PATHS


def verify_line_seg_marker_print(doc, raw, read):
    source, revision = doc["input"], doc["reference_revision"]
    mode = MODES["2020"][1]
    if (not line_seg_marker_print_report(doc["reference_evidence"], source)
            or doc["printed_source_revision"] != LINE_SEG_PRINTED_REVISION
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                doc["compat"], doc["pages"]) != ("2020", "11.0.0.9136", mode, "scripts_disabled", "2022", 1)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Unexpected historical Print conditions for a rhwp line-segment marker")
    row, = [entry for entry in json.loads(raw)["outputs"] if entry["input"] == source]
    result = row["result"]
    if (type(result["pdf_print_method"]) is not int
            or (row["input_sha256"], row["pdf"], row["pdf_sha256"], row["job_id"], row["bytes"]) != (
            doc["printed_source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["job_id"], doc["pdf_bytes"])
            or (result["job_id"], result["status"], result["format"], result["engine"], result["hancom_version"],
                result["pdf_print_method"], result["pdf_output_mode"], result["input_preprocess"],
                result["pdf_page_count"], result["bytes"]) != (
                    doc["job_id"], "success", "pdf", "2020", "11.0.0.9136", 0, mode,
                    "scripts_disabled", 1, doc["pdf_bytes"])):
        raise ValueError("Historical Print receipt does not match the submitted predecessor and PDF")
    printed = checked_asset(read, doc["printed_source_revision"], source, doc["printed_source_sha256"])
    fixed = checked_asset(read, revision, source, doc["source_sha256"])
    if layout_source(fixed, doc) != doc["compat"]:
        raise ValueError("Saved layout differs from the measured frozen input")

    import olefile
    import pypdfium2

    # The private rhwp stream attests to an unchanged BodyText section. Hancom's streams must be identical.
    def streams(data):
        with olefile.OleFileIO(BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT) as compound:
            return {"/".join(parts): compound.openstream(parts).read() for parts in compound.listdir()}

    old, current = streams(printed), streams(fixed)
    marker = current.pop("RhwpLineSegTags", b"")
    if (current != old or len(marker) != 40 or marker[:8] != b"RHWPLT01"
            or sha256(marker).hexdigest() != doc["marker_sha256"]):
        raise ValueError("The fixed HWP differs from the printed input beyond the rhwp marker")
    verify_factory_hwp(doc, fixed, read)
    bodies = {sha256(zlib.decompress(data, -15)).digest() for name, data in old.items() if name.startswith("BodyText/")}
    if marker[8:] not in bodies:
        raise ValueError("The rhwp marker does not identify a preserved BodyText section")
    pdf = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    with pypdfium2.PdfDocument(pdf) as document:
        if (len(pdf), len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                doc["pdf_bytes"], 1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The historical Hancom PDF differs from its recorded one-page output")


NEWSLETTER_PRINT_RECEIPTS = "mydocs/working/assets/review_integration_20261026/validation/safety-reference-prints.json"
NEWSLETTER_PRINT_SOURCE = "samples/issue6712/중국어_2026년 8호 가정통신문_여름철 영유아 감염병 예방.hwp"
NEWSLETTER_PRINT_SOURCE_SHA = "34a5964fa791ae662052cba8482efae682f13b45a0c0cd6ce633425566a2d5a9"
NEWSLETTER_PRINT_JOB = "bad19d94-ee0a-4b09-a1bf-f528714ec5af"
NEWSLETTER_UNUSED_IMAGES = {"BinData/BIN0001.JPG", "BinData/BIN0002.BMP", "BinData/BIN0003.PNG"}


def newsletter_image_print_report(report, source):
    return report == NEWSLETTER_PRINT_RECEIPTS and source == NEWSLETTER_PRINT_SOURCE


def verify_newsletter_image_print(doc, raw, read):
    source, revision = doc["input"], doc["reference_revision"]
    mode = "frame_print_to_pdf_ex_one_up"
    if (not newsletter_image_print_report(doc["reference_evidence"], source)
            or (doc["source_sha256"], doc["job_id"], doc["pages"], doc["hancom"], doc["hancom_version"],
                doc["print_mode"], doc["input_preprocess"]) != (NEWSLETTER_PRINT_SOURCE_SHA, NEWSLETTER_PRINT_JOB,
                2, "2024", "13.0.0.3901", mode, "scripts_disabled")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("Historical newsletter Print conditions differ")
    row, = [entry for entry in json.loads(raw) if entry["input"] == source]
    result = row["actual_print_result"]
    font_scope = result["font_scope"]
    if (row["input_matches_committed_blob"] is not True
            or (row["input_sha256"], row["pdf"], row["pdf_sha256"], row["pdf_bytes"], row["job_id"]) != (
                doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["pdf_bytes"], doc["job_id"])
            or type(result["pdf_print_method"]) is not int
            or (result["job_id"], result["status"], result["engine"], result["hancom_version"], result["bytes"],
                result["pdf_page_count"], result["pdf_print_method"], result["pdf_output_mode"], result["input_preprocess"],
                font_scope["status"], font_scope["registered_font_count"], font_scope["failed_font_count"]) != (
                doc["job_id"], "success", "2024", "13.0.0.3901", doc["pdf_bytes"], 2, 0, mode,
                "scripts_disabled", "verified", 2, 0)):
        raise ValueError("The newsletter receipt differs from the exact original or PDF")
    data = checked_asset(read, revision, source, doc["source_sha256"])
    if layout_source(data, doc) != doc["compat"]:
        raise ValueError("The newsletter layout generation differs")
    blanks = {name: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
              for name, filename in BLANK_STREAMS.items()}
    blanks["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(data, blanks, unused_images=NEWSLETTER_UNUSED_IMAGES)


NESTED_SOURCE_FOLDER = "mydocs/pr/assets/issue_7833_nested_source"
NESTED_SOURCE_REPORT = f"{NESTED_SOURCE_FOLDER}/README.md"
NESTED_SOURCE_HWP = f"{NESTED_SOURCE_FOLDER}/inputs/original.hwp"


def nested_source_print_report(report, source):
    return (report, source) == (NESTED_SOURCE_REPORT, NESTED_SOURCE_HWP)


def verify_nested_source_print(doc, raw, source, read):
    conditions = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"],
                  doc["pages"], doc["compat"], doc["pdf"])
    if (conditions != ("2020", "11.0.0.9136", MODES["2020"][1], "not recorded", 1, "2022",
                       f"{NESTED_SOURCE_FOLDER}/pdf/hwp/original-2020.pdf")
            or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unexpected #7833 HWP Print conditions")
    report = raw.decode()
    original_row = f"| [HWP](inputs/original.hwp) | `{doc['source_sha256']}` | `{doc['pdf_sha256']}` |"
    attestation = (
        original_row,
        "아래 HWP/HWPX 원본은 모두 변경 없이 독립 Print와 비교했다. 양쪽 1쪽이며 쪽수 차이도 없다.",
        "MCP의 명시적 engine2020, 실제 한컴 `11.0.0.9136`, PrintMethod0·1-up 출력을 기준으로 했다.",
        f"HWP job은 `{doc['job_id']}`다.",
        "[HWP 기준](pdf/hwp/original-2020.pdf)",
    )
    if any(report.count(part) != 1 for part in attestation):
        raise ValueError("The #7833 report does not name this original, PDF and job")
    verify_factory_hwp(doc, source, read)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The #7833 HWP saved layout differs")


ORIGINAL_ITALIC_REPORT = "mydocs/pr/assets/issue5874_synthetic_italic_20261025/evidence.json"
ORIGINAL_ITALIC_INPUT = "samples/issue5874/italic-repro.hwpx"
FORM_DEFAULTS_REPORT = "mydocs/pr/assets/semanticist21_final_20261026/provenance.json"
FORM_DEFAULTS_INPUT = "tests/fixtures/pr8096_form_defaults/form-only-defaults-hwp.hwp"
SPACING_LADDER_REPORT = "mydocs/report/7874-omitted-spacing-after-v2/README.md"
SPACING_LADDER_INPUT = "samples/issue7874/omitted-spacing-after.hwpx"
SPACING_LADDER_PDF = "pdf/issue7874/omitted-spacing-after-2024.pdf"
WRAPPING_PRINT_REPORT = "mydocs/pr/assets/planet6897_integration_final/README.md"
WRAPPING_PRINT_REVIEW = "mydocs/pr/archives/pr_8405_review.md"
WRAPPING_PRINT_INPUT = re.compile(r"samples/issue8399/([ADEP])\.(hwpx?)")


def original_italic_print_report(report, source):
    return (report, source) == (ORIGINAL_ITALIC_REPORT, ORIGINAL_ITALIC_INPUT)


def form_defaults_print_report(report, source):
    return (report, source) == (FORM_DEFAULTS_REPORT, FORM_DEFAULTS_INPUT)


def spacing_ladder_print_report(report, source):
    return (report, source) == (SPACING_LADDER_REPORT, SPACING_LADDER_INPUT)


def wrapping_print_report(report, source):
    return report == WRAPPING_PRINT_REPORT and WRAPPING_PRINT_INPUT.fullmatch(source) is not None


R38_DESKTOP_PRINT_REPORTS = "mydocs/pr/assets/planet6897_20261106/final-r38/primary/native"
OPERATOR_DESKTOP_PRINT_REPORT = "mydocs/pr/assets/planet6897_20261116/claim-input-audit.json"
ANNOTATED_DESKTOP_REPORT = "mydocs/pr/assets/planet6897_integration_20261114/claim-validation.json"
ANNOTATED_DESKTOP_REVIEW = "mydocs/pr/assets/planet6897_integration_20261114/README.md"
SAEMANGEUM_PRINT_INPUT = "samples/issue8737/156667654_saemangeum_press_release.hwpx"
SAEMANGEUM_PRINT_REPORT = "mydocs/pr/assets/planet6897_remaining39_20261111/inputs-committed.json"
SAEMANGEUM_PRINT_PDF = "pdf/issue8737/156667654_saemangeum_press_release-2024.pdf"
SAEMANGEUM_PRINT_PR = 8740
OPERATOR_HWPX_WITH_STOCK_SCRIPTS = "samples/issue9073/veterans_summer_support_press_release.hwpx"
PAIRED_REVIEW_DESKTOP_PRINTS = {f"mydocs/pr/archives/pr_{pr}_review.md" for pr in (8932, 8936, 8938, 8959, 8974, 8987, 9004)}
ATTESTED_DESKTOP_PRINTS = {
    SAEMANGEUM_PRINT_INPUT: (SAEMANGEUM_PRINT_REPORT, SAEMANGEUM_PRINT_PDF, 2),
    "samples/hwpx/issue_1133.hwpx": (
        "mydocs/pr/archives/semanticist21_20261008_integrated_review.md", "pdf/hwpx/issue_1133.pdf", 3),
    "samples/issue8596/certificate_table.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/certificate/README.md", "pdf/issue8596_certificate_table-2020.pdf", 9),
    "samples/issue8596/idol_goods_trimmed.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/idol-counterexample/README.md", "pdf/issue8596_idol_goods_trimmed-2020.pdf", 2),
    "samples/issue8606/delegation_trimmed.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/delegation-trimmed/README.md", "pdf/issue8606_delegation_trimmed-2020.pdf", 6),
    "samples/issue8620/summary_tail_trimmed.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/summary-tail/README.md", "pdf/issue8620_summary_tail_trimmed-2020.pdf", 3),
    "samples/issue8641/table_after_tall_prefix_line_trimmed.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/tall-prefix/README.md", "pdf/issue8641_table_after_tall_prefix_line_trimmed-2020.pdf", 1),
    "samples/issue8653/tac_companion_box_on_owner_baseline.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/companion-baseline/README.md",
        "pdf/issue8653_tac_companion_box_on_owner_baseline-2020.pdf", 1),
    "samples/issue8931/36341965-cell-square-picture-tac-title.hwpx": (
        "mydocs/pr/archives/pr_8932_review.md", "pdf/issue8931/36341965-cell-square-picture-tac-title-2020.pdf", 8),
    "samples/issue8960/36439173-empty-tac-line-baseline.hwpx": (
        "mydocs/pr/archives/pr_8972_review.md", "pdf/issue8960/36439173-empty-tac-line-baseline-2020.pdf", 2),
    "samples/issue9087/hft-sinmyeong_sunmyeongjo-probe.hwpx": (
        "samples/issue9087/README.md", "pdf/issue9087/hft-sinmyeong_sunmyeongjo-probe-2022.pdf", 4),
    "samples/issue9087/hft-sinmyeong_sunmyeongjo-bold-probe.hwpx": (
        "samples/issue9087/README.md", "pdf/issue9087/hft-sinmyeong_sunmyeongjo-bold-probe-2022.pdf", 4),
    "samples/issue8641/field_table_after_page_box.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/field-page-box/README.md", "pdf/issue8641_field_table_after_page_box-2020.pdf", 1, 1),
    "samples/issue8641/inspection_request_stamp_a.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/stamp-a/README.md", "pdf/issue8641/inspection_request_stamp_a-2020.pdf", 1, 1),
    "samples/issue8641/inspection_request_stamp_b.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/stamp-b/README.md", "pdf/issue8641/inspection_request_stamp_b-2020.pdf", 1, 1),
    "samples/issue8648/sender_box_page_overlay_stamp.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/sender-overlay/README.md", "pdf/issue8648_sender_box_page_overlay_stamp-2020.pdf", 1, 1),
    "samples/issue8679/stored_band_crossing_line.hwpx": (
        f"{R38_DESKTOP_PRINT_REPORTS}/stored-band/README.md", "pdf/issue8679_stored_band_crossing_line-2020.pdf", 2, 1),
    "samples/issue8935/36454139-reflowed-cell-row-growth.hwpx": (
        "mydocs/pr/archives/pr_8936_review.md", "pdf/issue8935/36454139-reflowed-cell-row-growth-2020.pdf", 2, 1),
    "samples/issue8968/stored_rows_reflowed_cell.hwpx": (
        "mydocs/pr/archives/pr_8974_review.md", "pdf/issue8968/stored_rows_reflowed_cell-2020.pdf", 1, 1),
    "samples/issue8971/36400701-picture-cell-empty-line.hwpx": (
        "mydocs/pr/archives/pr_8987_review.md", "pdf/issue8971/36400701-picture-cell-empty-line-2020.pdf", 6, 1),
    "samples/issue9060/86036-rowbreak-first-line-fragment.hwpx": (
        "mydocs/pr/archives/pr_9075_review.md", "pdf/issue9060/86036-rowbreak-first-line-fragment-2020.pdf", 14, 31),
    "samples/task2279/36358528_gyeoljae.hwpx": (
        "mydocs/pr/archives/pr_9004_review.md", "pdf/issue8995/36358528_gyeoljae-2020.pdf", 1, 1),
    "samples/issue9073/proficiency_test_result_form.hwpx": (
        OPERATOR_DESKTOP_PRINT_REPORT, "pdf/issue9073/proficiency_test_result_form-print-2022.pdf", 1),
    OPERATOR_HWPX_WITH_STOCK_SCRIPTS: (
        OPERATOR_DESKTOP_PRINT_REPORT, "pdf/issue9073/veterans_summer_support_press_release-print-2022.pdf", 2),
    "samples/issue9079/black_stork_restoration_press_release.hwpx": (
        OPERATOR_DESKTOP_PRINT_REPORT, "pdf/issue9079/black_stork_restoration_press_release-print-2022.pdf", 6),
    "samples/issue9026/press_release_repeated_hidden_end.hwpx": (
        ANNOTATED_DESKTOP_REPORT, "pdf/issue9026/press_release_repeated_hidden_end-print-2022.pdf", 5, 2),
    "samples/issue9026/press_release_orphan_hidden_end.hwpx": (
        ANNOTATED_DESKTOP_REPORT, "pdf/issue9026/press_release_orphan_hidden_end-hwpx-2020.pdf", 8, 6),
    "samples/issue8934/square_host_lane_tail.hwp": (
        "mydocs/pr/archives/pr_8938_review.md", "pdf/issue8934/square_host_lane_tail-2020.pdf", 1),
    "samples/issue8939/attach_form_reset.hwp": (
        "mydocs/pr/archives/pr_8959_review.md", "pdf/issue8939/attach_form_reset-2020.pdf", 2),
}


def attested_desktop_print_report(report, source):
    archived = ATTESTED_DESKTOP_PRINTS.get(source)
    return archived is not None and report == archived[0]


def attest_desktop_print_row(report, path, reference, source_sha, pdf_sha, note):
    if (report, path) == (SAEMANGEUM_PRINT_REPORT, SAEMANGEUM_PRINT_INPUT):
        # The original PR identifies the operator's Print. The reviewed Git inventory
        # binds both of that PR's files to the public bytes.
        rows = [row for row in json.loads(note)["records"] if row["key"] == "pr8740-156667654_saemangeum_press_release"]
        if not all(row["prs"] == [SAEMANGEUM_PRINT_PR] and row["status"] == "verified" and row["committed"] is True
                   for row in rows):
            return False
        return sorted((row["kind"], row["path"], row["sha256"]) for row in rows) == [
            ("hwp", path, source_sha), ("pdf", reference, pdf_sha),
        ]
    lines = note.splitlines()
    source_name = PurePosixPath(path).name
    pdf_name = PurePosixPath(reference).name
    if report.startswith(R38_DESKTOP_PRINT_REPORTS + "/"):
        return (f"- 입력 SHA-256: `{source_sha}`" in lines and f"- Print SHA-256: `{pdf_sha}`" in lines
                and sum(line.startswith("- 입력: ") for line in lines) == 1
                and sum(line.startswith("- 독립 Print: ") for line in lines) == 1
                and any(line.startswith(f"- 입력: [{source_name}](") for line in lines)
                and any(line.startswith(f"- 독립 Print: [{pdf_name}](") for line in lines)
                and "96 DPI, Print profile" in note)
    if report == "samples/issue9087/README.md":
        row = f"| {source_name} | `{source_sha}` | ../../{reference} | `{pdf_sha}` |"
        return lines.count(row) == 1 and "한컴오피스 2022(12.0.0.4547) Print → Hancom PDF" in note
    if report == "mydocs/pr/archives/semanticist21_20261008_integrated_review.md":
        return any(f"{path}({source_sha})" in line and f"{reference}({pdf_sha})" in line
                   and "독립3쪽 Print" in line for line in lines)
    if report in PAIRED_REVIEW_DESKTOP_PRINTS:
        parts = (line.partition(f"PDF [{pdf_name}](") for line in lines)
        return (any(split and f"[{source_name}](" in original and f"SHA-256 `{source_sha}`" in original
                    and f"SHA-256 `{pdf_sha}`" in pdf for original, split, pdf in parts)
                and "기존의 유효한 데스크톱 한컴 Print를 재사용했으며" in note)
    if report == "mydocs/pr/archives/pr_9075_review.md":
        block = "\n".join((f"| 실제 입력 | `{path}` |", f"| 입력 SHA-256 | `{source_sha}` |",
                           f"| 독립 Print | `{reference}`, 14쪽 |", f"| PDF SHA-256 | `{pdf_sha}` |"))
        return note.count(block) == 1
    if report == OPERATOR_DESKTOP_PRINT_REPORT:
        value = json.loads(note)
        operation = "원 PR에 명시된 한컴 2022 12.0.0.4547 Print·Hancom PDF 1.3.0.547 첨부본 재사용."
        rows = [row for row in value["cases"] if row["input"] == path]
        return (value["pdf_reuse"].startswith(operation) and len(rows) == 1
                and (rows[0]["pdf"], rows[0]["input_sha256"], rows[0]["pdf_sha256"]) == (reference, source_sha, pdf_sha))
    if report == ANNOTATED_DESKTOP_REPORT:
        facts = [(row["inputs"]["input"]["sha256"], row["inputs"]["pdf"]["path"], row["inputs"]["pdf"]["sha256"])
                 for row in json.loads(note) if row["inputs"]["input"]["path"] == path]
        return facts == [(source_sha, reference, pdf_sha)]
    return (report == "mydocs/pr/archives/pr_8972_review.md"
            and any(line.startswith(f"- 원본: [{source_name}](") and f"SHA-256 `{source_sha}`" in line for line in lines)
            and any(line.startswith(f"- 독립 Print: [{pdf_name}](") and f"SHA-256 `{pdf_sha}`" in line for line in lines)
            and "원 PR의 데스크톱 **인쇄(Print)** 근거를 재사용했다." in note)


def verify_attested_desktop_print(doc, raw, read):
    import pypdfium2

    path, revision = doc["input"], doc["reference_revision"]
    report, reference, pages, *local_fields = ATTESTED_DESKTOP_PRINTS[path]
    year, version, producer, compat = "2022", "12.0.0.4547", "Hancom PDF 1.3.0.547", "2022"
    if path == "samples/hwpx/issue_1133.hwpx":
        year, version, producer = "2020", "11.0.0.9083", "Hancom PDF 1.3.0.550"
    elif path == SAEMANGEUM_PRINT_INPUT:
        year, version, compat = "2024", "13.0.0.564", "2024"
    fields = ("reference_evidence", "pdf", "pages", "hancom", "hancom_version", "compat",
              "print_mode", "print_method", "input_preprocess")
    expected = (report, reference, pages, year, version, compat, "not recorded", "not recorded", "not recorded")
    if tuple(doc[name] for name in fields) != expected or doc.get("job_id") is not None:
        raise ValueError("Attested desktop Print conditions differ")
    source_sha, pdf_sha = doc["source_sha256"], doc["pdf_sha256"]
    annotations = None
    if path in ARCHIVED_ANNOTATION_TYPES:
        review = read(revision, ANNOTATED_DESKTOP_REVIEW).decode()
        if ("title-mark·repeated·orphan는 실제 PDF Creator 기준 한컴2022 `12.0.0.4547` Print다." not in review
                or "유효한 기존 독립 Print를 재사용했다." not in review):
            raise ValueError("The pinned review does not identify the independent annotated Print")
        annotations = ArchivedAnnotations(path)
    if not attest_desktop_print_row(report, path, reference, source_sha, pdf_sha, raw.decode()):
        raise ValueError("The pinned operator record does not bind the source and independent Print")
    source = checked_asset(read, revision, path, source_sha)
    hwp_links = None
    if path in HWP_DECLARATION_PRINTS:
        hwp_links = verify_declaration_hwp(source, path, revision, read)
    else:
        verify_path_independent_hwpx(source, local_field_count=local_fields[0] if local_fields else 0,
                                     known_script_hashes=PAGE_IMAGE_SCRIPTS if path == OPERATOR_HWPX_WITH_STOCK_SCRIPTS else None,
                                     validate_contextual_start=annotations.check_field_start if annotations else None)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The original HWPX uses a different saved layout generation")
    pdf = checked_asset(read, revision, reference, pdf_sha)
    with pypdfium2.PdfDocument(pdf) as document:
        if (len(pdf), len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                doc["pdf_bytes"], pages, f"Hwp {year} {version}", producer):
            raise ValueError("The attested desktop Print product, byte count or page count differs")
        if annotations:
            annotations.verify_pdf_annotations(document)
        if hwp_links is not None:
            verify_declaration_pdf(document, hwp_links)


def verify_italic_print(doc, raw, source):
    proof = json.loads(raw)
    conditions = proof["print_contract"]
    if (proof["input"], proof["pdf"], proof["input_sha256"], proof["pdf_sha256"]) != (
            doc["input"], doc["pdf"], doc["source_sha256"], doc["pdf_sha256"]):
        raise ValueError("The #5874 original or independent Print differs from the archive")
    if (conditions["engine"], conditions["build"], conditions["preprocess"], conditions["pages"],
        type(conditions["method"]), conditions["method"]) != (
            "2020", "11.0.0.9136", "none", 1, int, 0):
        raise ValueError("The #5874 archived Print conditions differ")
    if (doc["pdf"] != "pdf/issue5874/italic-repro-hancom2020-print.pdf" or doc.get("job_id") is not None
            or (doc["hancom"], doc["hancom_version"], doc["input_preprocess"], doc["print_mode"], doc["compat"], doc["pages"])
            != ("2020", "11.0.0.9136", "none", "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or doc["print_method"] != 0):
        raise ValueError("The #5874 registered Print conditions differ")
    runs = proof["qualification"]
    if len(runs) != 2 or {item["backend"] for item in runs} != {"native", "wasm"}:
        raise ValueError("The archived comparison lane does not cover both backends")
    for item in runs:
        command = item["command"]
        if (command[command.index("--compat") + 1], command[command.index("--dpi") + 1], item["pages"]) != ("2022", "96", 1):
            raise ValueError("The original #5874 comparison layout differs")
    verify_path_independent_hwpx(source)


def verify_form_defaults_print(doc, raw, source, read):
    proof = json.loads(raw)
    entry, = [row for row in proof["records"] if row["input"] == doc["input"]]
    attempt, = [row for row in proof["source_contract_print_provenance"] if row["key"] == entry["key"]]
    printed = attempt["print"]
    if (entry["pdf"], entry["input_sha256"], entry["pdf_sha256"], entry["whole_pages"], attempt["input_sha256"],
        attempt["pdf_sha256"], attempt["job_id"]) != (
            doc["pdf"], doc["source_sha256"], doc["pdf_sha256"], 1, doc["source_sha256"], doc["pdf_sha256"], doc["job_id"]):
        raise ValueError("The #8096 original Form HWP does not match its terminal Print")
    expected = ("2020", "11.0.0.9136", "scripts_disabled", MODES["2020"][1], 1)
    if (doc["pdf"] != "pdf/semanticist21_source_contracts_20261026/form-only-defaults-hwp-2020.pdf"
            or not JOB.fullmatch(doc["job_id"]) or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or (doc["hancom"], doc["hancom_version"], doc["input_preprocess"], doc["print_mode"], doc["pages"]) != expected
            or (printed["engine"], printed["hancom_version"], printed["input_preprocess"], printed["pdf_output_mode"],
                printed["pdf_page_count"]) != expected
            or (printed["input_format"], printed["format"], type(printed["pdf_print_method"]), printed["pdf_print_method"])
            != ("hwp", "pdf", int, 0)
            or doc["compat"] != layout_source(source, doc)):
        raise ValueError("The #8096 original Form Print conditions differ")
    verify_factory_hwp(doc, source, read)


def verify_spacing_ladder_print(doc, raw, source):
    conditions = tuple(doc[key] for key in ("hancom", "hancom_version", "print_mode", "print_method",
                                            "input_preprocess", "compat", "pages"))
    if (doc["pdf"] != SPACING_LADDER_PDF or doc.get("job_id") is not None
            or conditions != ("2024", "13.0.0.564", "not recorded", "not recorded", "not recorded", "2024", 2)):
        raise ValueError("The #7874 original Print conditions differ")
    note = raw.decode()
    input_binding = f"`{doc['input']}` (SHA-256 `{doc['source_sha256']}`)"
    print_binding = f"`{doc['pdf']}` (한/글 2024 Print, 2쪽, SHA-256 `{doc['pdf_sha256']}`)"
    if any(fragment not in note for fragment in (input_binding, print_binding, "96dpi, `--compat 2024`",
                                                  "head Native | 2/2", "head fresh WASM | 2/2")):
        raise ValueError("The #7874 report does not bind the original Print and comparison lane")
    verify_path_independent_hwpx(source)


def verify_wrapping_print(doc, raw, source, read):
    variant, suffix = WRAPPING_PRINT_INPUT.fullmatch(doc["input"]).groups()
    conditions = tuple(doc[key] for key in ("hancom", "hancom_version", "print_mode", "print_method",
                                            "input_preprocess", "compat", "pages"))
    if (doc["pdf"] != f"pdf/issue8399/{variant}-{suffix}-2024.pdf" or doc.get("job_id") is not None
            or conditions != ("2024", "13.0.0.564", "not recorded", "not recorded", "not recorded", "2024", 1)):
        raise ValueError("The #8399 original Print conditions differ")
    note = raw.decode()
    row = f"| `{doc['input']}` | `{doc['source_sha256']}` | `{doc['pdf']}` | `{doc['pdf_sha256']}` |"
    review = read(doc["reference_revision"], WRAPPING_PRINT_REVIEW).decode()
    if (note.splitlines().count(row) != 1 or "96 DPI, Print 프로필" not in note
            or "나머지는 2024 호환 모드다." not in note
            or "각 입력의 독립 한컴 Print PDF와 전체 페이지를 대조했다." not in note
            or "A·D·E·P의 HWP/HWPX와 각각의 독립 한컴 2024 Print를 대조했다." not in review):
        raise ValueError("The #8399 reports do not bind the frozen original and independent Print")
    if suffix == "hwpx":
        verify_path_independent_hwpx(source)
    else:
        verify_factory_hwp(doc, source, read)


def verify_archived_table_job(doc, raw, read):
    import pypdfium2

    revision = doc["reference_revision"]
    report = doc["reference_evidence"]
    if archived_reviewed_image_original_prints.matches(report, doc["input"]):
        return archived_reviewed_image_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if (report, doc["input"]) == (archived_coanchored_hwp.REPORT, archived_coanchored_hwp.INPUT):
        return verify_coanchored_hwp_print(doc, raw, read)
    if archived_next10_edited_hwp.matches(report, doc["input"]):
        return archived_next10_edited_hwp.verify_print(doc, raw, read)
    if archived_next10_hwp.matches(report, doc["input"]):
        return archived_next10_hwp.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_form_title_hwp.matches(report, doc["input"]):
        return archived_form_title_hwp.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_topology_hwp.matches(report, doc["input"]):
        return archived_topology_hwp.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7642_shapes.matches(report, doc["input"]):
        return archived_7642_shapes.verify_print(doc, raw, read)
    if archived_issue10041_original_prints.matches(report, doc["input"]):
        return archived_issue10041_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_december_terminal_prints.matches(report, doc["input"]):
        return archived_december_terminal_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_task2097_original_print.matches(report, doc["input"]):
        return archived_task2097_original_print.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7618_7998_original_prints.matches(report, doc["input"]):
        return archived_7618_7998_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7619_square_original_prints.matches(report, doc["input"]):
        return archived_7619_square_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_9081_microsoft_original_prints.matches(report, doc["input"]):
        return archived_9081_microsoft_original_prints.verify_print(doc, raw, read)
    if archived_8976_9064_9065_desktop_prints.matches(report, doc["input"]):
        return archived_8976_9064_9065_desktop_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8165_rebase_original_prints.matches(report, doc["input"]):
        return archived_8165_rebase_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8642_report838_original.matches(report, doc["input"]):
        return archived_8642_report838_original.verify_print(doc, raw, read)
    if archived_3307_outline_original.matches(report, doc["input"]):
        return archived_3307_outline_original.verify_print(doc, raw, read, verify_path_independent_hwpx, PAGE_IMAGE_SCRIPTS)
    if archived_7617_boundary_hwpx.matches(report, doc["input"]):
        return archived_7617_boundary_hwpx.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_hml_exambank_saved_prints.matches(report, doc["input"]):
        return archived_hml_exambank_saved_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7642_border_pattern_independent_prints.matches(report, doc["input"]):
        return archived_7642_border_pattern_independent_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_6029_icao_original_print.matches(report, doc["input"]):
        return archived_6029_icao_original_print.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8364_caption_original_prints.matches(report, doc["input"]):
        return archived_8364_caption_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7344_reviewed_original_prints.matches(report, doc["input"]):
        return archived_7344_reviewed_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8955_line_break_original_prints.matches(report, doc["input"]):
        return archived_8955_line_break_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7216_7232_9060_original_prints.matches(report, doc["input"]):
        return archived_7216_7232_9060_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7218_7234_8282_original_prints.matches(report, doc["input"]):
        return archived_7218_7234_8282_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_9167_footnote_prints.matches(report, doc["input"]):
        return archived_9167_footnote_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8658_9201_original_prints.matches(report, doc["input"]):
        return archived_8658_9201_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx, verify_factory_hwp)
    if archived_7727_edited_save_print.matches(report, doc["input"]):
        return archived_7727_edited_save_print.verify_print(doc, raw, read, verify_path_independent_hwpx, verify_factory_hwp)
    if archived_7611_masked_vpos_print.matches(report, doc["input"]):
        return archived_7611_masked_vpos_print.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_5734_6776_original_prints.matches(report, doc["input"]):
        return archived_5734_6776_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_7653_7655_6551_original_prints.matches(report, doc["input"]):
        return archived_7653_7655_6551_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8153_8438_7445_original_prints.matches(report, doc["input"]):
        return archived_8153_8438_7445_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_8136_7593_original_prints.matches(report, doc["input"]):
        return archived_8136_7593_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_issue7445_picture_original_prints.matches(report, doc["input"]):
        return archived_issue7445_picture_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_pr7468_original_prints.matches(report, doc["input"]):
        return archived_pr7468_original_prints.verify_print(doc, raw, read)
    if archived_rowbreak_desktop_print.matches(report, doc["input"]):
        return archived_rowbreak_desktop_print.verify_print(doc, raw, read)
    if archived_origin_marker_print.matches(report, doc["input"]):
        return archived_origin_marker_print.verify_print(doc, raw, read, verify_factory_hwp)
    if archived_october_method0_originals.matches(report, doc["input"]):
        return archived_october_method0_originals.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_november_page_layout_prints.matches(report, doc["input"]):
        return archived_november_page_layout_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_november_authored_table_prints.matches(report, doc["input"]):
        return archived_november_authored_table_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_equation_exam_original_prints.matches(report, doc["input"]):
        return archived_equation_exam_original_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_independent_layout_diagnostics.matches(report, doc["input"]):
        return archived_independent_layout_diagnostics.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_leading_tracking_print.matches(report, doc["input"]):
        return archived_leading_tracking_print.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_regression_2024_prints.matches(report, doc["input"]):
        return archived_regression_2024_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_preservation_control_prints.matches(report, doc["input"]):
        return archived_preservation_control_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_equation_saved_prints.matches(report, doc["input"]):
        return archived_equation_saved_prints.verify_print(doc, raw, read, CONTROL_7600_SCRIPTS[4])
    if archived_font_and_layout_controls.matches(report, doc["input"]):
        return archived_font_and_layout_controls.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_issue7620_cellbreak_prints.matches(report, doc["input"]):
        return archived_issue7620_cellbreak_prints.verify_print(doc, raw, read)
    if archived_pr7704_reflow_prints.matches(report, doc["input"]):
        return archived_pr7704_reflow_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_pr9071_margin_prints.matches(report, doc["input"]):
        return archived_pr9071_margin_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_october19_prints.matches(report, doc["input"]):
        return archived_october19_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_october08_prints.matches(report, doc["input"]):
        return archived_october08_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_october05_prints.matches(report, doc["input"]):
        return archived_october05_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_task1749_prints.matches(report, doc["input"]):
        return archived_task1749_prints.verify_print(doc, raw, read)
    if archived_integration_prints.matches(report, doc["input"]):
        return archived_integration_prints.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_worklife_original_print.matches(report, doc["input"]):
        return archived_worklife_original_print.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_legacy_chart_prints.matches(report, doc["input"]):
        return archived_legacy_chart_prints.verify_print(doc, raw, read)
    if archived_semanticist_20261015.matches(report, doc["input"]):
        return archived_semanticist_20261015.verify_print(doc, raw, read, verify_path_independent_hwpx)
    if archived_no_lineseg_hwp.matches(report, doc["input"]):
        return archived_no_lineseg_hwp.verify_print(doc, raw, read)
    if archived_number_shapes_hwp.matches(report, doc["input"]):
        return archived_number_shapes_hwp.verify_print(doc, raw, read)
    if archived_picture_controls.matches(report, doc["input"]):
        return archived_picture_controls.verify_print(doc, raw, read)
    if archived_page_border_hwp.matches(report, doc["input"]):
        return archived_page_border_hwp.verify_print(doc, raw, read)
    if archived_scattered_table_hwp.matches(report, doc["input"]):
        return archived_scattered_table_hwp.verify_print(doc, raw, read)
    if attested_desktop_print_report(report, doc["input"]):
        return verify_attested_desktop_print(doc, raw, read)
    if line_seg_marker_print_report(report, doc["input"]):
        return verify_line_seg_marker_print(doc, raw, read)
    if report == HATCH_REVIEW_RECEIPTS:
        return verify_hatch_review_print(doc, raw, read)
    if split_print_preprocess(report, doc["input"]) is not None:
        return verify_split_print(doc, raw, read)
    nested_source = nested_source_print_report(report, doc["input"])
    original_italic = original_italic_print_report(report, doc["input"])
    form_defaults = form_defaults_print_report(report, doc["input"])
    spacing_ladder = spacing_ladder_print_report(report, doc["input"])
    wrapping = wrapping_print_report(report, doc["input"])
    if report in RECOVERED_NOTES and not (transform_print_report(report, doc["input"])
                                          or nested_source or original_italic or form_defaults):
        return verify_recovered_print(doc, raw, read)
    if report == END_RUN_REPORT:
        if doc["print_note"] != END_RUN_NOTE:
            raise ValueError("Unrecognized end-run fixture note")
        verify_end_run_report(doc, raw, checked_asset(read, revision, END_RUN_NOTE, doc["print_note_sha256"]))
    elif report == NESTED_FRAME_REPORT and not giant_cell_print_report(report, doc["input"]):
        if doc["print_note"] != NESTED_FRAME_NOTE:
            raise ValueError("Unrecognized nested frame Print note")
        verify_original_nested_frame(doc, raw, checked_asset(read, revision, NESTED_FRAME_NOTE, doc["print_note_sha256"]))
    elif report == PI2_REPORT:
        verify_pi2_report(doc, raw)
    elif report == TABLE_ORIGINAL_REPORT:
        verify_table_original_report(doc, raw)
    elif report == SAVED_FONT_REPORT:
        verify_saved_font_print(doc, raw, read)
    elif report == RESOURCE_RESTORED_NOTE:
        verify_restored_resource_print(doc, raw, read)
    elif report not in {COLOR_PRINT_REPORT, LEGACY_HWP3_PRINT, TITLE_PAGE_PRINT, NESTED_BOUNDARY_PRINT, SQUARE_WRAP_PRINT,
                        ISSUE665_PRINT, PAGE_IMAGE_REVIEW, EDIT_BOUNDARY_REVIEW, MANUAL_FORM_REVIEW, MANUAL_HWP3_PRINT,
                        SUCCESSOR_REPORT, CARET_AXIS_REPORT, POINT_SUPPLIER_PRINT, MANUAL_MULTILINE_PRINT,
                        ADAPTER_PRINT, PARTIAL_TABLE_PRINT, CAPTION_LADDER_REPORT, REFLOWED_CELL_REPORT,
                        BITMAP_PALETTE_REPORT, NUMBERING_PRINT_REPORT, RESIDUAL_2024_PRINT_REPORT, TRANSFORM_PRINT_REPORT,
                        PASTE_PRINT, NESTED_FRAME_REPORT, SAMPLE16_PRINT_TABLE,
                        *INERT_HWP5_REPORTS, *SAVED_INPUT_REPORTS} and not (
                            newsletter_image_print_report(report, doc["input"]) or nested_source
                            or original_italic or form_defaults or spacing_ladder or wrapping):
        verify_archived_table_row(doc, raw)
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    if report == COLOR_PRINT_REPORT:
        verify_saved_color_print(doc, raw, source, read)
    if report in SAVED_INPUT_REPORTS:
        verify_saved_input_print(doc, raw, source, read)
    if report == LEGACY_HWP3_PRINT:
        verify_legacy_hwp3_print(doc, raw, source, read)
    if report == MANUAL_HWP3_PRINT:
        verify_manual_hwp3_print(doc, raw, source, read)
    if report in INERT_HWP5_REPORTS:
        verify_inert_hwp5_print(doc, raw, source, read)
    if report == TITLE_PAGE_PRINT:
        verify_title_page_print(doc, raw, source, read)
    if report == NESTED_BOUNDARY_PRINT:
        verify_nested_boundary_print(doc, raw, source, read)
    if report == SQUARE_WRAP_PRINT:
        verify_square_wrap_print(doc, raw, source, read)
    if report == ISSUE665_PRINT:
        verify_issue665_print(doc, raw, source, read)
    if report == PAGE_IMAGE_REVIEW:
        verify_page_image_print(doc, raw, source, read)
    if report == EDIT_BOUNDARY_REVIEW:
        verify_edit_boundary_print(doc, raw, source, read)
    if report == MANUAL_FORM_REVIEW:
        verify_manual_form_print(doc, raw, source)
    if report == SUCCESSOR_REPORT:
        verify_successor_spacing_print(doc, raw, source, read)
    if report == CARET_AXIS_REPORT:
        verify_caret_axis_print(doc, raw, source, read)
    if report == POINT_SUPPLIER_PRINT:
        verify_point_supplier_print(doc, raw, source, read)
    if report == MANUAL_MULTILINE_PRINT:
        verify_manual_multiline_print(doc, raw, source)
    if newsletter_image_print_report(report, doc["input"]):
        verify_newsletter_image_print(doc, raw, read)
    if nested_source:
        verify_nested_source_print(doc, raw, source, read)
    if original_italic:
        verify_italic_print(doc, raw, source)
    if form_defaults:
        verify_form_defaults_print(doc, raw, source, read)
    if spacing_ladder:
        verify_spacing_ladder_print(doc, raw, source)
    if wrapping:
        verify_wrapping_print(doc, raw, source, read)
    if report in {ADAPTER_PRINT, PARTIAL_TABLE_PRINT}:
        verify_archived_hwp_adapter_or_table(doc, raw, source, read)
    if report == CAPTION_LADDER_REPORT:
        verify_caption_ladder_print(doc, raw, source, read)
    if report == REFLOWED_CELL_REPORT:
        verify_reflowed_cell_print(doc, raw, source)
    if report == BITMAP_PALETTE_REPORT:
        verify_bitmap_palette_print(doc, raw, source)
    if report == NUMBERING_PRINT_REPORT:
        verify_numbering_print(doc, raw, source, read)
    if report == RESIDUAL_2024_PRINT_REPORT:
        verify_residual_2024_hwpx_print(doc, raw, source)
    if report == TRANSFORM_PRINT_REPORT:
        verify_transform_print(doc, raw, source, read)
    if report == PASTE_PRINT:
        verify_paste_print(doc, raw, source, read)
    if giant_cell_print_report(report, doc["input"]):
        verify_giant_cell_print(doc, raw, source, read)
    if control_7600_print_report(report, doc["input"]):
        verify_control_7600_print(doc, raw, source, read)
    elif report == SAMPLE16_PRINT_TABLE:
        verify_sample16_original_print(doc, raw, source, read)
    if report == SAVED_FONT_REPORT:
        verify_content(source)
    if report in {CROP_REPORT, END_RUN_REPORT, PI2_REPORT, NESTED_FRAME_REPORT} and layout_source(source, doc) != doc["compat"]:
        raise ValueError("Archived input has a different saved layout generation")
    data = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    creator = "Hwp 2020 0.0.0.0" if doc["hancom"] == "2020" else "Hancom PDF 1.3.0.550"
    producer = "Hancom PDF 1.3.0.550"
    if form_defaults:
        creator = "Hwp 2020 32768.27922.0.998"
    if spacing_ladder or wrapping:
        creator, producer = "Hwp 2024 13.0.0.564", "Hancom PDF 1.3.0.547"
    if report == REFLOWED_CELL_REPORT:
        creator, producer = "Hwp 2022 12.0.0.4547", "Hancom PDF 1.3.0.547"
    if report == NUMBERING_PRINT_REPORT and doc["input"] == "tests/fixtures/numbering_char_shape/follow-end-20pt.hwp":
        creator = "Hwp 2020 528.0.0.0"
    if report == RESIDUAL_2024_PRINT_REPORT:
        creator = "Hwp 2024 13.0.0.4225"
    if control_7600_print_report(report, doc["input"]) and CONTROL_7600_PRINTS[doc["input"]][0] == 1:
        creator = "Hwp 2020 34.34816.0.0"
    if report == PI2_REPORT:
        creator = "Hwp 2022 0.0.0.0"
    if report in {PAGE_IMAGE_REVIEW, MANUAL_HWP3_PRINT}:
        creator = "Hwp 2020 11.0.0.9166"
    if report == MANUAL_FORM_REVIEW:
        creator = "Hwp 2024 13.0.0.3901"
    if report == MANUAL_MULTILINE_PRINT:
        creator = "Hwp 2022 12.0.0.4605"
    if report == EDIT_BOUNDARY_REVIEW:
        creator = EDIT_BOUNDARY_PRINTS[doc["input"]][1]
    if report == CARET_AXIS_REPORT:
        creator = CARET_AXIS_PDF_CREATORS.get(doc["input"], creator)
    if report == NESTED_SAVED_PRINT and PurePosixPath(doc["input"]).name == "nested-mid.hwp":
        creator = "Hwp 2020 0.35840.4.0"
    if report == GROUP_GEOMETRY_PRINT and PurePosixPath(doc["input"]).name == "pr8041-case-3-base-2-before.hwp":
        creator = "Hwp 2020 2825.25848.0.4"
    if report == GROUP_GEOMETRY_PRINT and doc["input"] == f"{GROUP_GEOMETRY_FOLDER}/inputs/hwp/pr7588-pr8042-group-0.hwp":
        creator = "Hwp 2020 65.82.0.87"
    with pypdfium2.PdfDocument(data) as pdf:
        meta = pdf.get_metadata_dict()
        if (len(data) != doc["pdf_bytes"] or len(pdf) != doc["pages"] or
                meta.get("Creator") != creator or meta.get("Producer") != producer):
            raise ValueError("Held PDF differs from the reviewed desktop output")
