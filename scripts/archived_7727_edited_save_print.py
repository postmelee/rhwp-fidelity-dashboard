"""Verify the original HWP and HWPX bound to the #7727 maintainer review."""

from contextlib import closing
from hashlib import sha256
import json

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
FOLDER = "mydocs/pr/assets/issues7727_7732_20261114/final-1123f322/edited-save-print"
REPORT = f"{FOLDER}/independent-print-receipts.json"
JOBS = {"hwp": "cdcdae80-619b-4296-b43a-0a121f00faaa",
        "hwpx": "7a2bc452-42a6-4f4d-be21-4a233768366a"}
ORIGINALS = {f"tests/fixtures/issue7727/edited-right-tab-two-saves.{kind}": kind for kind in JOBS}
SCRIPTS = {
    "Scripts/headerScripts.js": "f23abe459e32a899af2081e05752afe193fb00489405be94799b3658b7d5688f",
    "Scripts/sourceScripts.js": "5d7a68005602c589c8d272d040c6bf7a1054d394b871f9cb0e515b60fc690e99",
}
PREPROCESS = "scripts_disabled"
BUILD = "11.0.0.9136"
MODE = "not recorded"


def matches(report, source):
    return report == REPORT and source in ORIGINALS


def print_conditions(source):
    if source not in ORIGINALS:
        raise ValueError("Unknown edited-save fixture")
    return BUILD, MODE, 0


def verify_print(row, report, read, verify_hwpx, verify_factory_hwp):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unexpected edited-save reference")
    kind = ORIGINALS[source]
    pdf = f"pdf/issue7727/edited-right-tab-two-saves-{kind}-2020.pdf"
    fields = ("reference_revision", "reference_evidence_sha256", "pdf", "pages", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "job_id", "compat")
    expected = (FIXED, sha256(report).hexdigest(), pdf, 1, "2020", BUILD, MODE, 0, PREPROCESS, JOBS[kind], "2022")
    if tuple(row.get(field) for field in fields) != expected or type(row.get("print_method")) is not int:
        raise ValueError("Unexpected edited-save conditions")

    receipts = json.loads(report)["receipts"]
    receipt, = (entry for entry in receipts if entry["job_id"] == JOBS[kind])
    required = ("status", "engine", "engine_profile", "hancom_version", "pdf_page_count",
                "input_preprocess", "pdf_print_method")
    if tuple(receipt.get(key) for key in required) != ("success", "2020", "2020", BUILD, 1, PREPROCESS, 0):
        raise ValueError("Unexpected archived edited-save receipt")
    namespace = json.loads(read(FIXED, f"{FOLDER}/namespace-control.json"))
    if namespace["normal_prefix_export_print"]["job_id"] != JOBS["hwpx"] or len(receipts) != len(JOBS):
        raise ValueError("The edited-save receipts are assigned to different inputs")

    files = {item["committed_path"]: item for item in json.loads(read(FIXED, f"{FOLDER}/committed-files.json"))}
    review = json.loads(read(FIXED, f"{FOLDER}/validation.json"))["cases"]
    scores = {item["key"]: item for item in review}
    for backend in ("native", "wasm"):
        score = scores[f"{kind}-{backend}"]
        if (score["input_sha256"], score["pdf_sha256"], score["pages"]) != (
                row["source_sha256"], row["pdf_sha256"], row["pages"]):
            raise ValueError("The archived review measured a different source or printout")
    original = checked_asset(read, FIXED, source, row["source_sha256"])
    printout = checked_asset(read, FIXED, pdf, row["pdf_sha256"])
    if (files[source]["sha256"], files[source]["bytes"], files[pdf]["sha256"], files[pdf]["bytes"]) != (
            row["source_sha256"], len(original), row["pdf_sha256"], len(printout)):
        raise ValueError("The exported fixture or printout differs from its committed record")
    if len(printout) != row["pdf_bytes"] or layout_source(original, row) != row["compat"]:
        raise ValueError("The edited-save printout or original layout differs")
    if kind == "hwp":
        verify_factory_hwp(row, original, read)
    else:
        verify_hwpx(original, known_script_hashes=SCRIPTS, accept_empty_layout_field=True)

    with pypdfium2.PdfDocument(printout) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                row["pages"], "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("Unexpected edited-save PDF origin")
        with closing(document[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                raise ValueError("The archived edited-save PDF uses a different physical sheet")
