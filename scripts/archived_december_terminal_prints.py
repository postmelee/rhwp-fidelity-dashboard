"""Verify unchanged-original public Hancom Print receipts and the saved PDFs."""

from contextlib import closing
import json

from indexed_print import checked_asset, layout_source, print_fields


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "76c42f927d464edd9bb4c28ddf604e7ee957a68e"
VERSION = "11.0.0.9172"
MODE = "hancom2020_pdf_driver_one_up"
REPORTS = {
    "pdf/issue7642-raster-print-codec-controls-20261017/raster-picture-format-controls.hwpx":
        "mydocs/pr/assets/integration_20261208_seo_planet_mars_arc/raster-controls-print-receipt.json",
    "samples/hwp3-sample11-hwpx.hwpx":
        "mydocs/pr/assets/issue8701-direct-pdf-square/integration-print-receipt.json",
}


def matches(report, source):
    return source in REPORTS and report == REPORTS[source]


def print_conditions(source):
    if source not in REPORTS:
        raise ValueError("Unknown December terminal receipt")
    return VERSION, MODE, 0


def fields(source, report):
    entry, = [row for row in json.loads(report)["cases"] if row["input"] == source]
    engine, pages, size = print_fields(entry, "cases-v1")
    result = entry["origin"]["print_result"]
    if (engine, result["hancom_version"], result["pdf_output_mode"], result["input_preprocess"]) != (
        "2020", VERSION, MODE, "none"
    ):
        raise ValueError("The original Print driver contract differs")
    return dict(input=source, source_sha256=entry["input_sha256"], pdf=entry["pdf"],
                pdf_sha256=entry["pdf_sha256"], pages=pages, pdf_bytes=size, compat="2022",
                hancom=engine, hancom_version=VERSION, print_method=0, print_mode=MODE,
                input_preprocess="none", reference_revision=REVISION, reference_evidence=REPORTS[source])


def verify_print(document, report, read, verify_source):
    import pypdfium2

    for key, expected in fields(document["input"], report).items():
        if type(document[key]) is not type(expected) or document[key] != expected:
            raise ValueError(f"The pinned December terminal receipt differs for {key}")
    source = checked_asset(read, FIXED, document["input"], document["source_sha256"])
    saved_source = checked_asset(read, REVISION, document["input"], document["source_sha256"])
    if source != saved_source or layout_source(source, document) != "2022":
        raise ValueError("The original bytes or saved compatibility mode differs")
    verify_source(source, accept_empty_layout_field=True)
    printed = checked_asset(read, REVISION, document["pdf"], document["pdf_sha256"])
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The retained Print length differs from the terminal receipt")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            document["pages"], f"Hwp 2020 {VERSION}", "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The actual PDF does not match the engine or page count in the receipt")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                    raise ValueError("The archived Print contains a different sheet")
    return source, printed
