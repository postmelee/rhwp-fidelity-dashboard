"""Verify the eighteen-page independent Print of the original row-break HWP."""
from contextlib import closing

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "13aec302fce22bc112653673261fb83279268e7d"
SOURCE = "samples/rowbreak-problem-pages.hwp"
PDF = "pdf/rowbreak-problem-pages-hwp-2024.pdf"
REPORT = "mydocs/pr/assets/semanticist21_20261019/mixed_opening_frame/README.md"
SOURCE_SHA256 = "10b6ab6548610e18c82ba78a1c844a00107fedbb28c195cb05e6fd20626d33ed"
PDF_SHA256 = "2c49bda9cc21dc8b93b554d2607da241dd7e894657eb308ed823e7d44654e85c"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_conditions(source):
    if source != SOURCE:
        raise ValueError("Unknown archived row-break source")
    return UNRECORDED, UNRECORDED, UNRECORDED


def print_engine(source):
    if source != SOURCE:
        raise ValueError("Unknown archived row-break source")
    return "2024"


def fields():
    return dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                pages=18, pdf_bytes=1056768, compat="2024", hancom="2024", hancom_version=UNRECORDED,
                print_method=UNRECORDED, print_mode=UNRECORDED, input_preprocess=UNRECORDED,
                reference_revision=REVISION, reference_evidence=REPORT)


def verify_print(document, report, read):
    import pypdfium2

    if any(document[key] != expected for key, expected in fields().items()):
        raise ValueError("The row-break Print conditions differ from the archived source")
    attestation = (
        f"- 입력: [rowbreak-problem-pages.hwp](../../../../../{SOURCE})\n"
        f"- 독립 한컴 Print: [rowbreak-problem-pages-hwp-2024.pdf](../../../../../{PDF}), 전 18쪽\n"
        f"- 입력 SHA-256: `{SOURCE_SHA256}`\n"
        f"- PDF SHA-256: `{PDF_SHA256}`"
    )
    if report.decode().count(attestation) != 1:
        raise ValueError("The pinned rendering report does not identify this exact independent Print")
    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    if source != checked_asset(read, REVISION, SOURCE, SOURCE_SHA256) or layout_source(source, document) != "2024":
        raise ValueError("The archived source or its layout lane differs")
    blank = {stream: read(FIXED, f"src/parser/hwpx/blank2010_assets/{asset}") for stream, asset in BLANK_STREAMS.items()}
    blank["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(source, blank)
    printed = checked_asset(read, REVISION, PDF, PDF_SHA256)
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The retained Print length differs")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            18, "Hwp 2024 0.0.0.0", "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The original Print metadata does not match the retained PDF")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                    raise ValueError("The original A4 sheets differ from the retained Print")
