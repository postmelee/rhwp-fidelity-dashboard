"""Verify the one-page Hancom 2020 Print of the archived origin-marker control."""
from contextlib import closing
import json

from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "13aec302fce22bc112653673261fb83279268e7d"
SOURCE = "samples/issue2439_zero_offset_coanchored_float_exclusion.hwp"
PDF = "pdf/issue2439/issue2439_zero_offset_coanchored_float_exclusion-2020.pdf"
REPORT = "mydocs/pr/archives/pr_9324_review.md"
RECEIPTS = "mydocs/pr/assets/planet6897_stored_layout_20261123/hancom-print-receipts.json"
SOURCE_SHA256 = "fbe318ac2fb20e42612571fe384567259b4785bc0375766c122cbc31cad828ca"
PDF_SHA256 = "4cbc03d073d9231bcfe6ad59ecbff4d9693a09e103fb2430031c26d9dabe221c"
BUILD = "11.0.0.9136"
CREATOR = f"Hwp 2020 {BUILD}"
PRODUCER = "Hancom PDF 1.3.0.550"
JOB_ID = "fb423010-0368-47c4-8b45-7c506140cd56"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_conditions(source):
    if source != SOURCE:
        raise ValueError("Unknown origin marker")
    return BUILD, UNRECORDED, UNRECORDED


def fields():
    return dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                pages=1, pdf_bytes=16609, compat="2022", hancom="2020", hancom_version=BUILD,
                print_method=UNRECORDED, print_mode=UNRECORDED, input_preprocess=UNRECORDED,
                job_id=JOB_ID, reference_revision=REVISION, reference_evidence=REPORT)


def verify_print(document, report, read, verify_hwp):
    import pypdfium2

    if any(document[key] != expected for key, expected in fields().items()):
        raise ValueError("The archived origin-marker Print conditions differ")
    receipt, = [row for row in json.loads(read(REVISION, RECEIPTS)) if row["original_pr"] == 9324]
    fields_in_receipt = ("input", "input_sha256", "retained_pdf", "sha256", "comparison_pdf_sha256",
                         "job_id", "engine", "requested_engine", "bytes")
    if tuple(receipt[key] for key in fields_in_receipt) != (
        SOURCE, SOURCE_SHA256, PDF, PDF_SHA256, PDF_SHA256, JOB_ID, "2020", 2020, 16609
    ):
        raise ValueError("The source and independent Print do not match the archived job")
    locator = f"- origin-marker [원본](../../../{SOURCE}) 및 [데스크톱 한컴 Print PDF](../../../{PDF})."
    if report.decode().splitlines().count(locator) != 1:
        raise ValueError("The pinned review does not identify the exact desktop Print")
    original = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    attested = checked_asset(read, REVISION, SOURCE, SOURCE_SHA256)
    printed = checked_asset(read, REVISION, PDF, PDF_SHA256)
    if original != attested or layout_source(original, document) != document["compat"] or len(printed) != 16609:
        raise ValueError("The held source, compatibility or Print length differs")
    verify_hwp(document, original, read)
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (1, CREATOR, PRODUCER):
            raise ValueError("The independently printed PDF metadata differs")
        with closing(pdf[0]) as page:
            if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                raise ValueError("The original A4 sheet differs from its retained Print")
