"""Validate original HWPX job records preserved as public JSON."""

import json
from pathlib import PurePosixPath
import posixpath
import re

from core import digest
from diagnostic_print_contract import ITALIC_SOURCE, RASTER_INPUTS, STORED_TITLE, raster_records, synthetic_italic_record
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
SIDECARS = {
    "pdf/issue8513/textbox_floating_table_following_control-2020.provenance.json",
    "pdf/issue8513/textbox_floating_table_offset-2020.provenance.json",
    "pdf/issue8579/partial_table_following_text-2020.provenance.json",
    "pdf/issue8584/short_row_grid_r21-2024.provenance.json",
    "pdf/issue8584/short_row_grid_r4-2024.provenance.json",
}
REPORTS = {CAPTIONS, NESTED, PALETTE, LEGAL, TEXTBOX_ORIGINAL, TEXTBOX_REUSED, TALL_LINES, RASTER_INPUTS, STORED_TITLE,
           STORED_TAIL, CONFLICT_PRINTS, TOPOLOGY_PRINTS, APPROVAL_PRINT} | SIDECARS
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
    elif (report in SIDECARS and evidence["status"] == "succeeded"
          and evidence["engine"] == evidence["result"]["engine"]):
        yield (evidence["input"], report.removesuffix(".provenance.json") + ".pdf", evidence["input_sha256"],
               evidence["pdf_sha256"], evidence["job_id"], evidence["result"])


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
    import pypdfium2

    report = doc["reference_evidence"]
    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc.get("job_id")
    valid_job = job is None if report == TOPOLOGY_PRINTS else isinstance(job, str) and JOB.fullmatch(job)
    if (report not in REPORTS or digest(raw) != doc["reference_evidence_sha256"]
            or not valid_job):
        raise ValueError("Archived original HWPX Print report changed")
    revision = doc["reference_revision"]
    def read_companion(path):
        return read(revision, path)
    evidence = json.loads(raw)
    if report == RASTER_INPUTS and source == ITALIC_SOURCE:
        candidates = [synthetic_italic_record(evidence, read_companion)]
    else:
        candidates = records(report, evidence, read_companion)
    matches = [row for row in candidates if row[0] == source or (job is not None and row[4] == job)]
    if len(matches) != 1:
        raise ValueError("Expected one original HWPX Print job for this input")
    input_path, pdf_path, input_sha, pdf_sha, job_id, driver = matches[0]
    if (input_path, pdf_path, input_sha, pdf_sha, job_id) != (source, pdf, doc["source_sha256"], doc["pdf_sha256"], job):
        raise ValueError("Archived HWPX Print job refers to a different input or PDF")
    engine = driver["engine"]
    if (engine not in MODES or VERSIONS[engine] != driver["hancom_version"]
            or driver["pdf_output_mode"] != MODES[engine][1] or type(driver["pdf_print_method"]) is not int
            or driver["pdf_print_method"] != 0 or doc["input_preprocess"] != "none"
            or any(driver.get(field) not in (None, "none") for field in ("input_preprocess", "preprocess"))
            or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"], doc["compat"])
            != (engine, VERSIONS[engine], MODES[engine][1], 0, "2024" if engine == "2024" else "2022")):
        raise ValueError("Archived HWPX Print driver or layout conditions differ")
    if report == TEXTBOX_REUSED:
        verify_textbox_reuse(driver, revision, read)
    verify_content(checked_asset(read, revision, source, input_sha))
    data = checked_asset(read, revision, pdf, pdf_sha)
    with pypdfium2.PdfDocument(data) as output:
        metadata = output.get_metadata_dict()
        creator = metadata.get("Creator", "")
        valid_creator = (re.fullmatch(r"Hwp 2020 \d+\.\d+\.\d+\.\d+", creator) if engine == "2020"
                         else creator == "Hancom PDF 1.3.0.550")
        if (len(data) != doc["pdf_bytes"] or driver.get("bytes", len(data)) != len(data) or len(output) != doc["pages"]
                or driver.get("pdf_page_count", len(output)) != len(output)
                or not valid_creator or metadata.get("Producer") != "Hancom PDF 1.3.0.550"):
            raise ValueError("Archived HWPX Print PDF size, product or page count differs")
