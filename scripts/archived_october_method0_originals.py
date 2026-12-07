"""Verify the independently printed October table fixtures."""

import csv
from contextlib import closing
from io import StringIO
import re

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source


REPORT = "mydocs/pr/archives/semanticist21_20261008_integrated_review.md"
PDF_DIR = "pdf/semanticist21-20261008"
REFERENCES = f"{PDF_DIR}/references.tsv"
UNKNOWN = "not recorded"
CENTER = "samples/issue5593_cell_center_front_object.hwpx"
ROWBREAK = "samples/task1716/table_scattered_header_rowbreak.hwpx"
RECORDS = {
    CENTER: ("samples-issue5593_cell_center_front_object-3973715acdb0-2020.pdf", 1, "Hwp 2020 0.0.0.0", UNKNOWN),
    ROWBREAK: ("task1716-table_scattered_header_rowbreak-a36d3effddd7-2020.pdf", 52, "Hwp 2020 0.34.0.0", "11.0.0.9136"),
}
PRODUCER = "Hancom PDF 1.3.0.550"


def matches(report, source):
    return report == REPORT and source in RECORDS


def print_conditions(source):
    return RECORDS[source][3], UNKNOWN, 0


def archive_record(source, note, read, revision):
    filename, pages, creator, version = RECORDS[source]
    table = csv.DictReader(StringIO(read(revision, REFERENCES).decode()), delimiter="\t")
    row, = [row for row in table if (row["input"], row["pdf"]) == (source, filename)]
    if tuple(row[k] for k in ("input_integrity", "engine", "job_status", "print_method", "pages", "creator", "producer")) != (
        "matched", "2020", "succeeded", "0", str(pages), creator, PRODUCER
    ) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", row["job_id"]):
        raise ValueError("The archived terminal Print row does not match the original")

    if source == CENTER:
        attestation = f"5593 원본 SHA{row['input_sha256'][:12]}…를 Hancom2020 PrintMethod0으로 출력했다. 독립 PDF SHA {row['pdf_sha256']} /1쪽."
    else:
        attestation = f"HWPX SHA{row['input_sha256'][:12]}…/Hancom2020 {version}/PDF SHA{row['pdf_sha256']}"
    if attestation not in note.decode():
        raise ValueError("The operator report does not bind the independent Print to this input")
    return dict(pdf=f"{PDF_DIR}/{filename}", pages=pages, source_sha256=row["input_sha256"],
                pdf_sha256=row["pdf_sha256"], pdf_bytes=int(row["bytes"]), job_id=row["job_id"])


def verify_print(document, note, read, verify_hwpx):
    import pypdfium2

    source = document["input"]
    if not matches(document["reference_evidence"], source):
        raise ValueError("Unregistered October Print evidence")
    revision = document["reference_revision"]
    archived = archive_record(source, note, read, revision)
    version, mode, method = print_conditions(source)
    fields = ("compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if (any(document[key] != value for key, value in archived.items())
            or tuple(document[key] for key in fields) != ("2022", "2020", version, mode, method, UNKNOWN)
            or type(document["print_method"]) is not int):
        raise ValueError("The exact October Print conditions differ")
    original = checked_asset(read, revision, source, document["source_sha256"])
    printed = checked_asset(read, revision, document["pdf"], document["pdf_sha256"])
    if layout_source(original, document) != "2022" or len(printed) != archived["pdf_bytes"]:
        raise ValueError("The original saved layout or Print size differs")
    verify_hwpx(original, accept_empty_layout_field=True)
    geometry, = original_geometry(original)
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            archived["pages"], RECORDS[source][2], PRODUCER
        ):
            raise ValueError("The independently printed PDF metadata differs")
        for index in range(archived["pages"]):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(width - expected) > 1 for width, expected in zip(page.get_size(), geometry, strict=True))):
                    raise ValueError("The archived original Print changes its physical sheets")
