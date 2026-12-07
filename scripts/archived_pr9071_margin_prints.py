"""Verify the independently printed retained #9071 HWPX margin controls."""

from contextlib import closing
import json

from indexed_print import checked_asset, layout_source


SOURCE_DIR = "samples/pr9071/master-frame-controls"
PDF_DIR = "pdf/pr9071/master-frame-controls"
EVIDENCE = "mydocs/pr/assets/pr9071/focused-results.json"
OPERATOR_NOTE = "mydocs/pr/assets/pr9071/README.md"
FIXTURE_NOTE = f"{SOURCE_DIR}/README.md"
ARCHIVE = {f"{SOURCE_DIR}/{label}.hwpx": (label, f"{PDF_DIR}/{label}-2020.pdf")
           for label in ("reverse", "symmetric")}
UNKNOWN = "not recorded"
VERSION = "11.0.0.9136"


def matches(report, source):
    return report == EVIDENCE and source in ARCHIVE


def print_conditions(source):
    if source not in ARCHIVE:
        raise ValueError("Unknown #9071 margin control")
    return VERSION, "one-up", UNKNOWN


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The #9071 source is not an original margin control")
    name, pdf_path = ARCHIVE[source]
    fields = ("pdf", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "pages")
    if tuple(doc[field] for field in fields) != (pdf_path, "2022", "2020", VERSION, "one-up", UNKNOWN, UNKNOWN, 3):
        raise ValueError("The exact #9071 print conditions differ")
    archive = json.loads(raw)
    content, = [item for item in archive["targets"] if item["key"] == name]
    if (content["input"]["path"], content["input"]["sha256"], content["reference_pdf"]["path"],
            content["reference_pdf"]["sha256"]) != (source, doc["source_sha256"], pdf_path, doc["pdf_sha256"]):
        raise ValueError("The #9071 archive binds a different original or Print PDF")
    backends = content["backends"]
    if set(backends) != {"native", "wasm"} or any(type(item["pages"]) is not int or item["pages"] != 3 for item in backends.values()):
        raise ValueError("The archived #9071 comparison does not cover all three original pages")

    revision = doc["reference_revision"]
    operator = read(revision, OPERATOR_NOTE).decode()
    fixture = read(revision, FIXTURE_NOTE).decode()
    if ("독립 한컴 2020 11.0.0.9136 one-up Print PDF에 대조했다" not in operator
            or "정상 한컴 2020 11.0.0.9136에서 각각 인쇄한 전 3쪽 PDF" not in fixture
            or any(f"`{item}.hwpx`" not in fixture for item in ("reverse", "symmetric"))):
        raise ValueError("The original #9071 margin control Print is not attested")
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if layout_source(original, doc) != "2022" or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The #9071 saved layout or Print bytes differ")
    verify_hwpx(original)
    with pypdfium2.PdfDocument(pdf) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
                3, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The #9071 physical Print product or size differs")
        for index in range(3):
            with closing(printed[index]) as page:
                width, height = page.get_size()
                if (abs(width - 595) > 2 or abs(height - 841) > 2 or page.get_rotation()
                        or page.get_cropbox() != page.get_mediabox()):
                    raise ValueError("The #9071 original Print is not a full A4 sheet")
