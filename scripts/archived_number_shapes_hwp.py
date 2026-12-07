"""Authenticate the original Print pairs preserved for the HWP numbering controls."""

from pathlib import PurePosixPath

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source, save_version_metadata


REPORT = "mydocs/pr/assets/semanticist21_20261105/validation-r6/measurements.md"
REVIEW = "mydocs/pr/archives/pr_8536_review.md"
SOURCE_ROOT = "tests/fixtures/number_shapes"
PDF_ROOT = "pdf/number_shapes"
ALIAS = "tests/fixtures/note_separator/line-types.hwp"
DONOR = f"{SOURCE_ROOT}/note-formats.hwp"
ORIGIN = "394bef90f46e1f99d257f15a4f0ccb2062630dbb"
ALIAS_ORIGIN = "a738b8e78d5e3c25e4bc3055ea1f804180df50e7"
RELEASE = "12.30"
PAGES = {f"{SOURCE_ROOT}/numbering.hwp": 6, f"{SOURCE_ROOT}/numbering-wrap.hwp": 2, DONOR: 19, ALIAS: 19}


def matches(report, source):
    return report == REPORT and source in PAGES


def verify_print(doc, raw, read):
    source_path, revision = doc["input"], doc["reference_revision"]
    if not matches(doc["reference_evidence"], source_path):
        raise ValueError("Unknown HWP number-shape Print")
    alias = source_path == ALIAS
    donor = DONOR if alias else source_path
    stem = PurePosixPath(donor).stem
    donor_pdf = f"{PDF_ROOT}/{stem}-hancom-mac-12.30.pdf"
    pdf_path = "pdf/note_separator/line-types-hancom-mac-12.30.pdf" if alias else donor_pdf
    actual = tuple(doc[key] for key in ("pdf", "pages", "hancom", "hancom_version", "compat",
                                       "print_method", "print_mode", "input_preprocess"))
    if actual != (pdf_path, PAGES[source_path], "2022", RELEASE, "2022", "not recorded", "not recorded", "not recorded"):
        raise ValueError("The historical number-shape Print records a release, with patch and settings unrecorded")
    if "job_id" in doc:
        raise ValueError("A local archived number-shape Print must not claim an MCP job")

    header = f"\n### 8536-{stem}-hwp-2022\n"
    sections = raw.decode().split(header)
    if len(sections) != 2:
        raise ValueError("The original HWP Print section is missing or ambiguous")
    lines = sections[1].split("\n### ", 1)[0].splitlines()
    quoted = chr(96)
    for path, key, label in ((donor, "source_sha256", "- 원본:"), (donor_pdf, "pdf_sha256", "- 독립 Print PDF:")):
        matched = [line for line in lines if line.startswith(label) and f"[{path}]" in line
                   and f"SHA-256 {quoted}{doc[key]}{quoted}" in line]
        if len(matched) != 1:
            raise ValueError("The archived Print note does not bind the original HWP and PDF hashes")
    review = read(revision, REVIEW).decode()
    if "독립 Print PDF" not in review or donor_pdf not in review:
        raise ValueError("The reviewed source archive omits the independent Print reference")

    source = checked_asset(read, revision, source_path, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if (source != checked_asset(read, ORIGIN, donor, doc["source_sha256"])
            or pdf != checked_asset(read, ORIGIN, donor_pdf, doc["pdf_sha256"])):
        raise ValueError("The HWP and PDF differ from the original Print pair")
    if alias and (source != checked_asset(read, ALIAS_ORIGIN, ALIAS, doc["source_sha256"])
                  or pdf != checked_asset(read, ALIAS_ORIGIN, pdf_path, doc["pdf_sha256"])):
        raise ValueError("The frozen separator fixture differs from the original Print pair")
    if len(pdf) != doc["pdf_bytes"] or layout_source(source, doc) != "2022":
        raise ValueError("The archived Print size or held layout is different")
    saved_version, _ = save_version_metadata(source, ".hwp")
    if saved_version.split(" ", 1)[0] != "12.30.0.6544":
        raise ValueError("The frozen HWP save metadata does not match the reviewed original")
    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    blank["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(source, blank)

    import pypdfium2

    with pypdfium2.PdfDocument(pdf) as printed:
        producer = printed.get_metadata_value("Producer")
        if (len(printed) != PAGES[source_path] or printed.get_metadata_value("Creator")
                or not producer.startswith("macOS ") or not producer.endswith(" Quartz PDFContext")):
            raise ValueError("The original macOS Print metadata or physical page count differs")
