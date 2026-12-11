"""Verify the four archived Hancom Print originals from pull request #9167."""

from contextlib import closing
from hashlib import sha256
import json

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
DIRECTORY = "mydocs/pr/assets/open9_integration_20261119"
REPORT = f"{DIRECTORY}/visual-inputs.json"
PDF_CHECK = f"{DIRECTORY}/claim-pdfinfo.json"
REVIEW = "mydocs/pr/archives/pr_9167_review.md"
ORIGINALS = {f"samples/issue9014/footnote-{lines}-lines.hwpx": (lines, pages)
             for lines, pages in ((30, 2), (45, 2), (60, 3), (100, 4))}
PRODUCER = "Hancom PDF 1.3.0.550"
CREATOR = "Hwp 2020 0.0.0.0"
PREPROCESS = "not recorded"


def matches(report, source):
    return report == REPORT and source in ORIGINALS


def print_conditions(source):
    if source not in ORIGINALS:
        raise ValueError("Unknown footnote original")
    # The #9167 Print description identifies this installed build and one-up driver.
    return "11.0.0.9136", "hancom2020_pdf_driver_one_up", "not recorded"


def held_pair(source, report, pdf_check, review):
    lines, pages = ORIGINALS[source]
    pdf = f"pdf/issue9014/footnote-{lines}-lines-2020.pdf"
    pair, = [row for row in json.loads(report) if row["pr"] == 9167 and row["source"] == source]
    checked, = [row for row in json.loads(pdf_check) if row["path"] == pdf]
    meta = {"Creator": CREATOR, "Producer": PRODUCER, "Pages": str(pages), "Page size": "595 x 841 pts (A4)"}
    if (pair["case"], pair["path"], pair["sha256"], pair["meta"], checked["meta"]) != (
            f"footnote-l{lines}", pdf, checked["sha256"], meta, meta):
        raise ValueError("The footnote Print inventory or metadata differs")
    reviewed = (f"[footnote-l{lines} 원본](../../../{source}) · [한컴 Print](../../../{pdf})")
    if reviewed not in review.decode():
        raise ValueError("The archived review names a different independent printout")
    return dict(pdf=pdf, pages=pages, source_sha256=pair["source_sha256"], pdf_sha256=pair["sha256"])


def verify_print(row, report, read, verify_hwpx):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unknown footnote Print receipt")
    fields = ("reference_revision", "reference_evidence_sha256", "hancom", "hancom_version", "print_mode",
              "print_method", "input_preprocess", "compat")
    expected = (FIXED, sha256(report).hexdigest(), "2020", *print_conditions(source), PREPROCESS, "2022")
    pair = held_pair(source, report, read(FIXED, PDF_CHECK), read(FIXED, REVIEW))
    if tuple(row.get(key) for key in fields) != expected or any(row.get(key) != value for key, value in pair.items()):
        raise ValueError("Expected a matching independently printed footnote original")
    original = checked_asset(read, FIXED, source, row["source_sha256"])
    printout = checked_asset(read, FIXED, row["pdf"], row["pdf_sha256"])
    if len(printout) != row["pdf_bytes"] or layout_source(original, row) != row["compat"]:
        raise ValueError("The footnote layout or PDF length differs")
    verify_hwpx(original, accept_empty_layout_field=True)
    with pypdfium2.PdfDocument(printout) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                row["pages"], CREATOR, PRODUCER):
            raise ValueError("The footnote PDF producer or physical page count differs")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The footnote PDF uses a different physical sheet")
