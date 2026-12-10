"""Verify the exact sixty-six-sheet independent Print of the original task2097 HWPX."""
from contextlib import closing

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "13aec302fce22bc112653673261fb83279268e7d"
GENERATION = "630a59867293e065a1285d3de6515fe25d87fd04"
SOURCE = "samples/task2097/75544_pii_bunseok.hwpx"
PDF = "pdf/task2097/75544_pii_bunseok-hwpx-2020.pdf"
REPORT = "mydocs/pr/assets/issue7445/completed-20261009/stage51-pii-two-frame-20261022/verification.md"
PROFILE = "tools/oracle_pdf_selection.py"
SOURCE_SHA256 = "f429768ec02e5a849d08c06678cbee029fdc8618ca9e2bdcdbba485087fe71f1"
PDF_SHA256 = "0fef38f44b3825f1c97869c2720112536504eaf30cec2a2d2af6d4399ffe8770"
CREATOR = "Hwp 2022 0.0.0.0"
PRODUCER = "Hancom PDF 1.3.0.550"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_conditions(source):
    if source != SOURCE:
        raise ValueError("Unknown archived task2097 source")
    return UNRECORDED, UNRECORDED, UNRECORDED


def fields():
    return dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                pages=66, pdf_bytes=777176, compat="2022", hancom="2020", hancom_version=UNRECORDED,
                print_method=UNRECORDED, print_mode=UNRECORDED, input_preprocess=UNRECORDED,
                reference_revision=REVISION, reference_evidence=REPORT)


def verify_print(document, report, read, verify_hwpx):
    import pypdfium2

    if any(document[key] != expected for key, expected in fields().items()):
        raise ValueError("The archived task2097 Print conditions differ")
    attestation = f"- 입력 `{SOURCE}`: `{SOURCE_SHA256}`.\n- 독립 한컴 2020 Print `{PDF}`: `{PDF_SHA256}`."
    report_text = report.decode()
    if report_text.count(attestation) != 1 or "후보 전 66쪽을 새로 출력했다" not in report_text:
        raise ValueError("The pinned report does not identify the original and independent sixty-six-page Print")
    # The historical generator explicitly describes the 2020 engine as an HOffice120 compatibility profile.
    # Creator metadata identifies the producer family and does not establish the installed build.
    if "HOffice120 호환 profile(2020)" not in read(GENERATION, PROFILE).decode():
        raise ValueError("The archived printer profile no longer explains the Creator metadata")
    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    for revision in (GENERATION, REVISION):
        if source != checked_asset(read, revision, SOURCE, SOURCE_SHA256):
            raise ValueError("The original differs from the archived printer's exact input")
    if layout_source(source, document) != "2022":
        raise ValueError("The recorded saved-layout profile differs")
    verify_hwpx(source, accept_empty_layout_field=True)
    geometry, = original_geometry(source)
    printed = checked_asset(read, GENERATION, PDF, PDF_SHA256)
    if printed != checked_asset(read, REVISION, PDF, PDF_SHA256) or len(printed) != document["pdf_bytes"]:
        raise ValueError("The retained generation and reviewed Print disagree")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (66, CREATOR, PRODUCER):
            raise ValueError("The archived Print metadata differs")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_mediabox() != page.get_cropbox()
                        or any(abs(actual - expected) > 1 for actual, expected in zip(page.get_size(), geometry, strict=True))):
                    raise ValueError("An archived Print sheet differs from the original paper")
