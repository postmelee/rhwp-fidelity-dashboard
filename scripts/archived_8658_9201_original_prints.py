"""Verify six frozen figure and caption controls printed independently by Hancom."""

from contextlib import closing
import csv
from hashlib import sha256
import json

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
FIGURE_REPORT = "mydocs/pr/archives/pr_8658_review.md"
FIGURE_INDEX = "mydocs/pr/assets/pr8658/final/validated-inputs.tsv"
CAPTION_REPORT = "mydocs/pr/assets/pr-9201/evidence.json"
CAPTION = "tests/fixtures/shape_caption_cell_text/shape-caption-edit.hwp"
SPLIT = "samples/issue8576/split-row-picture-only-para.hwp"
FIGURES = {
    f"tests/fixtures/pr8658/{stem}.hwpx": (key, f"pdf/issue8576/{stem}-2024.pdf", pages)
    for key, stem, pages in (
        ("center", "cell-square-six-pictures-center", 1),
        ("exact-fit", "cell-square-six-pictures-exact-fit", 1),
        ("overlap", "cell-square-six-pictures-overlap-allowed", 1),
        ("side", "cell-square-six-pictures-side-by-side", 1),
        ("budget", "cell-square-stack-after-leading-lines", 2),
    )
}
FIGURES.update({
    "samples/issue8576/cell-square-six-pictures-35x25.hwpx": (
        "small", "pdf/issue8576/cell-square-six-pictures-35x25-2024.pdf", 1),
    "samples/issue8576/cell-square-six-pictures-60x30-grows.hwpx": (
        "large", "pdf/issue8576/cell-square-six-pictures-60x30-grows-2024.pdf", 1),
    SPLIT: ("split", "pdf/issue8576/split-row-picture-only-para-2020.pdf", 2),
})


def matches(report, source):
    return (report == FIGURE_REPORT and source in FIGURES) or (report, source) == (CAPTION_REPORT, CAPTION)


def print_engine(source):
    if source in (CAPTION, SPLIT):
        return "2020"
    if source in FIGURES:
        return "2024"
    raise ValueError("Unknown figure or caption control")


def print_conditions(source):
    if print_engine(source) == "2020":
        return "11.0.0.9136", "hancom2020_pdf_driver_one_up", 0
    return "13.0.0.3901", "frame_print_to_pdf_ex_one_up", 0


def preprocessing(source):
    print_engine(source)
    return "scripts_disabled" if source == CAPTION else "not recorded"


def figure_fields(source, report, index):
    key, pdf, pages = FIGURES[source]
    note = report.decode()
    version, mode, method = print_conditions(source)
    for expected in ("원본들은 공개 재현물의 합성본이며", version, f"pdf_print_method={method} / {mode}"):
        if expected not in note:
            raise ValueError("The independent figure Print attestation changed")
    rows = [row for row in csv.DictReader(index.decode().splitlines(), delimiter="\t")
            if row["group"] == "primary" and row["key"] == key]
    by_role = {row["kind"]: row for row in rows}
    original, printed = by_role["input"], by_role["pdf"]
    if len(rows) != 2 or (original["path"], printed["path"]) != (source, pdf):
        raise ValueError("The figure report binds a different source pair")
    if any(entry["matches_git_blob"] != "True" for entry in rows):
        raise ValueError("The figure report did not verify the committed pair")
    return dict(pdf=pdf, source_sha256=original["sha256"], pdf_sha256=printed["sha256"],
                original_bytes=int(original["bytes"]), pdf_bytes=int(printed["bytes"]), pages=pages)


def caption_fields(report):
    ref = json.loads(report)["reference_pdf"]
    terminal = ref["mcp"]
    required = ("status", "engine", "hancom_version", "pdf_print_method", "pdf_output_mode", "pdf_page_count",
                "input_preprocess")
    values = ("success", "2020", "11.0.0.9136", 0, "hancom2020_pdf_driver_one_up", 1, "scripts_disabled")
    if tuple(terminal.get(key) for key in required) != values or ref["input_path"] != CAPTION:
        raise ValueError("The retained caption Print receipt differs")
    if ref["pdfinfo_page_count"] != 1 or ref["superseded_reference"]["sha256"] == ref["sha256"]:
        raise ValueError("The caption Print does not replace the historical export")
    return dict(pdf=ref["path"], source_sha256=ref["input_sha256"], pdf_sha256=ref["sha256"],
                pages=1, job_id=terminal["job_id"])


def verify_print(row, report, read, verify_hwpx, verify_factory_hwp):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unknown independent figure or caption Print")
    engine = print_engine(source)
    version, mode, method = print_conditions(source)
    compat = "2022" if engine == "2020" else "2024"
    expected = (FIXED, sha256(report).hexdigest(), engine, version, mode, method, preprocessing(source), compat)
    keys = ("reference_revision", "reference_evidence_sha256", "hancom", "hancom_version", "print_mode",
            "print_method", "input_preprocess", "compat")
    if tuple(row.get(key) for key in keys) != expected or type(row.get("print_method")) is not int:
        raise ValueError("Archived figure or caption Print conditions differ")
    known = caption_fields(report) if source == CAPTION else figure_fields(source, report, read(FIXED, FIGURE_INDEX))
    if any(row.get(key) != value for key, value in known.items() if key != "original_bytes"):
        raise ValueError("Archived figure or caption source pair differs")

    original = checked_asset(read, FIXED, source, row["source_sha256"])
    printout = checked_asset(read, FIXED, row["pdf"], row["pdf_sha256"])
    if len(printout) != row["pdf_bytes"] or layout_source(original, row) != compat:
        raise ValueError("The archived physical output or original layout differs")
    if source in (CAPTION, SPLIT):
        verify_factory_hwp(row, original, read)
    else:
        if len(original) != known["original_bytes"]:
            raise ValueError("The frozen fixture length differs")
        verify_hwpx(original, accept_empty_layout_field=True)
    producer = "Hancom PDF 1.3.0.550"
    with pypdfium2.PdfDocument(printout) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                row["pages"], "Hwp 2020 0.0.0.0" if engine == "2020" else producer, producer):
            raise ValueError("The archived PDF product or page count differs")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The archived PDF uses a different physical sheet")
