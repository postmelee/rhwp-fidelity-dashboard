"""Verify the independent one-page Prints of the two exact synthetic HWP fixtures."""

from contextlib import closing
from pathlib import PurePosixPath

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REPORT = "tests/fixtures/pr7468/README.md"
CONDITIONS = ("11.0.0.9136", "hancom2020_pdf_driver_one_up", 0)
ORIGINALS = {
    "tests/fixtures/pr7468/deleted.hwp": (
        "fbc3d8703b785432882562133d80dfebf80762ab4fd5f8d78a5b06bda1e0d686",
        "1df77f19d934463b4410bedc7b91bae8716d6ea01059297fce50634767ad67d2",
        "aaf381fa-2385-4ebc-80c0-f71e25e90635",
    ),
    "tests/fixtures/pr7468/edited.hwp": (
        "ccfe2eb35dacdc84dd8340b156d6dc00beb6192cfae80bf13147f27241ce7858",
        "e189dd73ce3bc7b1bc9022f756d5af209640daf526e52d1f18c81c4a7bc03aab",
        "5c2ac960-023b-4326-a339-5343dd57bfc7",
    ),
}


def matches(report, source):
    return report == REPORT and source in ORIGINALS


def print_conditions(source):
    if source not in ORIGINALS:
        raise ValueError("The archived Print source is outside the reviewed pair")
    return CONDITIONS


def verify_print(document, report, read):
    import pypdfium2

    source = document["input"]
    source_sha, pdf_sha, job = ORIGINALS[source]
    name = PurePosixPath(source)
    pdf_path = f"pdf/pr7468-{name.stem}-print-2020.pdf"
    version, mode, method = print_conditions(source)
    fields = dict(input=source, source_sha256=source_sha, pdf=pdf_path, pdf_sha256=pdf_sha, pages=1,
                  compat="2022", hancom="2020", hancom_version=version, print_mode=mode,
                  print_method=method, input_preprocess="not recorded", job_id=job,
                  reference_revision=FIXED, reference_evidence=REPORT)
    if any(document.get(key) != value for key, value in fields.items()):
        raise ValueError("The synthetic fixture Print identity or conditions changed")
    statements = (
        f"| {name.name} | `{source_sha}` | `{job}` |",
        f"- {name.stem}: `{pdf_sha}`",
        "각 HWP를 독립 한컴 Print로 변환했고 `pdf_print_method=0`,",
        "`pdf_output_mode=hancom2020_pdf_driver_one_up`, 한컴 `11.0.0.9136`을 확인했습니다.",
    )
    decoded = report.decode()
    if any(decoded.count(statement) != 1 for statement in statements):
        raise ValueError("The archived receipt does not attest the exact original Print")
    raw = checked_asset(read, FIXED, source, source_sha)
    if layout_source(raw, document) != document["compat"]:
        raise ValueError("The fixed source has a different layout generation")
    defaults = {stream: read(FIXED, f"src/parser/hwpx/blank2010_assets/{asset}")
                for stream, asset in BLANK_STREAMS.items()}
    verify_self_contained_hwp(raw, defaults)
    printed = checked_asset(read, FIXED, pdf_path, pdf_sha)
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The retained Print byte count changed")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The retained Hancom Print metadata changed")
        with closing(pdf[0]) as page:
            if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The original A4 sheet differs from the retained Print")
