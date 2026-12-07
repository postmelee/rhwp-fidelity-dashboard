"""Bind the original 52-page scattered-table HWP to its separately archived Print."""

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source


INPUT = "samples/table_scattered_header_rowbreak.hwp"
PDF = "pdf/table_scattered_header_rowbreak-2024.pdf"
REPORT = "mydocs/pr/assets/semanticist21-20261008/ci-correction-v459/README.md"
ORIGINAL_PAIR = "36eca22e7d1c369bdd5e19fd30287b4792e2c031"
PAGES = 52


def matches(report, source):
    return (report, source) == (REPORT, INPUT)


def verify_print(doc, raw, read):
    keys = ("pdf", "hancom", "hancom_version", "compat", "pages", "print_method", "print_mode", "input_preprocess")
    expected = (PDF, "2024", "13.0.0.3622", "2024", PAGES, "not recorded", "not recorded", "not recorded")
    if (not matches(doc["reference_evidence"], doc["input"])
            or tuple(doc[key] for key in keys) != expected or "job_id" in doc):
        raise ValueError("The registered scattered-table Print conditions differ")
    statement = f"HWP 입력은 `{INPUT}`, 독립 Print는 `{PDF}`이며 compat2024를 사용한다."
    if " ".join(raw.decode().split()).count(statement) != 1:
        raise ValueError("The author did not identify this independent HWP Print")

    revision = doc["reference_revision"]
    source = checked_asset(read, revision, INPUT, doc["source_sha256"])
    reference = checked_asset(read, revision, PDF, doc["pdf_sha256"])
    if (source != checked_asset(read, ORIGINAL_PAIR, INPUT, doc["source_sha256"])
            or reference != checked_asset(read, ORIGINAL_PAIR, PDF, doc["pdf_sha256"])
            or layout_source(source, doc) != "2024"):
        raise ValueError("The frozen HWP and Print differ from the version committed together")
    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    blank["DocOptions/_LinkDoc"] = bytes(524)
    verify_self_contained_hwp(source, blank)

    import pypdfium2

    with pypdfium2.PdfDocument(reference) as printed:
        if (len(reference), len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
                doc["pdf_bytes"], PAGES, "Hwp 2024 13.0.0.3622", "Hancom PDF 1.3.0.550"):
            raise ValueError("The physical Hancom 2024 Print differs")
