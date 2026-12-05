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
LINE_MODE = "한컴 Office 2024 MCP PrintMethod=0, `frame_print_to_pdf_ex_one_up` 경로로 출력했다."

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
SUPPLEMENTAL_NOTES = {note for _, _, note in BY_PAIR}


def check_supplemental_note(doc, source, pdf, lines):
    spec = BY_PAIR.get((source, pdf, doc["reference_evidence"]))
    if spec is None:
        raise ValueError("Recovered Print note does not identify this source and PDF pair")
    engine, pages, ranges, conditions = spec
    version, layout = ("13.0.0.3901", "2024") if engine == "2024" else ("11.0.0.9136", "2022")
    evidence = " ".join(" ".join(line for first, last in ranges for line in lines[first:last]).split())
    required = (*conditions, PurePosixPath(pdf).name, f"`{doc['source_sha256']}`", f"`{doc['pdf_sha256']}`")
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
         doc["input_preprocess"], doc["pages"], doc["compat"])
            != (engine, version, MODES[engine][1], 0, "none", pages, layout)
            or not all(item in evidence for item in required)):
        raise ValueError("Recovered Print evidence does not match the registered source conditions")
