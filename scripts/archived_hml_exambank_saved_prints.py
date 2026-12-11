"""Validate the independent Print of the saved HWPX equation fixture."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
SOURCE = "samples/hml/exambank_math_equations_min.hwpx"
SOURCE_SHA256 = "39716b303c76ad81566217366b2aff44d614e148b3e7915f7b268b3a9cbac3d5"
PDF = "pdf/issue7642-equation-print/hml-saved-hwpx-exambank_math_equations_min-2020.pdf"
PDF_SHA256 = "e76083fe1f2c708fb361c0fb7f5e13d9d7090b7bf24e3664f388339f09f460c3"
REVIEW = "samples/hml/README.md"
REVIEW_SHA256 = "4d9e8782a2100677ca5813826eb74b3a0c01d66e3e5ab4307a7cf282b60ddb66"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REVIEW, SOURCE)


def print_engine(source):
    return "2020"


def print_conditions(source):
    return "11.0.0.9136", "hancom2020_pdf_driver_one_up", 0


def verify_print(doc, report, read, verify_hwpx):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                    reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, pdf_bytes=28804, pages=1, compat="2022")
    if any(doc.get(key) != value for key, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The frozen saved HWPX or one-up Print conditions differ")
    note = report.decode()
    if (sha256(report).hexdigest() != REVIEW_SHA256 or not all(value in note for value in (
            "각 저장본을 engine 2020", version, mode, "pdf_print_method=0"))
            or not any("exambank_math_equations_min.hwpx" in line and SOURCE_SHA256 in line
                       for line in note.splitlines())
            or not any("| HWPX |" in line and PDF in line and PDF_SHA256 in line for line in note.splitlines())):
        raise ValueError("The review no longer binds the saved HWPX to its own 2020 Print")
    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA256)
    verify_hwpx(source, accept_empty_layout_field=True)
    if layout_source(source, doc) != doc["compat"] or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The saved layout or independent Print length changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        product = (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer"))
        if product != (1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The Hancom product or page count changed")
        with closing(pdfdoc[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The independent Print paper changed")
