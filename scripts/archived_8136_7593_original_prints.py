"""Bind the two independent Print receipts to the intact HWPX originals."""

from contextlib import closing
from pathlib import PurePosixPath

from indexed_print import checked_asset, layout_source

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
INERT_HEADER = {"Scripts/headerScripts": "f23abe459e32a899af2081e05752afe193fb00489405be94799b3658b7d5688f"}
ORIGINALS = {
    "samples/issue8136/lang-slot-ranges.hwpx": {
        "report": "mydocs/pr/assets/issue_8136/integration-planet6897/README.md",
        "pdf": "pdf/issue8136/lang-slot-ranges-2024.pdf",
        "input_sha": "575de965af86769779a8533b7eea73f79d4ab76737b9daacc514728c92d8e0eb",
        "pdf_sha": "27a3d1916d078fa064be171c777807d4f278cd62059c810decaf7a0d233f327d",
        "pages": 2, "sheet": (595, 841), "engine": "2024", "version": "13.0.0.564",
        "creator": "Hwp 2024 13.0.0.564", "producer": "Hancom PDF 1.3.0.547",
        "statement": "한컴 2024 독립 Print",
    },
    "samples/issue7593/repro-equation-issue7593.hwpx": {
        "report": "mydocs/pr/assets/issue7642-dyad-frame-20261012/README.md",
        "pdf": "pdf/issue7593/repro-equation-issue7593-hwpx-2020.pdf",
        "input_sha": "88a3683c34e92f8887e54b9b379f8c399a8ec844e46e127793c6486cba8d31ec",
        "pdf_sha": "206b9fc127a8f40e63fc49ba86ebd455f7d4e651e1f32dbf68d3915052d9f8db",
        "pages": 1, "sheet": (728, 1031), "engine": "2020", "version": "not recorded",
        "creator": "Hwp 2020 0.0.0.0", "producer": "Hancom PDF 1.3.0.550",
        "statement": "원본에 대응하는 독립 한컴 2020 Print PDF를 재사용했다.",
    },
}


def matches(report, source):
    return source in ORIGINALS and ORIGINALS[source]["report"] == report


def print_conditions(source):
    return ORIGINALS[source]["version"], "not recorded", "not recorded"


def print_engine(source):
    return ORIGINALS[source]["engine"]


def verify_print(document, report, read, verify_source):
    import pypdfium2

    source = document["input"]
    record = ORIGINALS[source]
    version, mode, method = print_conditions(source)
    fields = dict(source_sha256=record["input_sha"], pdf=record["pdf"], pdf_sha256=record["pdf_sha"],
                  pages=record["pages"], compat="2022", hancom=record["engine"], hancom_version=version,
                  print_mode=mode, print_method=method, input_preprocess="not recorded",
                  reference_revision=FIXED, reference_evidence=record["report"])
    if any(document.get(name) != value for name, value in fields.items()):
        raise ValueError("The archived original Print conditions changed")
    decoded = report.decode()
    if not all(marker in decoded for marker in
               (source, record["pdf"], record["input_sha"], record["pdf_sha"], record["statement"])):
        raise ValueError("The archived receipt no longer attests the Print pair")
    raw = checked_asset(read, FIXED, source, record["input_sha"])
    if layout_source(raw, document) != "2022":
        raise ValueError("The original saved layout generation changed")
    # This exact reviewed header contains only bindings to the active document.
    scripts = INERT_HEADER if PurePosixPath(source).stem == "repro-equation-issue7593" else None
    verify_source(raw, known_script_hashes=scripts, accept_empty_layout_field=True)
    pdf_bytes = checked_asset(read, FIXED, record["pdf"], record["pdf_sha"])
    if len(pdf_bytes) != document["pdf_bytes"]:
        raise ValueError("The original Print byte length changed")
    with pypdfium2.PdfDocument(pdf_bytes) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                record["pages"], record["creator"], record["producer"]):
            raise ValueError("The original Print metadata changed")
        for number in range(len(pdf)):
            with closing(pdf[number]) as page:
                if tuple(page.get_size()) != record["sheet"] or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The original paper or full-sheet crop changed")
