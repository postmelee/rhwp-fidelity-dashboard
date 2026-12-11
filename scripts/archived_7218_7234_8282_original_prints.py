"""Verify the frozen originals of four publicly reviewed Hancom printouts."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
UNRECORDED = "not recorded"
BEFORE = "samples/issue7218/outline_headings_pagebreak_before_fix.hwpx"
SHORT = "samples/issue7234/short_table_cell_row_height.hwpx"
TALL = "samples/issue7234/tall_table_cell_row_height.hwpx"
HOST = "samples/issue8282/square_textbox_long_host.hwpx"
ORIGINALS = {
    BEFORE: ("7230", "09fc9296080ed7eefc39791e06d6c2e207954201",
             "samples/issue7218/outline_headings_pagebreak_before_fix-2020.pdf", 2,
             "81b9aee85f6fb29bb1adc6597e7b4a305348adc340a79b6bf50eff544da30b94",
             "9f0ee8c5f43173e26c75cfa9980cdbcf1a3a5afa6b1bb25925d35b86da878f1f"),
    SHORT: ("7243", "d465c0a47916b973e8be99225b88c1ee59205915",
            "samples/issue7234/short_table_cell_row_height-2020.pdf", 1,
            "962306430ef704397aabf0870a2d88933da66a707bf36f66ab4435e1278c3541",
            "76759d1dae021dae47f695ace381bd87a540c59ab42b1d3619be9b33a632ed7e"),
    TALL: ("7243", "d465c0a47916b973e8be99225b88c1ee59205915",
           "samples/issue7234/tall_table_cell_row_height-2020.pdf", 2,
           "7bcc7eb9a840eeb5bbc9cf470057df8223db852aee35a348188c25c7a62c0c5a",
           "4d9382814406056a000814c9ddd22caaa02d97c7568d709a7daaa5c62086c437"),
    HOST: ("8405", "df932ebcf6144b468bebab8f5a2f2d2379807a8a",
           "pdf/issue8282/square_textbox_long_host-2024.pdf", 1,
           "6c79ac0ee200e29012f444993656e7a1c8b2f234ffbb18d348b21e52e8969df6",
           "55148684967f4795f81b887ffb6b22fabf26dcc4bfd0cbffaf370cb084aa4860"),
}


def review_path(source):
    return f"mydocs/pr/archives/pr_{ORIGINALS[source][0]}_review.md"


def matches(report, source):
    return source in ORIGINALS and report == review_path(source)


def print_engine(source):
    if source not in ORIGINALS:
        raise ValueError("Unknown reviewed original")
    return "2024" if source == HOST else "2020"


def print_conditions(source):
    return ("13.0.0.564" if print_engine(source) == "2024" else UNRECORDED), UNRECORDED, UNRECORDED


def held_pair(source):
    _, _, pdf, pages, source_sha, pdf_sha = ORIGINALS[source]
    return dict(pdf=pdf, pages=pages, source_sha256=source_sha, pdf_sha256=pdf_sha)


def verify_print(row, report, read, verify_hwpx):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unknown independently printed outline, table, or host fixture")
    fields = ("reference_revision", "reference_evidence_sha256", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "compat")
    expected = (FIXED, sha256(report).hexdigest(), print_engine(source), *print_conditions(source),
                UNRECORDED, "2022")
    pair = held_pair(source)
    if tuple(row.get(key) for key in fields) != expected or any(row.get(key) != value for key, value in pair.items()):
        raise ValueError("The reviewed Print conditions or hashes differ")
    review = report.decode()
    if pair["pdf"] not in review or (source != HOST and source not in review):
        raise ValueError("The final review links a different independent reference")
    revision = ORIGINALS[source][1]
    original = checked_asset(read, FIXED, source, pair["source_sha256"])
    printout = checked_asset(read, FIXED, pair["pdf"], pair["pdf_sha256"])
    checked_asset(read, revision, source, pair["source_sha256"])
    checked_asset(read, revision, pair["pdf"], pair["pdf_sha256"])
    if len(printout) != row["pdf_bytes"] or layout_source(original, row) != row["compat"]:
        raise ValueError("The fixture layout or printout length differs")
    verify_hwpx(original, accept_empty_layout_field=True)
    product = (("Hwp 2024 13.0.0.564", "Hancom PDF 1.3.0.547") if source == HOST
               else ("Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"))
    with pypdfium2.PdfDocument(printout) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                pair["pages"], *product):
            raise ValueError("The archived PDF product or page count changed")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The printout uses a different physical sheet")
