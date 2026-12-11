"""Verify the retained Hancom Print for the original line-breaking fixtures."""

from contextlib import closing
from hashlib import sha256
import json

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
ORIGINAL_HEAD = "efbe57a5d2dc5d22d59e65f44290ceb976448771"
REVIEW = "mydocs/pr/archives/pr_8955_review.md"
PRODUCTS = "mydocs/pr/assets/planet6897_clean20_20261113/final-d0cc4657/reference-pdf-products.json"
PRODUCTS_SHA256 = "c9d8cedceb8a95872117cfccb62607dbfea3cf634322fd46c08a7759f0c93310"
PRODUCER = "Hancom PDF 1.3.0.550"
UNRECORDED = "not recorded"
ORIGINALS = {   'samples/issue8950/36446447-forbidden-head-before-long-run.hwpx': {   'pdf': 'pdf/issue8950/36446447-forbidden-head-2020.pdf',
                                                                          'source_sha256': '5b58a630c7c0fbc038692686589d8926b6a9b70b74d49071f5a0ea6bb5a6eae2',
                                                                          'pdf_sha256': '5451086b76fd3f3ec3d67691bf8f1f40298a43d04b3641df2d024cbb1522867b',
                                                                          'pages': 2,
                                                                          'creator': 'Hwp 2020 0.0.0.0',
                                                                          'key': 'pr8955-original',
                                                                          'size': 39257},
    'samples/issue8950/36446447-variants.hwpx': {   'pdf': 'pdf/issue8950/36446447-variants-2020.pdf',
                                                    'source_sha256': 'd68b79eafe3e4025bc0c4293416afa679cca7610ba6df087963090d73ec1c8ea',
                                                    'pdf_sha256': '305efa417f770291344db55d89d08e9134d46db9667076aef7106520adc4134f',
                                                    'pages': 3,
                                                    'creator': 'Hwp 2020 34.34816.0.0',
                                                    'key': 'pr8955-v1',
                                                    'size': 40778},
    'samples/issue8950/36421178-variants.hwpx': {   'pdf': 'pdf/issue8950/36421178-variants-2020.pdf',
                                                    'source_sha256': '9bb1572d98d58ba66da8c4614c73ddb63b5096dba903823382063e14bde0afca',
                                                    'pdf_sha256': 'f3162386bf46007110758c410a1908ac42f6b9939298428f2812396d2c6fd7d4',
                                                    'pages': 2,
                                                    'creator': 'Hwp 2020 0.0.0.0',
                                                    'key': 'pr8955-v2',
                                                    'size': 42235}}


def matches(report, source):
    return report == REVIEW and source in ORIGINALS


def print_engine(source):
    return "2020"


def print_conditions(source):
    return UNRECORDED, UNRECORDED, UNRECORDED


def fields(source):
    entry = ORIGINALS[source]
    return {key: entry[key] for key in ("pdf", "source_sha256", "pdf_sha256", "pages")}


def verify_print(row, report, read, verify_hwpx):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unknown original line-breaking Print")
    entry = ORIGINALS[source]
    expected = dict(fields(source), reference_revision=FIXED,
                    reference_evidence_sha256=sha256(report).hexdigest(), hancom="2020",
                    hancom_version=UNRECORDED, print_mode=UNRECORDED, print_method=UNRECORDED,
                    input_preprocess=UNRECORDED, compat="2022", pdf_bytes=entry["size"])
    if any(row.get(key) != value for key, value in expected.items()):
        raise ValueError("The archived source, Print or conditions differ")
    note = report.decode()
    binding = [line for line in note.splitlines() if all(
        key in line for key in (source, entry["pdf"], entry["source_sha256"], entry["pdf_sha256"]))]
    if len(binding) != 1 or "유효한 데스크톱 한컴 Print를 재사용" not in note:
        raise ValueError("The archived review does not identify this desktop original")
    original = checked_asset(read, FIXED, source, entry["source_sha256"])
    pdf = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    checked_asset(read, ORIGINAL_HEAD, source, entry["source_sha256"])
    checked_asset(read, ORIGINAL_HEAD, entry["pdf"], entry["pdf_sha256"])
    registry = json.loads(checked_asset(read, FIXED, PRODUCTS, PRODUCTS_SHA256))
    records = registry if isinstance(registry, list) else next(values for values in registry.values()
                                                               if isinstance(values, list))
    found = [item for item in records if item["key"] == entry["key"]]
    expected_pdf = (source, entry["pdf"], entry["pdf_sha256"], entry["size"], entry["pages"],
                    entry["creator"], PRODUCER)
    if len(found) != 1 or tuple(found[0][key] for key in (
            "input", "pdf", "sha256", "bytes", "pages", "creator", "producer")) != expected_pdf:
        raise ValueError("The desktop product record summarizes a different source or Print")
    if len(pdf) != entry["size"] or layout_source(original, row) != "2022":
        raise ValueError("The archived layout or Print byte count changed")
    verify_hwpx(original, local_field_count=1, accept_empty_layout_field=True)
    with pypdfium2.PdfDocument(pdf) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                entry["pages"], entry["creator"], PRODUCER):
            raise ValueError("The PDF producer or page count changed")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The physical reference printout changed")
