"""Verify the two archived one-page Prints of the exact picture fixtures."""

from contextlib import closing
from pathlib import PurePosixPath

from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
FOLDER = "tests/fixtures/issue7445_picture_source_frame"
REPORT = f"{FOLDER}/README.md"
CONDITIONS = ("not recorded", "not recorded", 0)
ORIGINALS = {
    f"{FOLDER}/public-picture-outlines.hwpx": (
        "b352bae1c818f19c0a44fec71495d8c5dc560a243f3d73c69b430a20c64d4227",
        "482da4c3708c454b8620a8f04fb983f727b93b18207979ecc7b0394fd4f1505b",
        "d696eebd-b7c0-4a57-9e99-e4de52b92a6d",
    ),
    f"{FOLDER}/nested-picture-border.hwpx": (
        "1a9b4dcd251dff00f391cb47901d041339ef435da6b335335fa4386f110ef53c",
        "27fd0067584e8cf17dd5dbcb86b3e49f8c1a310ea93c21b452f0027c61dded11",
        "0fd921fd-f573-4427-b3d9-a7a64d72bd70",
    ),
}


def matches(report, source):
    return report == REPORT and source in ORIGINALS


def print_conditions(source):
    if source not in ORIGINALS:
        raise ValueError("The picture fixture is outside the two archived Print originals")
    return CONDITIONS


def verify_print(document, report, read, verify_source):
    import pypdfium2

    source = document["input"]
    source_sha, pdf_sha, job = ORIGINALS[source]
    name = PurePosixPath(source)
    pdf_path = f"pdf/issue7445-{name.stem}-20261021-2020.pdf"
    version, mode, method = print_conditions(source)
    fields = dict(input=source, source_sha256=source_sha, pdf=pdf_path, pdf_sha256=pdf_sha, pages=1,
                  compat="2022", hancom="2020", hancom_version=version, print_mode=mode, print_method=method,
                  input_preprocess="not recorded", job_id=job, reference_revision=FIXED, reference_evidence=REPORT)
    if any(document.get(key) != value for key, value in fields.items()):
        raise ValueError("The archived picture Print identity or conditions changed")
    statements = (
        f"| `{name.name}` | `{source_sha}` | [2020 Print](../../../{pdf_path}) |",
        f"`{job}`",
        "독립 기준은 각 입력 자체의 Hancom2020 Print, timeout1800/PrintMethod0이다.",
    )
    decoded = report.decode()
    if any(decoded.count(statement) != 1 for statement in statements):
        raise ValueError("The receipt no longer links this exact input and Print PDF")
    raw = checked_asset(read, FIXED, source, source_sha)
    if layout_source(raw, document) != document["compat"]:
        raise ValueError("The archived picture source has a different layout generation")
    verify_source(raw, accept_empty_layout_field=True)
    printed = checked_asset(read, FIXED, pdf_path, pdf_sha)
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The archived picture Print byte count changed")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The archived picture Print metadata changed")
        with closing(pdf[0]) as page:
            if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                raise ValueError("The original A4 sheet does not match the retained picture Print")
