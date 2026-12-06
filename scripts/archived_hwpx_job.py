"""Validate original HWPX job records preserved as public JSON."""

import json
from pathlib import PurePosixPath
import posixpath
import re

from core import digest
from diagnostic_print_contract import (
    ITALIC_SOURCE, RASTER_INPUTS, STORED_TITLE, WMF_INPUTS, raster_records, synthetic_italic_record,
    verify_probe_metafiles, wmf_probe_records,
)
from indexed_print import JOB, MODES, checked_asset, relative
from recovered_print_tables import verify_content


ARCHIVE_KIND = "archived-original-hwpx-job-v1"
CAPTIONS = "mydocs/pr/assets/caption_autonumber_projection_20261021/provenance.json"
NESTED = "mydocs/pr/assets/pr8300-maintainer-20261101/print-execution.json"
PALETTE = "mydocs/pr/assets/issue_8160/palette-reference-refresh.json"
LEGAL = "mydocs/pr/assets/integration_open_prs_20261120/official-print-references.json"
LEGAL_INPUT = "mydocs/pr/assets/legal_hwpx_cellsz_host_line/input/jongbu_law.hwpx"
TEXTBOX_ORIGINAL = "mydocs/pr/assets/pr8309-maintainer-20261102/print-execution.json"
TEXTBOX_REUSED = "mydocs/pr/assets/pr8309-latestbase-20261102/reference-print-execution.json"
TALL_LINES = "mydocs/pr/assets/pr8036_print_contract_20261026/provenance.json"
STORED_TAIL = "mydocs/pr/assets/issue_8105/ordered_stored_tail/evidence.json"
STORED_TAIL_REVIEW = "mydocs/plans/pr_review_planet6897_20261018.md"
CONFLICT_PRINTS = "pdf/issue7998/retained-border-structure/print/conflict-provenance.json"
TOPOLOGY_PRINTS = "pdf/issue7998/cell-regions/topology/provenance.json"
APPROVAL_PRINT = "mydocs/pr/assets/planet6897_clean19_20261110/pr8839/maintainer/validation.json"
TITLE_EDITS = "mydocs/pr/assets/pr_8144/provenance.json"
TITLE_EDIT_NOTE = "mydocs/pr/assets/pr_8144/README.md"
TITLE_EDIT_STEMS = ("same-host-edited", "title-body-edited", "title-leading-edited")
ALPHA_ORACLE = "mydocs/pr/assets/pr_8032_print_alpha/independent-alpha-oracle.json"
ALPHA_NOTE = "mydocs/pr/assets/pr_8032_print_alpha/README.md"
ALPHA_INPUTS = {f"tests/fixtures/pr8032_print_alpha/{size}.hwpx":
                f"pdf/semanticist21-20261019/pr8032-print-alpha-{size}-2020.pdf" for size in ("wide", "narrow")}
CELL_PICTURE = "tests/fixtures/pr8061_cell_picture_layer/expected.json"
CELL_PICTURE_NOTE = "mydocs/pr/assets/cell_picture_layer_qualified_20261026/README.md"
REVIEWED_ONE_PAGE = {ALPHA_ORACLE, CELL_PICTURE}
SIDECARS = {
    "pdf/issue8513/textbox_floating_table_following_control-2020.provenance.json",
    "pdf/issue8513/textbox_floating_table_offset-2020.provenance.json",
    "pdf/issue8579/partial_table_following_text-2020.provenance.json",
    "pdf/issue8584/short_row_grid_r21-2024.provenance.json",
    "pdf/issue8584/short_row_grid_r4-2024.provenance.json",
}
REPORTS = {CAPTIONS, NESTED, PALETTE, LEGAL, TEXTBOX_ORIGINAL, TEXTBOX_REUSED, TALL_LINES, RASTER_INPUTS, STORED_TITLE,
           STORED_TAIL, CONFLICT_PRINTS, TOPOLOGY_PRINTS, APPROVAL_PRINT, TITLE_EDITS} | SIDECARS | REVIEWED_ONE_PAGE
VERSIONS = {"2020": "11.0.0.9136", "2024": "13.0.0.3901"}


def records(report, evidence, read_companion=None):
    if report == CAPTIONS:
        folder = str(PurePosixPath(report).parent)
        for row in evidence["cases"]:
            yield (posixpath.normpath(posixpath.join(folder, row["input"])),
                   posixpath.normpath(posixpath.join(folder, row["pdf"])),
                   row["input_sha256"], row["pdf_sha256"], row["print"]["job_id"], row["print"])
    elif report == NESTED:
        for row in evidence:
            if row["status"] == "succeeded":
                yield row["input"], row["pdf"], row["inputSha256"], row["pdfSha256"], row["jobId"], row["printExecution"]
    elif report == PALETTE:
        for row in evidence["conversions"]:
            execution = row["print_execution"]
            if execution["engine"] == "2020":
                yield (row["input"], row["pdf"], row["input_sha256"], row["pdf_sha256"], row["job_id"],
                       dict(execution, pdf_page_count=row["pages"]))
    elif report == LEGAL:
        for row in evidence["references"]:
            receipt = row["receipt"]
            if (row["key"] == "issue7905" and row["input"] == LEGAL_INPUT and receipt["engine"] == "2020"
                    and row["pages"] == receipt["pdf_page_count"]):
                yield (row["input"], row["pdf"], row["input_sha256"], row["pdf_sha256"], receipt["job_id"],
                       dict(receipt, bytes=row["bytes"]))
    elif report in {TEXTBOX_ORIGINAL, TEXTBOX_REUSED}:
        for row in evidence:
            if row["status"] == "succeeded" and row["terminal"] is True and row["engine"] == "2024":
                yield row["input"], row["pdf"], row["input_sha256"], row["pdf_sha256"], row["job_id"], row
    elif report == TALL_LINES:
        for row in evidence["inputs"]:
            yield row["input"], row["pdf"], row["input_sha256"], row["pdf_sha256"], row["mcp_job_id"], row
    elif report == RASTER_INPUTS:
        yield from raster_records(evidence, read_companion)
    elif report == STORED_TITLE:
        yield (evidence["input"], evidence["pdf"], evidence["input_sha256"], evidence["pdf_sha256"],
               evidence["job_id"], dict(evidence, pdf_page_count=evidence["pages"]))
    elif report == STORED_TAIL:
        receipt = evidence["print_contract"]
        job = receipt["job_id"]
        review = read_companion(STORED_TAIL_REVIEW).decode().splitlines()[8658:8660]
        scope = ("합성 번호 입력은 속성 순서만 바꾼 대조군을 한컴 2024 13.0.0.3901의 "
                 f"PrintMethod=0·one-up으로 출력했다(job {job}).")
        if scope not in " ".join(review) or evidence["compat"] != 2024:
            raise ValueError("Archived ordered tail Print conditions differ")
        yield (evidence["input"], evidence["pdf"], evidence["input_sha256"], evidence["pdf_sha256"], job,
               dict(engine="2024", hancom_version=receipt["hancom_version"], pdf_print_method=receipt["PrintMethod"],
                    pdf_output_mode=MODES["2024"][1], pdf_page_count=receipt["pages"]))
    elif report == CONFLICT_PRINTS:
        directory = PurePosixPath(report).parent.parent / "conflict-native"
        for row in evidence["references"]:
            if re.fullmatch(r"native-[hv]-(?:insert|restored|source)\.hwpx", row["key"]):
                yield (str(directory / row["key"]), row["repositoryPdf"], row["inputSha256"], row["pdfSha256"],
                       row["jobId"], dict(row["printEvidence"], pdf_page_count=int(row["pdfMetadata"]["Pages"])))
    elif report == TOPOLOGY_PRINTS:
        directory = PurePosixPath(report).parent
        inputs = {str(directory / row["input"]): row for row in evidence["generatedInputs"]}
        for row in evidence["independentPrints"]:
            path = row["printedInput"]
            if not path.endswith(".hwpx"):
                continue
            generated = inputs[path]
            if (row["source"] != "automated Hancom Print" or generated["identical"] is not True
                    or generated["sha256"] != generated["reproducedSha256"]
                    or generated["sha256"] != row["printedInputSha256"]):
                raise ValueError("Archived topology Print does not use the exact generated input")
            yield (path, row["pdf"], row["printedInputSha256"], row["sha256"], None,
                   dict(engine=row["engine"], hancom_version=row["hancomVersion"], pdf_print_method=row["printMethod"],
                        pdf_output_mode=row["outputMode"], pdf_page_count=row["pageCount"], bytes=row["bytes"]))
    elif report == APPROVAL_PRINT:
        yield (evidence["input"], evidence["reference_pdf"], evidence["input_sha256"], evidence["reference_pdf_sha256"],
               evidence["print_job"], dict(engine=evidence["print_engine"], hancom_version=evidence["hancom_version"],
                                          pdf_print_method=evidence["pdf_print_method"],
                                          pdf_output_mode=evidence["pdf_output_mode"]))
    elif report == TITLE_EDITS:
        note = read_companion(TITLE_EDIT_NOTE).decode()
        attestation = "독립 PDF는 정확히 그 저장 바이트를 한컴 2024 `PrintMethod=0`, `frame_print_to_pdf_ex_one_up`으로 인쇄했다."
        if attestation not in note:
            raise ValueError("Archived title edit Print does not identify the saved input edition")
        for stem in TITLE_EDIT_STEMS:
            source = f"tests/fixtures/pr8144/{stem}.hwpx"
            pdf = f"pdf/title_page_start/maintainer/{stem}-2024.pdf"
            sources = [row for row in evidence["validation_files"] if row["path"] == source]
            outputs = [row for row in evidence["validation_files"] if row["path"] == pdf]
            receipts = [row for row in evidence["hancom_outputs"] if row["path"] == pdf]
            if (len(sources), len(outputs), len(receipts)) != (1, 1, 1):
                raise ValueError("Expected a unique saved input, PDF and job for the title edit")
            output, receipt = outputs[0], receipts[0]
            driver = receipt["job"]
            if (driver["status"] != "success" or driver["target"] != "pdf" or driver["input_preprocess"] != "none"
                    or driver["output_filename"] != PurePosixPath(pdf).name
                    or receipt["sha256"] != output["sha256"] or driver["sha256"] != output["sha256"]
                    or driver["size"] != output["bytes"]):
                raise ValueError("Archived title edit Print job differs from the saved PDF")
            yield source, pdf, sources[0]["sha256"], output["sha256"], driver["job_id"], dict(driver, bytes=output["bytes"])
    elif report in REVIEWED_ONE_PAGE:
        yield from reviewed_one_page_records(report, evidence, read_companion)
    elif (report in SIDECARS and evidence["status"] == "succeeded"
          and evidence["engine"] == evidence["result"]["engine"]):
        yield (evidence["input"], report.removesuffix(".provenance.json") + ".pdf", evidence["input_sha256"],
               evidence["pdf_sha256"], evidence["job_id"], evidence["result"])


def reviewed_one_page_records(report, evidence, read_companion):
    if report == ALPHA_ORACLE:
        note = " ".join(read_companion(ALPHA_NOTE).decode().split())
        attestation = ("넓은/좁은 입력을 내용 변경 없이 한컴 Office 2020 11.0.0.9136의 "
                       "Print(method 0, `hancom2020_pdf_driver_one_up`)로 출력했다.")
        oracle = ("Independent Hancom Office2020 Print, method0, driveroneup; "
                  "PDF frames and explicit Mask sizes extracted from original PDF objects; no source/layout edits")
        if attestation not in note or evidence["oracle"] != oracle:
            raise ValueError("Independent alpha Print conditions differ")
        rows, paths = evidence["cases"], ALPHA_INPUTS
    else:
        note = " ".join(read_companion(CELL_PICTURE_NOTE).decode().split())
        attestation = ("기준 PDF는 MCP engine 2020, Hancom 11.0.0.9136의 Print 출력이다. "
                       "`pdf_print_method=0`, `hancom2020_pdf_driver_one_up`, 입력 전처리 없음으로 출력한 전체 1쪽이다.")
        if (attestation not in note or "는 같은 바이트의 쌍이다." not in note or evidence["expectation_source"]
                != "Independent Hancom Print PDF image CTM, not RHWP layout or golden raster"):
            raise ValueError("Independent cell picture Print conditions differ")
        rows = evidence["records"]
        paths = {f"tests/fixtures/pr8061_cell_picture_layer/{row['key']}.hwpx":
                 f"pdf/pr8061_review/{row['key']}-2020.pdf" for row in rows
                 if row["page"] == 1 and re.fullmatch(r"[a-z0-9-]+", row["key"])}
    driver = dict(engine="2020", hancom_version=VERSIONS["2020"], pdf_print_method=0,
                  pdf_output_mode=MODES["2020"][1], input_preprocess="none", pdf_page_count=1)
    for row in rows:
        source, pdf = row["input"], row["pdf"]
        if paths.get(source) != pdf or (report == CELL_PICTURE and (PurePosixPath(source).stem, row["page"])
                                       != (row["key"], 1)):
            raise ValueError("Independent one-page Print refers to a different fixture")
        yield source, pdf, row["input_sha256"], row["pdf_sha256"], None, driver


def verify_textbox_reuse(row, revision, read):
    source = relative(row["reused_input"], {".hwpx"})
    pdf = relative(row["reused_pdf"], {".pdf"})
    original_records = records(TEXTBOX_ORIGINAL, json.loads(read(revision, TEXTBOX_ORIGINAL)))
    originals = [item for item in original_records if item[0] == source or item[4] == row["job_id"]]
    if (row.get("reused_independent_print") is not True or row.get("same_input_sha256_verified") is not True
            or len(originals) != 1 or originals[0][:5] != (source, pdf, row["input_sha256"], row["pdf_sha256"], row["job_id"])):
        raise ValueError("Archived textbox alias is not bound to the original Print")
    fields = ("engine", "hancom_version", "pdf_print_method", "pdf_output_mode", "input_preprocess", "preprocess")
    if any(row.get(field) != originals[0][5].get(field) for field in fields):
        raise ValueError("Archived textbox alias changed Print conditions")
    checked_asset(read, revision, source, row["input_sha256"])
    checked_asset(read, revision, pdf, row["pdf_sha256"])


def verify_archived_hwpx_job(doc, raw, read):
    report = doc["reference_evidence"]
    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc.get("job_id")
    valid_job = job is None if report in REVIEWED_ONE_PAGE | {TOPOLOGY_PRINTS} else isinstance(job, str) and JOB.fullmatch(job)
    if (report not in REPORTS or digest(raw) != doc["reference_evidence_sha256"]
            or not valid_job):
        raise ValueError("Archived original HWPX Print report changed")
    revision = doc["reference_revision"]
    def read_companion(path):
        return read(revision, path)
    evidence = json.loads(raw)
    original_wmf = report == RASTER_INPUTS and source in WMF_INPUTS
    if report == RASTER_INPUTS and source == ITALIC_SOURCE:
        candidates = [synthetic_italic_record(evidence, read_companion)]
    elif original_wmf:
        candidates = wmf_probe_records(evidence, read_companion)
    else:
        candidates = records(report, evidence, read_companion)
    matches = [row for row in candidates if row[0] == source or (job is not None and row[4] == job)]
    if len(matches) != 1:
        raise ValueError("Expected one original HWPX Print job for this input")
    input_path, pdf_path, input_sha, pdf_sha, job_id, driver = matches[0]
    if (input_path, pdf_path, input_sha, pdf_sha, job_id) != (source, pdf, doc["source_sha256"], doc["pdf_sha256"], job):
        raise ValueError("Archived HWPX Print job refers to a different input or PDF")
    engine = driver["engine"]
    preprocessing = "not recorded" if original_wmf else "none"
    if (engine not in MODES or VERSIONS[engine] != driver["hancom_version"]
            or driver["pdf_output_mode"] != MODES[engine][1] or type(driver["pdf_print_method"]) is not int
            or driver["pdf_print_method"] != 0 or type(doc["print_method"]) is not int
            or doc["input_preprocess"] != preprocessing
            or any(driver.get(field) not in (None, "none") for field in ("input_preprocess", "preprocess"))
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"], doc["compat"])
            != (engine, VERSIONS[engine], MODES[engine][1], 0, "2024" if engine == "2024" else "2022")):
        raise ValueError("Archived HWPX Print driver or layout conditions differ")
    if report == TEXTBOX_REUSED:
        verify_textbox_reuse(driver, revision, read)
    raw_source = checked_asset(read, revision, source, input_sha)
    if original_wmf:
        verify_probe_metafiles(raw_source)
    else:
        verify_content(raw_source)
    data = checked_asset(read, revision, pdf, pdf_sha)
    import pypdfium2

    with pypdfium2.PdfDocument(data) as output:
        metadata = output.get_metadata_dict()
        creator = metadata.get("Creator", "")
        valid_creator = (re.fullmatch(r"Hwp 2020 \d+\.\d+\.\d+\.\d+", creator) if engine == "2020"
                         else creator == "Hancom PDF 1.3.0.550")
        if (len(data) != doc["pdf_bytes"] or driver.get("bytes", len(data)) != len(data) or len(output) != doc["pages"]
                or driver.get("pdf_page_count", len(output)) != len(output)
                or not valid_creator or metadata.get("Producer") != "Hancom PDF 1.3.0.550"):
            raise ValueError("Archived HWPX Print PDF size, product or page count differs")
