"""Verify the two original path-independent HWPX Prints reviewed for #10041."""

from contextlib import closing
import csv
from io import StringIO

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "76c42f927d464edd9bb4c28ddf604e7ee957a68e"
SUMMARY = "mydocs/report/assets/issue10041/document-summary.tsv"
SUMMARY_SHA256 = "7178b920470f53ebb91480c5c90a962d0ed778b18adb44259cd64ad25c4e5c3f"
REPORT = "mydocs/report/assets/issue10041/README.md"
REPORT_SHA256 = "bf48e6f0aea0648b64627a7141b5e5f43ba739b29525d811fbe380bd7abf5cea"
UNRECORDED = "not recorded"
CASES = {
    "samples/hwp3-sample14-hwp5.hwpx": ("2024", "2024", 1447848),
    "samples/issue1937/cellnotes_span_N2.hwpx": ("2020", "2022", 24366),
}
REPORTS = dict.fromkeys(CASES, REPORT)


def matches(report, source):
    return report == REPORT and source in CASES


def print_conditions(source):
    if source not in CASES:
        raise ValueError("Unknown issue #10041 Print")
    return UNRECORDED, UNRECORDED, UNRECORDED


def print_engine(source):
    return CASES[source][0]


def fields(source, raw):
    rows = [r for r in csv.DictReader(StringIO(raw.decode()), delimiter="\t")
            if r["input"] == source and r["scope"] == "targets"]
    if len(rows) != 2 or {row["backend"] for row in rows} != {"native", "wasm"}:
        raise ValueError("The original report did not use both rendering backends")
    names = ("input_sha256", "independent_print", "reference_pdf_sha256", "pages")
    if any(rows[0][key] != rows[1][key] for key in names):
        raise ValueError("The original and independent Print differ between the backends")
    source_sha, pdf, pdf_sha, pages = (rows[0][key] for key in names)
    engine, layout, size = CASES[source]
    return dict(input=source, source_sha256=source_sha, pdf=pdf, pdf_sha256=pdf_sha,
                pages=int(pages), pdf_bytes=size, compat=layout, hancom=engine, hancom_version=UNRECORDED,
                print_method=UNRECORDED, print_mode=UNRECORDED, input_preprocess=UNRECORDED,
                reference_revision=REVISION, reference_evidence=REPORT)


def verify_print(document, raw, read, verify_source):
    import pypdfium2

    summary = checked_asset(read, REVISION, SUMMARY, SUMMARY_SHA256)
    if any(document[key] != value for key, value in fields(document["input"], summary).items()):
        raise ValueError("The original and independent Print differ from the reviewed conditions")
    pinned_report = checked_asset(read, REVISION, REPORT, REPORT_SHA256)
    if raw != pinned_report:
        raise ValueError("The archived independent Print review differs")
    note = raw.decode()
    if not all(text in note for text in ("독립 한컴 PDF의 경로 및 SHA-256", "11쪽 그림 문서", "2쪽 표 각주 문서",
                                         "한컴 인쇄 대비", "독립 인쇄와 두 렌더러")):
        raise ValueError("The pinned report does not identify the independent Print for both cases")
    source = checked_asset(read, FIXED, document["input"], document["source_sha256"])
    current = checked_asset(read, REVISION, document["input"], document["source_sha256"])
    if source != current or layout_source(source, document) != document["compat"]:
        raise ValueError("The unchanged original differs from the reviewed layout lane")
    verify_source(source, accept_empty_layout_field=True)
    printed = checked_asset(read, REVISION, document["pdf"], document["pdf_sha256"])
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The archived independent PDF length differs")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            document["pages"], f'Hwp {document["hancom"]} 0.0.0.0', "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The archived Print engine or page count differs")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                    raise ValueError("The archived independent Print uses a different sheet")
    return source, printed
