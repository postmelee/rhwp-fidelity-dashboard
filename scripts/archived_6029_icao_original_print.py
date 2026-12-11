"""Validate the frozen ICAO HWPX and its documented Hancom 2024 Print."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVIEW = "mydocs/pr/assets/planet6897_20261103/direct-reading-current.md"
REVIEW_SHA256 = "084b51e1c0b6902ece3f397f75db356cb31107fa714f715d509c0f69a01082ff"
SOURCE = "samples/issue6029/3200477_icao_procedure.hwpx"
SOURCE_SHA256 = "d3fb34289a9a49315510a70166aa4451a11e71eb79c7ac129fdf9da6426f75a2"
PDF = "pdf/issue6029-3200477_icao_procedure-2024.pdf"
PDF_SHA256 = "75ce9ab871a588ecbc8bd07d3ca05a61a8c4f70c2487cd66983b70f950d6d1d0"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REVIEW, SOURCE)


def print_engine(source):
    return "2024"


def print_conditions(source):
    return "13.0.0.3901", "frame_print_to_pdf_ex_one_up", 0


def verify_print(doc, report, read, verify_hwpx):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                    reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, pdf_bytes=89029, pages=1, compat="2022")
    if any(doc.get(name) != value for name, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The original, Hancom Print or renderer layout condition differs")
    if sha256(report).hexdigest() != REVIEW_SHA256 or not any(
            SOURCE.encode() in line and PDF.encode() in line for line in report.splitlines()):
        raise ValueError("The original Print review no longer ties this HWPX to its PDF")
    original = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA256)
    if layout_source(original, doc) != doc["compat"] or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The original layout or PDF length changed")
    verify_hwpx(original, accept_empty_layout_field=True)
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        product = (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer"))
        if product != (1, "Hancom PDF 1.3.0.550", "Hancom PDF 1.3.0.550"):
            raise ValueError("The Hancom product or page count changed")
        with closing(pdfdoc[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The print paper conditions changed")
