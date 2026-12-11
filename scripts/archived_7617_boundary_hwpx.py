"""Verify the independent Hancom Print recovered for the #7617 boundary HWPX."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
SOURCE = "samples/float_push_spacing_before/float_push_spacing_before_boundaries.hwpx"
SOURCE_SHA256 = "a6ea57f3006f4ff66299d525899ecdd5b6973a53be8b064ec9489c2461523d2f"
PDF = "pdf/float_push_spacing_before/float_push_spacing_before_boundaries-hwpx-2020.pdf"
PDF_SHA256 = "d92e138dd6e147dd223acd205cad9cc008b51b2a0ec633dcc3b0ad49f57766b9"
REVIEW = "mydocs/pr/archives/pr_7617_review.md"
REVIEW_SHA256 = "af36b38f36c0cb05bc3b25f2a7a10708dd3f216db8dc5e6d65b364f9fd88a2e6"
JOB = "3c027504-500b-4010-9e03-fde6485d69e5"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REVIEW, SOURCE)


def print_engine(source):
    return "2020"


def print_conditions(source):
    return UNRECORDED, "hancom2020_pdf_driver_one_up", 0


def verify_print(doc, report, read, verify_hwpx):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                    reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, job_id=JOB, pdf_bytes=29033, pages=4, compat="2022")
    if any(doc.get(key) != value for key, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The #7617 boundary HWPX or independent Print conditions differ")

    if sha256(report).hexdigest() != REVIEW_SHA256:
        raise ValueError("The #7617 review differs from the frozen archive")
    _, separator, section = report.decode().partition("삭제된 HWPX Print 실행 증거는")
    attestation = section.split("\n### ", 1)[0]
    if not separator or not all(token in attestation for token in (
            SOURCE_SHA256, PDF, PDF_SHA256, JOB, "engine2020", "pdf_print_method=0", mode, "4쪽")):
        raise ValueError("The review does not bind the boundary HWPX to this Print job")

    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA256)
    verify_hwpx(source, accept_empty_layout_field=True)
    if layout_source(source, doc) != doc["compat"] or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The boundary HWPX layout or Print length changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        metadata = (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer"))
        if metadata != (4, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The #7617 Hancom product or page count changed")
        for index in range(len(pdfdoc)):
            with closing(pdfdoc[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The #7617 independent Print paper changed")
