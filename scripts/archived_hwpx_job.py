"""Validate original HWPX job records preserved as public JSON."""

import json
from pathlib import PurePosixPath
import posixpath
import re

from core import digest
from indexed_print import JOB, MODES, checked_asset, relative
from recovered_print_tables import verify_content


ARCHIVE_KIND = "archived-original-hwpx-job-v1"
CAPTIONS = "mydocs/pr/assets/caption_autonumber_projection_20261021/provenance.json"
NESTED = "mydocs/pr/assets/pr8300-maintainer-20261101/print-execution.json"
PALETTE = "mydocs/pr/assets/issue_8160/palette-reference-refresh.json"
LEGAL = "mydocs/pr/assets/integration_open_prs_20261120/official-print-references.json"
LEGAL_INPUT = "mydocs/pr/assets/legal_hwpx_cellsz_host_line/input/jongbu_law.hwpx"
SIDECARS = {
    "pdf/issue8513/textbox_floating_table_following_control-2020.provenance.json",
    "pdf/issue8513/textbox_floating_table_offset-2020.provenance.json",
    "pdf/issue8579/partial_table_following_text-2020.provenance.json",
    "pdf/issue8584/short_row_grid_r21-2024.provenance.json",
    "pdf/issue8584/short_row_grid_r4-2024.provenance.json",
}
REPORTS = {CAPTIONS, NESTED, PALETTE, LEGAL} | SIDECARS
VERSIONS = {"2020": "11.0.0.9136", "2024": "13.0.0.3901"}


def records(report, evidence):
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
    elif (report in SIDECARS and evidence["status"] == "succeeded"
          and evidence["engine"] == evidence["result"]["engine"]):
        yield (evidence["input"], report.removesuffix(".provenance.json") + ".pdf", evidence["input_sha256"],
               evidence["pdf_sha256"], evidence["job_id"], evidence["result"])


def verify_archived_hwpx_job(doc, raw, read):
    import pypdfium2

    report = doc["reference_evidence"]
    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc["job_id"]
    if (report not in REPORTS or digest(raw) != doc["reference_evidence_sha256"]
            or not isinstance(job, str) or not JOB.fullmatch(job)):
        raise ValueError("Archived original HWPX Print report changed")
    matches = [row for row in records(report, json.loads(raw)) if row[0] == source or row[4] == job]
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
    revision = doc["reference_revision"]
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
