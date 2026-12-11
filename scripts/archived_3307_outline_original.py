"""Verify the original HWPX and separate Hancom Print used in the #3307 comparisons."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
SOURCE = 'samples/task3307/issue3307_outline_number.hwpx'
SOURCE_SHA256 = '28a60bd05e152fd5292bdc8b75c6dbd980a04375c0d8890b752e32017fd1731d'
PDF = 'pdf/task3307/issue3307_outline_number-2020.pdf'
PDF_SHA256 = '0b176d3020e89d6a896b4efcab87bb9683298ea10b8593ad799bf99009668acb'
REVIEW = 'mydocs/pr/archives/pr_7382_review.md'
REVIEW_SHA256 = '5841283ea6b4770c61163df869da65dac7a2299ec3b68ea884c3ce6735e596f1'
JOB = 'a6b3ca58-08f3-4301-b1d9-88041be1c303'
INDEPENDENT_REVIEW = 'mydocs/pr/assets/issue_8425/README.md'
INDEPENDENT_REVIEW_SHA256 = '30fd056f3273de76b8396a79738cf4c41f7113d72701aa5073858ce129fa8939'
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REVIEW, SOURCE)


def print_engine(source):
    return "2020"


def print_conditions(source):
    return UNRECORDED, UNRECORDED, UNRECORDED


def verify_print(doc, report, read, verify_hwpx, stock_scripts):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                    reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, job_id=JOB, pdf_bytes=237518, pages=9, compat="2022")
    if any(doc.get(key) != value for key, value in expected.items()):
        raise ValueError("The #3307 original or documented Hancom conditions differ")
    if sha256(report).hexdigest() != REVIEW_SHA256 or not any(
            all(value in line for value in (SOURCE, SOURCE_SHA256, PDF, PDF_SHA256, JOB, "engine=2020"))
            for line in report.decode().splitlines()):
        raise ValueError("The archived job does not bind the #3307 input to its replacement PDF")
    attestation = checked_asset(read, FIXED, INDEPENDENT_REVIEW, INDEPENDENT_REVIEW_SHA256).decode()
    if not any("| 독립 기준 (기존, 한컴 2020 Print) |" in line and PDF in line and PDF_SHA256 in line
               for line in attestation.splitlines()):
        raise ValueError("The exact #3307 PDF is missing its independent Print attestation")

    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    verify_hwpx(source, known_script_hashes=stock_scripts, accept_empty_layout_field=True)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA256)
    if layout_source(source, doc) != doc["compat"] or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The #3307 layout or Print length changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        product = (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer"))
        if product != (9, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The #3307 Hancom product or page count changed")
        for index in range(len(pdfdoc)):
            with closing(pdfdoc[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The #3307 independent Print paper changed")
