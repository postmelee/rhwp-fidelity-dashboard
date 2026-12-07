"""Verify the exact signed character widths, cell frames and alpha-control Prints."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source


UNKNOWN = "not recorded"
MODE = "hancom2020_pdf_driver_one_up"
BUILD = "11.0.0.9136"
ASSETS = "mydocs/pr/assets"
PDF = "pdf/semanticist21-20261019"
CHAR_DIR = f"{ASSETS}/semanticist21_20261019/char_overlap_size_print"
CHAR_REPORT = f"{CHAR_DIR}/README.md"
CELL_DIR = f"{ASSETS}/hwpx_cell_frame_print"
CELL_REPORT = f"{CELL_DIR}/independent-oracle.json"
ALPHA_DIR = f"{ASSETS}/pr_8032_print_controls"
ALPHA_REPORT = f"{ALPHA_DIR}/sources.json"
API_NOTE = f"{ASSETS}/pr_8031_page_number_cell/README.md"
API_INPUT = "tests/fixtures/pr8031_page_number_cell/pr8031-api-defined-page-number-cell.hwpx"
API_PDF = f"{PDF}/pr8031-api-defined-page-number-cell-2020.pdf"
CHAR_VALUES = {"neg3": "-3", "0": "0", "10": "10", "20": "20", "50": "50"}
CELL_NAMES = {
    f"pr7833-flat-{flat}-tables-{tables}-{stage}"
    for flat in ("true", "false")
    for tables in ("true", "false")
    for stage in ("before", "cut")
} | {"pr8031-page-number-cell", "pr8039-control-tail-false", "pr8039-control-tail-true"}
ALPHA_NAMES = {
    "indexed-clean", "rgba16", "indexed48", "indexed32", "constant-alpha128",
    "constant-rgb-original-alpha", "ratio-5", "half-same-ratio",
}
ARCHIVE = {
    **{f"{CHAR_DIR}/char-sz-{name}.hwpx":
       (CHAR_REPORT, f"{PDF}/char-overlap-size-020/char-overlap-size-{size}/char-overlap-size-{size}-2020.pdf")
       for name, size in CHAR_VALUES.items()},
    **{f"tests/fixtures/hwpx_cell_frame_print/{name}.hwpx":
       (CELL_REPORT, f"{PDF}/generated-hwpx/{name}/{name}-2020.pdf") for name in CELL_NAMES},
    **{f"tests/fixtures/pr8032_print_controls/pr8032-{name}.hwpx":
       (ALPHA_REPORT, f"{PDF}/print-controls/pr8032-{name}-hancom-print.pdf") for name in ALPHA_NAMES},
    API_INPUT: (ALPHA_REPORT, API_PDF),
}
CHAR_ATTESTATION = ('MCP의 Hancom Office 2020 11.0.0.9136에서 `PrintMethod=0`,\n'
                    '`hancom2020_pdf_driver_one_up` 인쇄 경로로 출력한 각 1쪽')
TYPED_API_JOB = "2618688c-9ce1-4813-8e4a-1754df925180"


def matches(report, source):
    return source in ARCHIVE and ARCHIVE[source][0] == report


def print_conditions(source):
    if ARCHIVE[source][0] == CHAR_REPORT:
        return BUILD, MODE, 0
    if source == API_INPUT:
        return UNKNOWN, MODE, 0
    return UNKNOWN, UNKNOWN, UNKNOWN


def archived_records(report, raw):
    if report == CHAR_REPORT:
        note = raw.decode()
        if CHAR_ATTESTATION not in note:
            raise ValueError("The original character size Print conditions are missing")
        pattern = re.compile(
            r"^\| -?\d+ \| \[[^\]]+\]\(([^)]+\.hwpx)\) \| \[[^\]]+\]\(\.\./\.\./\.\./\.\./\.\./"
            r"([^)]+\.pdf)\) \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \| "
        )
        return [dict(input=f"{CHAR_DIR}/{match[1]}", pdf=match[2], input_sha256=match[3], pdf_sha256=match[4])
                for line in note.splitlines() if (match := pattern.match(line))]
    document = json.loads(raw)
    if report == CELL_REPORT:
        return document["cases"] + document["minimal_cases"]
    if report == ALPHA_REPORT:
        return document["records"]
    raise ValueError("Unknown October 19 Print archive")


def verify_original_print_statement(report, source, read, revision):
    if report == CELL_REPORT:
        note = read(revision, f"{CELL_DIR}/README.md").decode()
        statement = "각 PDF는 원래 입력의 한컴\n2020 Print 출력이다."
    elif source == API_INPUT:
        note = read(revision, API_NOTE).decode()
        statement = (f"실제 한컴 2020 MCP job `{TYPED_API_JOB}`, 성공 상태·PrintMethod=0,\n"
                     "  `hancom2020_pdf_driver_one_up`.")
        if source not in note or API_PDF not in note:
            raise ValueError("The original API fixture and independent Print links differ")
    elif report == ALPHA_REPORT:
        note = read(revision, f"{ALPHA_DIR}/README.md").decode()
        statement = "각 사본을 따로 MCP의 한컴 2020 Print로 출력했다."
    else:
        return
    if statement not in note:
        raise ValueError("The original October 19 Hancom Print is not attested")


def saved_page_sizes(original):
    with ZipFile(BytesIO(original)) as document:
        sections = [name for name in document.namelist()
                    if re.fullmatch(r"Contents/section\d+\.xml", name)]
        sizes = {(int(node.attrib["width"]) / 100, int(node.attrib["height"]) / 100)
                 for section in sections for node in ElementTree.fromstring(document.read(section)).iter()
                 if node.tag.rsplit("}", 1)[-1] == "pagePr"}
    if len(sizes) != 1 or min(next(iter(sizes))) <= 0:
        raise ValueError("The October 19 document has no single positive physical sheet size")
    return sizes.pop()


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown archived October 19 source")
    report, pdf_path = ARCHIVE[source]
    build, mode, method = print_conditions(source)
    fields = ("pdf", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if (tuple(doc[field] for field in fields) != (pdf_path, "2022", "2020", build, mode, method, UNKNOWN)
            or type(doc["print_method"]) is not type(method)):
        raise ValueError("The October 19 saved Print conditions differ")
    row, = [item for item in archived_records(report, raw) if item["input"] == source]
    if (row["pdf"], row["input_sha256"], row["pdf_sha256"], row.get("page_count", 1)) != (
            pdf_path, doc["source_sha256"], doc["pdf_sha256"], doc["pages"]):
        raise ValueError("The archived October 19 input, PDF or page count differs")
    revision = doc["reference_revision"]
    verify_original_print_statement(report, source, read, revision)
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if (layout_source(original, doc) != "2022" or len(pdf) != doc["pdf_bytes"]
            or row.get("input_bytes", len(original)) != len(original)
            or row.get("pdf_bytes", len(pdf)) != len(pdf)):
        raise ValueError("The October 19 input layout or Print byte counts differ")
    verify_hwpx(original)
    if report == ALPHA_REPORT and source != API_INPUT:
        with ZipFile(BytesIO(original)) as package:
            images = [name for name in package.namelist() if name.startswith("BinData/") and name.endswith(".png")]
            if len(images) != 1 or sha256(package.read(images[0])).hexdigest() != row["png"]["sha256"]:
                raise ValueError("The archived alpha-control PNG differs")
    expected_width, expected_height = saved_page_sizes(original)
    with pypdfium2.PdfDocument(pdf) as printed:
        creator = printed.get_metadata_value("Creator")
        if (len(printed) != doc["pages"] or printed.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or not re.fullmatch(r"Hwp 2020 (?:\d+\.){3}\d+", creator)):
            raise ValueError("The Hancom 2020 physical Print metadata differs")
        for index in range(len(printed)):
            with closing(printed[index]) as page:
                width, height = page.get_size()
                if (abs(width - expected_width) > 2 or abs(height - expected_height) > 2
                        or page.get_rotation() != 0 or page.get_cropbox() != page.get_mediabox()):
                    raise ValueError("The October 19 Print does not cover the original physical sheet")
