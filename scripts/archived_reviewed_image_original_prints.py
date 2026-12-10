"""Verify archived independent Hancom 2024 Prints for two frozen image controls."""

from contextlib import closing
import json

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "76c42f927d464edd9bb4c28ddf604e7ee957a68e"
SVG = "samples/issue3460/svg_picture_repro.hwpx"
PICTURE = "samples/pic2.hwp"
REPORTS = {
    SVG: "mydocs/pr/assets/integration_20261209_edit_sample10/claim-comparison.json",
    PICTURE: "mydocs/pr/assets/integration_20261208_seo_planet_mars_arc/claims/index.json",
}
REVIEW = {
    SVG: ("mydocs/pr/archives/pr_10101_review.md", "cd438ff249e323c2b40c2ca952a00fba2f1c992932602f55cc8d7902cce3e220"),
    PICTURE: ("mydocs/pr/archives/pr_10049_review.md", "4d683009b384a03e9d774970e56ca34607e00ef46ca4512c0546946b6dd4aeeb"),
}
UNRECORDED = "not recorded"


def matches(report, source):
    return source in REPORTS and REPORTS[source] == report


def print_conditions(source):
    return ("13.0.0.3457" if source == PICTURE else UNRECORDED), UNRECORDED, UNRECORDED


def print_engine(source):
    if source not in REPORTS:
        raise ValueError("Unknown image-control Print")
    return "2024"


def fields(source, raw):
    report = json.loads(raw)
    if source == SVG:
        row = report["reviews"]["10101"]
        if row["input"]["path"] != SVG or set(row["outputs"]) != {"native", "wasm"}:
            raise ValueError("The three-page source differs from its review")
        pdf = row["reference_pdf"]
        original, reference, digest, pages = row["input"]["sha256"], pdf["path"], pdf["sha256"], row["page_count"]
        size = pdf["bytes"]
    else:
        reference = "pdf/pic2-2022.pdf"
        rows = [row for row in report if row.get("input") == PICTURE and row.get("reference_pdf") == reference
                and row.get("key") == ["pic2-2022", "native", "png"]]
        row, = rows
        original, digest, pages = row["input_sha256"], row["pdf_sha256"], row["pages"]
        size = 324453
    version, mode, method = print_conditions(source)
    return dict(input=source, source_sha256=original, pdf=reference, pdf_sha256=digest, pdf_bytes=size,
                pages=pages, compat="2024", hancom="2024", hancom_version=version, print_method=method,
                print_mode=mode, input_preprocess=UNRECORDED, reference_revision=REVISION,
                reference_evidence=REPORTS[source])


def verify_print(document, raw, read, verify_hwpx):
    import pypdfium2

    source = document["input"]
    if any(document[key] != value for key, value in fields(source, raw).items()):
        raise ValueError("The independent image-control Print differs from the archived pair")
    note = checked_asset(read, REVISION, *REVIEW[source]).decode()
    print_attestation = "한컴 인쇄본 대조" if source == SVG else "Hancom PDF 인쇄본을 사용했다"
    reviewed_name = source if source == SVG else "pic2.hwp"
    if reviewed_name not in note or print_attestation not in note:
        raise ValueError("The immutable review does not establish independent Hancom Print")
    original = checked_asset(read, FIXED, source, document["source_sha256"])
    saved = checked_asset(read, REVISION, source, document["source_sha256"])
    if original != saved or layout_source(original, document) != "2024":
        raise ValueError("The original source or save profile differs")
    if source == SVG:
        verify_hwpx(original, accept_empty_layout_field=True)
    else:
        default_streams = {name: read(FIXED, f"src/parser/hwpx/blank2010_assets/{asset}")
                           for name, asset in BLANK_STREAMS.items()}
        default_streams["DocOptions/_LinkDoc"] = bytes(524)
        verify_self_contained_hwp(original, default_streams)
    printed = checked_asset(read, REVISION, document["pdf"], document["pdf_sha256"])
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The archived Print byte count differs")
    creator = "Hwp 2024 13.0.0.3457" if source == PICTURE else "Hwp 2024 0.0.0.0"
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            document["pages"], creator, "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The archived Print page count or creator differs")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                    raise ValueError("The physical Print does not match the A4 sheet profile")
    return original, printed
