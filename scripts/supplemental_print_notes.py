"""Check source-specific attestations for original-input archived Print PDFs."""

from pathlib import PurePosixPath

from indexed_print import MODES


PLANET = "mydocs/pr/assets/planet6897_20261106/pr8681"
SPACING = "mydocs/pr/assets/issue7445/deferred-20261020/source-pr8028"
ANCHOR = "mydocs/pr/assets/issue7445/table-text-anchor-wrap"
KIIT = "tests/fixtures/issue_7699"
ANGLE = "mydocs/pr/assets/issue_8371/angle-narrow"
LINE = "pdf/issue7642-line-width-probe-20261012"
BORDER = "pdf/issue7642-shared-border-probe-20261015"
GRADIENT = "tests/fixtures/gradient"
NOV5_ORIGINALS = "mydocs/pr/assets/semanticist21-20261105-next10/print-provenance.md"
NOV5_PDF = "pdf/semanticist21-20261105-next10"
HFT_ASCII = "mydocs/pr/assets/issue7445/completed-20261009/regression-policy-20261015/hft-ascii-bold-20261018"
PEN = "pdf/issue7642-metafile-palette-visibility-20261017"
LINE_MODE = "한컴 Office 2024 MCP PrintMethod=0, `frame_print_to_pdf_ex_one_up` 경로로 출력했다."
OUTLINE_PRINT = "mydocs/pr/assets/issue_8540/print-provenance.md"
PICTURE_LAYOUT = "pdf/issue6812-multiple-square-pictures-print"
LINE_PATTERN = "pdf/issue7642-line-pattern-probe-20261012"
BORDER_OWNER = "pdf/issue7642-border-owner-probe-20261015"
BORDER_OWNER_NOTE = "mydocs/working/task_m100_7642_stage1250.md"
EQUATION_CACHE = "pdf/issue7642-stored-equation-print-recheck-20261017"
EQUATION_NOTE = f"{EQUATION_CACHE}/PRINTED_EQUATION_ALIGNMENT.md"
INLINE_PRINT = "tests/fixtures/inline_flow/PRINT_ROW_CONTRACTS.md"
SCAFFOLD_WRAP = "mydocs/pr/assets/issue_8424"
SCAFFOLD_PRINT = f"{SCAFFOLD_WRAP}/README.md"
TWO_PAGE_FIELDS = "mydocs/pr/archives/pr_7530_review.md"
TWO_PAGE_FIELDS_SOURCE = "mydocs/pr/assets/semanticist21-20261005/pr7530/pr7530-production-save-two-pages.hwpx"
TWO_PAGE_FIELDS_PDF = "pdf/semanticist21-20261005/pr7530/mcp/production-save-two-pages-hwpx-2020.pdf"
TAC_EDIT_PRINT = "mydocs/pr/archives/pr_8085_review.md"
TAC_EDIT_INPUTS = {
    "tests/fixtures/issue_7642_unmarked_hwpx_edit_save/wide_tac_table.hwpx": (
        "original", "원본", "원본", "00d32c70-1f43-4937-8898-1130f3a12383"),
    "mydocs/pr/assets/pr_8085/edited_wide_tac_table.hwpx": (
        "edited", "편집", "편집 HWPX", "7ef70fe5-a7ee-45c8-9f0a-ff0bc25659cb"),
}
TAC_CAPTION_ROOT = "pdf/semanticist21-20261008/tac-caption-independent-print-v358"
TAC_CAPTION_PRINT = f"{TAC_CAPTION_ROOT}/README.md"
TAC_CAPTION_INPUT = "samples/issue6575/tac_picture_line_top.hwpx"
TAC_CAPTION_PDF = f"{TAC_CAPTION_ROOT}/tac-picture-line-top-ae4c01001405-2020.pdf"
ARROW_ROOT = "samples/issue7688"
ARROW_PRINT = f"{ARROW_ROOT}/README.md"
ARROW_PAIRS = {f"{ARROW_ROOT}/arrow-controls/control-{control}.hwpx": f"{ARROW_ROOT}/reference/{output}-2020.pdf"
               for control, output in (("1", "sizes-1"), ("2", "sizes-2"), ("3", "widths"),
                                       ("short", "short"), ("compound", "compound"))}
STORAGE_ROOT = "tests/fixtures/issue7419-boundaries"
STORAGE_PRINT = f"{STORAGE_ROOT}/README.md"
STORAGE_JOBS = {"mixed-child-storage": "d98accb7-7e02-4387-90c7-06ff11afa887",
                "no-child-storage": "ba87fd38-33b3-4a3d-9c95-c447e1bb74da"}

# Register the exact source/PDF pair, the expected Print conditions, and the
# attestation lines in each pinned note. Some notes describe multiple inputs.
SUPPLEMENTAL = [
    ("samples/hwpx/21761835_jeonjik_exemption_table.hwpx", "pdf/task2146/21761835_jeonjik_exemption_table-hwpx-2020.pdf",
     "mydocs/pr/assets/issue_7032/README.md", "2020", 6, ((2, 9),),
     ("동일 HWPX의 한컴 2020 Print", "실제 제품 `11.0.0.9136`", "`pdf_print_method=0`, `hancom2020_pdf_driver_one_up`")),
    (f"{SPACING}/restored-spacing.hwpx", "pdf/issue7994/HWP5-nopassword-123456-restored-spacing-2020.pdf",
     f"{SPACING}/README.md", "2020", 24, ((54, 62),),
     ("보정 후 CLI로 내보낸 위 HWPX의 SHA-256", "독립 한컴 2020 `11.0.0.9136`, PrintMethod=0, 1-up", "새 저장본의 인쇄만 수행했다")),
    (f"{ANCHOR}/table_text_anchor_wrap.hwpx", f"{ANCHOR}/table_text_anchor_wrap-fresh-2024.pdf",
     f"{ANCHOR}/README.md", "2024", 3, ((19, 25),),
     ("같은 원본의 새 Print", "실제 한컴2024 13.0.0.3901, method0, `frame_print_to_pdf_ex_one_up`,3쪽")),
    (f"{ANGLE}/angle-2400.hwpx", f"{ANGLE}/angle-2400-2020.pdf",
     "mydocs/working/task_m100_8371_stage1.md", "2020", 1, ((222, 223),),
     ("합성 실험을 한컴 2020 MCP Print와 대조했다.", "한컴 11.0.0.9136, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`")),
    ("samples/issue5789/tac_line_shape_baseline.hwpx",
     "pdf/issue7642-inline-shape-control-20261016/tac-line-shape-baseline-2020.pdf",
     "mydocs/working/task_m100_7642_stage1781.md", "2020", 2, ((176, 185),),
     ("한컴 MCP로 원본 fixture를 직접 PDF Print 출력한", "실제 Hancom 11.0.0.9136, `pdf_print_method=0`",
      "`pdf_output_mode=hancom2020_pdf_driver_one_up`, 전체 2쪽이다.")),
    ("samples/hwpx/aift.hwpx", "pdf/issue5961-axis/aift-2020.pdf", "pdf/issue5961-axis/README.md", "2020", 74, ((2, 15),),
     ("`samples/hwpx/aift.hwpx` 그대로. HWP/HWPX로 재저장하지 않았다.",
      "실제 인쇄 제품: 한컴 `11.0.0.9136`", "`pdf_print_method: 0`, `pdf_output_mode: hancom2020_pdf_driver_one_up`")),
    (f"{BORDER}/shared-border-probe.hwpx", f"{BORDER}/shared-border-probe-2020.pdf", f"{BORDER}/README.md", "2020", 3, ((2, 9),),
     ("입력: `shared-border-probe.hwpx`", "독립 출력:",
      "Hancom Office 2020 MCP, build `11.0.0.9136`, `hancom2020_pdf_driver_one_up`, `PrintMethod=0`")),
    (f"{GRADIENT}/radial-corner-print-contract.hwpx", f"{GRADIENT}/radial-corner-print-contract-2020.pdf",
     f"{GRADIENT}/README.md", "2020", 6, ((17, 26),),
     ("같은 바이트를 MCP `engine=2020`으로", "한컴 `11.0.0.9136`에서 Print한 6쪽 PDF",
      "`pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`")),
    ("samples/issue7622/curly_quote_tac_native.hwpx", "pdf/issue7622/curly_quote_tac_native-2020.pdf",
     "samples/issue7622/README.md", "2020", 1, ((8, 23),),
     ("readback 후 HWPX로 저장했다.", "Print service의 engine2020·한컴11.0.0.9136·print method0·driver one-up 실행을 확인했다.",
      "같은 원문·독립 PDF의 전1쪽")),
    ("tests/fixtures/pr8045_square_wrap/square-hancom2020.hwpx", "pdf/pr8045_review/square-hancom2020-2020.pdf",
     "tests/fixtures/pr8045_square_wrap/README.md", "2020", 1, ((2, 15),),
     ("그 HWPX를 같은 한컴의 Print로 출력한 PDF", "Hancom 11.0.0.9136·`pdf_print_method=0`",
      "`hancom2020_pdf_driver_one_up` 경로다. 전체 1쪽")),
    (f"{HFT_ASCII}/independent-hft-ascii-styles.hwpx", "pdf/issue7445-independent-hft-ascii-styles-20261018-2020.pdf",
     f"{HFT_ASCII}/README.md", "2020", 6, ((4, 10),),
     ("독립 ASCII95 표본", "입력 SHA256", "engine2020, Hancom11.0.0.9136, method0, `hancom2020_pdf_driver_one_up`")),
    (f"{PEN}/metafile-cardinality-explicit-pen.hwpx", f"{PEN}/metafile-cardinality-explicit-pen-2024.pdf",
     "mydocs/working/task_m100_7642_stage2127.md", "2024", 1, ((67, 75),),
     ("그 **새 입력 자체**를 MCP `target=pdf`, `engine=2024`, PrintMethod 0으로", "실제 제품 13.0.0.3901",
      "출력 모드 `frame_print_to_pdf_ex_one_up`을 확인했다. 독립 PDF는 1쪽이다.")),
    ("pdf/issue8687/font_list_name_fallback.hwpx", "pdf/issue8687/font_list_name_fallback-2024.pdf",
     "mydocs/plans/issue_8687_font_fallback_names.md", "2024", 1, ((50, 61),),
     ("2024 engine을 명시했다.", "`62fcb88a-a642-4462-b593-ec03a329c7ab`",
      "`13.0.0.3901`", "`pdf_print_method=0`, `pdf_output_mode=frame_print_to_pdf_ex_one_up`, 1쪽이다.")),
    *((f"mydocs/pr/assets/scaffold_outline_numbering/scaffold_outline_{name}.hwpx",
       f"pdf/issue8540/scaffold_outline_{name}-2024.pdf", OUTLINE_PRINT, "2024", 1, ((2, 15),),
       ("HWPX를 수정하지 않고 HWP 2024 MCP", "두 작업 모두 `succeeded`", "`13.0.0.3901`, `pdf_print_method: 0`",
        "`pdf_output_mode: frame_print_to_pdf_ex_one_up`, 전체 1쪽")) for name in ("a", "b")),
    ("samples/issue6469/wmf_fill_shapes.hwpx", "pdf/issue6469/wmf_fill_shapes-2020.pdf", "pdf/issue6469/README.md",
     "2020", 15, ((4, 13),), ("전체 15쪽을 내용 변경 없이 직접 Print했다.", "`11.0.0.9136`",
                            "Print method: `0`, `hancom2020_pdf_driver_one_up`", "원본 용지·방향·1-up 유지")),
    (f"{PICTURE_LAYOUT}/multiple-square-pictures.hwpx", f"{PICTURE_LAYOUT}/multiple-square-pictures-2020.pdf",
     f"{PICTURE_LAYOUT}/README.md", "2020", 11, ((2, 13),),
     ("그림 id/instid를 새 값으로 분리했으며 다른 내용을 바꾸지 않았다.", "한컴 2020 MCP job:",
      "`11.0.0.9136`, engine `2020`, PrintMethod `0`, `hancom2020_pdf_driver_one_up`, 11쪽")),
    (f"{LINE_PATTERN}/line-pattern-probe.hwpx", f"{LINE_PATTERN}/line-pattern-probe-2024.pdf",
     f"{LINE_PATTERN}/README.md", "2024", 1, ((4, 17),),
     ("`line-pattern-probe.hwpx`", "한컴 MCP의 실제 2024 Print로 전체 1쪽을 출력했다.",
      "버전 13.0.0.3901, PrintMethod=0, 출력 모드 `frame_print_to_pdf_ex_one_up`")),
    (f"{BORDER_OWNER}/border-owner-probe.hwpx", f"{BORDER_OWNER}/border-owner-probe-2020.pdf",
     BORDER_OWNER_NOTE, "2020", 2, ((57, 60),),
     ("한컴 2020 `11.0.0.9136`", "`f88995b4-667b-42fc-aaac-7d418ac5add0`",
      "method 0 / `hancom2020_pdf_driver_one_up`으로 2쪽 Print 출력했다.")),
    *((f"{EQUATION_CACHE}/calibrated-equation-cache-{offset}.hwpx",
       f"{EQUATION_CACHE}/calibrated-equation-cache-{offset}-2020.pdf", EQUATION_NOTE, "2020", 1, ((32, 41),),
       ("한컴 `11.0.0.9136`", "`pdf_print_method=0`",
        "`pdf_output_mode=hancom2020_pdf_driver_one_up`으로 PDF에 직접 Print했다.", "각각 1쪽이다."))
      for offset in (0, 6000)),
    *((f"tests/fixtures/{name}.hwpx", f"{NOV5_PDF}/{pdf}-2020.pdf", NOV5_ORIGINALS, "2020", pages,
       ((2, 8), (line - 1, line)), ("Mac 저장 입력은 변경하지 않았다.", "실제 실행 engine: **2020**, 한컴 **11.0.0.9136**.",
                                  "`pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`", f"`tests/fixtures/{name}.hwpx`"))
      for name, pdf, pages, line in (
          ("endnote_numbering/restart-5", "endnote-restart5", 4, 12), ("endnote_numbering/continue", "endnote-continue", 4, 13),
          ("paragraph_head/hancom-heads", "paragraph-heads", 1, 14), ("table_formula/easy", "table-formula-easy", 1, 15),
          ("endnote_numbering/new-number-20", "endnote-new20", 4, 16), ("table_formula/stale", "table-formula-stale", 1, 18),
          ("table_formula/cycles", "table-formula-cycles", 1, 19))),
    *((f"{LINE}/{name}.hwpx", f"{LINE}/{name}-2024.pdf", f"{LINE}/README.md", "2024", pages, ((6, 7), (first, last)),
       (LINE_MODE, f"한컴: `13.0.0.3901`, {pages}쪽", f"## {name}.hwpx"))
      for name, pages, first, last in (("line-width-probe", 3, 11, 17), ("line-width-boundary-probe", 2, 18, 24))),
    *((f"{KIIT}/{name}.hwpx", f"pdf/pr7699-kiit-{pdf}-2020.pdf", f"{KIIT}/README.md", "2020", 3, ((5, 23),),
       (statement, "MCP engine2020, Hancom11.0.0.9136, PrintMethod0(1-up), 전3쪽"))
      for name, pdf, statement in (
          ("kiit-standard-hancom", "hancom-hwpx", "원본을 실제 한컴2020에서 HWPX로 저장한 정상 대조군."),
          ("kiit-standard-allow-overlap", "allow-overlap", "독립 Print 전3쪽은 정상 HWPX와 RGB 동일하다."))),
    *((f"{PLANET}/{name}-original.hwpx", f"pdf/planet6897-20261106/pr8681/{name}-original-2020.pdf",
       f"{PLANET}/{note}", "2020", pages, ((4, 12),),
       ("내용 변경 없이 복사했다.", "`11.0.0.9136`", "`pdf_print_method: 0`", "`pdf_output_mode: hancom2020_pdf_driver_one_up`"))
      for name, note, pages in ((36474334, "36474334-original.md", 2), (36493460, "36493460-original.md", 1),
                                (36478532, "print-reference.md", 2))),
]
BY_PAIR = {(source, pdf, note): (engine, pages, ranges, conditions)
           for source, pdf, note, engine, pages, ranges, conditions in SUPPLEMENTAL}
BY_PAIR.update({
    (f"tests/fixtures/inline_flow/print-{name}.hwpx", f"tests/fixtures/inline_flow/print-{name}-2020.pdf", INLINE_PRINT):
    ("2020", pages, ((23, 45),), ("**11.0.0.9136**, PrintMethod **0**, `hancom2020_pdf_driver_one_up`",
                                   "원본 용지·방향과 100% 한 쪽 인쇄를 유지했다.",
                                   "입력/PDF 바이트는 검증한 진단 원본과 같다.", f"`{job}`"))
    for name, pages, job in (("object-space-overflow", 9, "d7db1b61-0cf4-4fb1-8726-8f75705f28fc"),
                             ("object-space-boundaries", 20, "e86fdc88-fe15-4d33-9f82-bd6d84e68c1f"),
                             ("authored-break-metrics", 6, "d51ba289-d734-4bff-8548-9f341ef3fa28"))
})
BY_PAIR.update({
    (f"{SCAFFOLD_WRAP}/inputs/after/{name}.hwpx", f"pdf/issue-8424/{name}-2024.pdf", SCAFFOLD_PRINT):
    ("2024", pages, ((11, 24),), ("독립 기준은 **수정 후 HWPX**를 한컴오피스 2024 `13.0.0.3901`에서",
                                   "`pdf_output_mode: frame_print_to_pdf_ex_one_up`", "`pdf_print_method: 0`"))
    for name, pages in (("cellwrap", 1), ("business_plan", 3))
})
BY_PAIR[(TWO_PAGE_FIELDS_SOURCE, TWO_PAGE_FIELDS_PDF, TWO_PAGE_FIELDS)] = (
    "2020", 2, ((85, 97),), ("두 입력 모두 버전 bucket2020, 한컴11.0.0.9136, PrintMethod0/one-up 출력이다.",
                            "`ae441e21-48e9-4678-a64f-c4cf75ee1956`", "HWP와 HWPX의 전체2쪽"))
BY_PAIR.update({
    (source, f"mydocs/pr/assets/pr_8085/{name}_hancom2020_print.pdf", TAC_EDIT_PRINT):
    ("2020", 1, ((79, 102),), ("실제 한컴 버전은 `11.0.0.9136`", "`pdf_print_method=0`",
                               "`pdf_output_mode=hancom2020_pdf_driver_one_up`", "용지 재지정 없이 원본 A4, 전체 1쪽을 인쇄했다."))
    for source, (name, _, _, _) in TAC_EDIT_INPUTS.items()
})
BY_PAIR[(TAC_CAPTION_INPUT, TAC_CAPTION_PDF, TAC_CAPTION_PRINT)] = (
    "2020", 1, ((5, 17),), (f"`{TAC_CAPTION_INPUT}`", "입력은 이미 커밋된 축소본이며 이번 변환에서 편집하지 않았다.",
                            "두 결과 모두 PrintMethod0의 1-up 인쇄이며 실제 PDF는 각각1쪽이다."))
BY_PAIR.update({
    (source, pdf, ARROW_PRINT): ("2020", 1, ((2, 5), (15, 20)),
                                ("기존 samples 입력은 원래 경로를 재사용한다.",
                                 "검증에 사용한 한컴 Print PDF와 바이트가 동일",
                                 "Hancom 2020 11.0.0.9136, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`"))
    for source, pdf in ARROW_PAIRS.items()
})
BY_PAIR.update({
    (f"{STORAGE_ROOT}/{stem}.hwpx", f"pdf/issue7419/{stem}-print-2024.pdf", STORAGE_PRINT):
    ("2024", 2, ((8, 29),), ("한컴2024 13.0.0.3901",
                              "각 최종 입력을 한컴2024의 PrintMethod0, `frame_print_to_pdf_ex_one_up`으로 직접 출력했다.",
                              "두 PDF는 각각2쪽"))
    for stem in STORAGE_JOBS
})
SUPPLEMENTAL_NOTES = {note for _, _, note in BY_PAIR}


def check_supplemental_note(doc, source, pdf, lines):
    note = doc["reference_evidence"]
    spec = BY_PAIR.get((source, pdf, note))
    if spec is None:
        raise ValueError("Recovered Print note does not identify this source and PDF pair")
    engine, pages, ranges, conditions = spec
    version, layout = ("13.0.0.3901", "2024") if engine == "2024" else ("11.0.0.9136", "2022")
    selected = [line for first, last in ranges for line in lines[first:last]]
    evidence = " ".join(" ".join(selected).split())
    source_sha = f"`{doc['source_sha256']}`"
    pdf_sha = f"`{doc['pdf_sha256']}`"
    required = (*conditions, source_sha, pdf_sha)
    if note in {OUTLINE_PRINT, EQUATION_NOTE}:
        if not any(line.startswith("|") and source_sha in line and pdf_sha in line for line in selected):
            raise ValueError("Archived Print table does not bind these source and PDF digests")
    elif note == TWO_PAGE_FIELDS:
        job = "`ae441e21-48e9-4678-a64f-c4cf75ee1956`"
        if not any(line.startswith(f"| HWPX | {source_sha} | {job} | {pdf_sha} |") for line in selected):
            raise ValueError("Archived two-page Print did not bind the HWPX and PDF digests")
    elif note == TAC_EDIT_PRINT:
        _, label, digest_label, job = TAC_EDIT_INPUTS[source]
        if (f"{digest_label} {source_sha}" not in evidence
                or not any(line.startswith(f"| {label} HWPX / `{job}` |") and pdf_sha in line for line in selected)):
            raise ValueError("Archived TAC edit Print did not bind the exact original or edited input")
    elif note == TAC_CAPTION_PRINT:
        job_row = "| 2020 | `0de49cd5-934a-4cf3-8025-0a448acd1b59` | `11.0.0.9136` | `hancom2020_pdf_driver_one_up` |"
        if (f"입력 SHA-256: {source_sha}" not in evidence
                or not any(line.startswith(job_row) and PurePosixPath(pdf).name in line and pdf_sha in line for line in selected)):
            raise ValueError("Archived TAC caption Print did not bind the 2020 output to the original input")
    elif note == ARROW_PRINT:
        source_ref, pdf_ref = (PurePosixPath(path).relative_to(ARROW_ROOT) for path in (source, pdf))
        expected = [f"[{source_ref.name}]({source_ref})", f"[{pdf_ref.name}]({pdf_ref})", source_sha, pdf_sha]
        if not any([cell.strip() for cell in line.split("|")[2:6]] == expected for line in selected):
            raise ValueError("Archived arrow Print does not bind the exact paths and digests on one row")
    elif note == STORAGE_PRINT:
        stem = PurePosixPath(source).stem
        jobs = ", ".join(f"`{job}`" for job in STORAGE_JOBS.values())
        for name, sha in ((PurePosixPath(source).name, source_sha), (PurePosixPath(pdf).name, pdf_sha)):
            if sum(line.startswith(f"| {name} |") and line.endswith(f"| {sha} |") for line in selected) != 1:
                raise ValueError("Stored child-line Print hashes do not match the selected input and PDF")
        if doc.get("job_id") != STORAGE_JOBS[stem] or f"Print job은 각각 {jobs}다." not in evidence:
            raise ValueError("Stored child-line Print job does not match the selected input")
    elif note in {INLINE_PRINT, SCAFFOLD_PRINT}:
        stem = PurePosixPath(source).stem
        source_row = f"| `{stem}.hwpx` |" if note == INLINE_PRINT else f"| {stem} |"
        pdf_row = f"| `{PurePosixPath(pdf).name if note == INLINE_PRINT else pdf}` |"
        pdf_column = 3 if note == INLINE_PRINT else 2
        def binds(prefix, column, sha):
            return any(line.startswith(prefix) and [field.strip() for field in line.split("|")[column:column + 1]] == [sha]
                       for line in selected)
        if not (binds(source_row, 3, source_sha) and binds(pdf_row, pdf_column, pdf_sha)):
            raise ValueError("Archived Print table does not identify the printed source edition and PDF")
    elif note not in {f"{PICTURE_LAYOUT}/README.md", f"{LINE_PATTERN}/README.md", BORDER_OWNER_NOTE}:
        required += (PurePosixPath(pdf).name,)
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
         doc["input_preprocess"], doc["pages"], doc["compat"])
            != (engine, version, MODES[engine][1], 0, "none", pages, layout)
            or not all(item in evidence for item in required)):
        raise ValueError("Recovered Print evidence does not match the registered source conditions")
