"""Validate the archived Prints of three synthetic #7642 shape controls."""

from collections import Counter
from contextlib import closing
from pathlib import PurePosixPath

from archived_page_border_hwp import PRINT_JOB, SCRIPT_SHA256, verify_source
from indexed_print import MODES, checked_asset, layout_source


ROOT = "tests/fixtures/issue_7642"
SQUARE = f"{ROOT}/empty-square"
HEADER = f"{ROOT}/header-origin"
SQUARE_PARAGRAPHS = (
    "d34ad2a3e458ab4b40e73b8bdff0acb2fe937c73c1ed5ef557b8dcd14e3e703b",
    "3d5a1a7faef54e5b6ae9c9092f4775b8d47bceb3b2c909a96d189345ae6cbcba",
)
HEADER_PARAGRAPHS = (
    "2410cbd90231da010582dd2dc6127657f28ddbeaff819c838e21a76b8329e668",
    "7c8a7612d5de618d331975f0630abcf423babda8f80f7fcd453a0dc3db24beba",
)
HEADER_SCRIPT = "1b4833c1d5a47fcf6cc76e769cf6b12b27401152387d99dfd313469881bcf590"
SQUARE_BODY = {66: 2, 67: 2, 68: 2, 69: 2, 71: 3, 73: 1, 74: 2, 75: 3, 76: 1, 85: 1}
HEADER_BODY = {66: 2, 67: 2, 68: 2, 69: 1, 71: 4, 72: 1, 73: 1, 74: 2, 75: 3, 76: 1, 79: 1}
CONTROLS = {
    f"{SQUARE}/empty-square-empty-follower-hancom-2020.hwp": "empty-square-empty-follower",
    f"{SQUARE}/empty-square-text-follower-hancom-2020.hwp": "empty-square-text-follower",
    f"{HEADER}/header-paper-shape-hancom-2020.hwp": "header-paper-shape",
}


def matches(report, source):
    return source in CONTROLS and report == f"{PurePosixPath(source).parent}/README.md"


def check_print_note(doc, note, stem):
    quote = chr(96)
    source_hash, pdf_hash = (quote + doc[key] + quote for key in ("source_sha256", "pdf_sha256"))
    if stem == "header-paper-shape":
        statements = (
            f"원본: {quote}{stem}-hancom-2020.hwp{quote}, SHA-256 {source_hash}",
            f"독립 Print: {quote}{stem}-print-2020.pdf{quote}, SHA-256 {pdf_hash}",
            f"Print job: {quote}{doc['job_id']}{quote}; engine {quote}2020{quote}, 한컴 {quote}11.0.0.9136{quote}, "
            f"{quote}pdf_print_method=0{quote}, {quote}pdf_output_mode={MODES['2020'][1]}{quote}",
            "Print PDF는 한 쪽·원문 용지·100%·1-up이다.",
        )
        if any(" ".join(note.split()).count(statement) != 1 for statement in statements):
            raise ValueError("The archived header job does not bind the exact saved original and whole Print")
    else:
        conditions = "한컴 2020 MCP 정상 저장본을 그대로 PrintMethod 0 / one-up으로 출력했다. 한컴 버전은 11.0.0.9136이다."
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in note.splitlines()
                if line.startswith(f"| {stem} |")]
        if (conditions not in " ".join(note.split()) or len(rows) != 1 or len(rows[0]) != 5
                or not PRINT_JOB.fullmatch(rows[0][1]) or rows[0][2:] != [doc["job_id"], source_hash, pdf_hash]):
            raise ValueError("The archived Square job does not bind the exact saved original and Print")


def verify_physical_page(data, header):
    import pypdfium2
    from pypdfium2 import raw

    text = "HEADERORIGIN" if header else "후속본문"
    artwork = raw.FPDF_PAGEOBJ_PATH if header else raw.FPDF_PAGEOBJ_IMAGE
    expected_types = {raw.FPDF_PAGEOBJ_TEXT: 2 if header else 1, artwork: 2 if header else 1}
    with pypdfium2.PdfDocument(data) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The archival #7642 shape PDF metadata differs")
        with closing(pdf[0]) as page, closing(page.get_textpage()) as textpage:
            if (page.get_size(), page.get_rotation(), "".join(textpage.get_text_range().split())) != ((595, 841), 0, text):
                raise ValueError("The archival #7642 shape Print changes the fixture text or page")
            objects = list(page.get_objects())
            if Counter(obj.type for obj in objects) != expected_types:
                raise ValueError("The archival #7642 shape Print has different physical artwork")
            body_top = max(obj.get_bounds()[3] for obj in objects if obj.type == raw.FPDF_PAGEOBJ_TEXT)
            for obj in (obj for obj in objects if obj.type == artwork):
                x0, y0, x1, y1 = obj.get_bounds()
                expected_width = (74, 78) if header else (93, 96)
                if not (expected_width[0] <= x1 - x0 <= expected_width[1] and 22 <= y1 - y0 <= 32
                        and y0 > body_top):
                    raise ValueError("The physical artwork does not match the isolated shape above the fixture text")


def verify_print(doc, raw, read):
    path, revision = doc["input"], doc["reference_revision"]
    if not matches(doc["reference_evidence"], path):
        raise ValueError("Unknown #7642 shape Print")
    stem = CONTROLS[path]
    parent = PurePosixPath(path).parent
    metadata = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["compat"], doc["pages"])
    if (metadata != (f"{parent}/{stem}-print-2020.pdf", "2020", "11.0.0.9136", MODES["2020"][1], 0,
                     "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or not PRINT_JOB.fullmatch(doc["job_id"])):
        raise ValueError("The #7642 shape Print conditions differ")
    check_print_note(doc, raw.decode(), stem)

    source = checked_asset(read, revision, path, doc["source_sha256"])
    data = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    if len(data) != doc["pdf_bytes"] or layout_source(source, doc) != "2022":
        raise ValueError("The #7642 shape Print size or saved layout differs")
    header = stem == "header-paper-shape"
    if header:
        verify_source(source, revision, read, script_sha256=HEADER_SCRIPT, body_records=HEADER_BODY,
                      paragraphs=HEADER_PARAGRAPHS)
    else:
        body = SQUARE_BODY
        if stem == "empty-square-empty-follower":
            body = {**body, 66: 3, 68: 3, 69: 3}
        verify_source(source, revision, read, script_sha256=SCRIPT_SHA256, body_records=body,
                      paragraphs=SQUARE_PARAGRAPHS, embedded_images=1)
    verify_physical_page(data, header)
