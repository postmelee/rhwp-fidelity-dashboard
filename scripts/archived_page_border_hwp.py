"""Authenticate the twelve synthetic page-border HWP Print originals."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re
import zlib

from hwp_print_alias import BLANK_STREAMS, records, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source


FOLDER = "tests/fixtures/issue_7642/page-border"
REPORT = f"{FOLDER}/README.md"
STEM = re.compile(r"(?:body|paper)-(?:solid|double)-w(?:1|6|10)")
PRINT_JOB = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
BODY_RECORDS = {66: 1, 67: 1, 68: 1, 69: 1, 71: 2, 73: 1, 74: 2, 75: 3}
SCRIPT_SHA256 = "63bd6cef5092b8a28754c36955fdc9e753fa6b7d5fe4a323d20609d31e7c5dc0"
PARAGRAPH_SHA256 = "d4b7cb1b431285bcc53e90d66d0cbf692a3e20b0ae3a91c3d4299f3b971a1870"


def matches(report, source):
    path = PurePosixPath(source)
    suffix = "-hancom-2020.hwp"
    return (report == REPORT and str(path.parent) == FOLDER and path.name.endswith(suffix)
            and STEM.fullmatch(path.name.removesuffix(suffix)) is not None)


def verify_source(source, revision, read, *, script_sha256=SCRIPT_SHA256,
                  body_records=BODY_RECORDS, paragraphs=(PARAGRAPH_SHA256,), embedded_images=0):
    import olefile

    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
        streams = hwp.listdir()
        bodies = [parts for parts in streams if parts[0] == "BodyText"]
        images = [parts for parts in streams if parts[0] == "BinData"]
        if bodies != [["BodyText", "Section0"]] or len(images) != embedded_images:
            raise ValueError("The fixture has a different section or embedded image structure")
        link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        script = hwp.openstream("Scripts/DefaultJScript").read(86)
        encoded_body = hwp.openstream("BodyText/Section0").read(4097)
    if len(link) != 524 or link[:2] != bytes(2) or sha256(script).hexdigest() != script_sha256:
        raise ValueError("Unexpected page-border link record or script")
    blank.update({"DocOptions/_LinkDoc": link, "Scripts/DefaultJScript": script})
    verify_self_contained_hwp(source, blank)

    decoder = zlib.decompressobj(-15)
    body = decoder.decompress(encoded_body, 4097)
    if not decoder.eof or len(body) > 4096:
        raise ValueError("Unexpected compression in the page-border section")
    items = list(records(body))
    if Counter(tag for tag, _ in items) != body_records:
        raise ValueError("The archived fixture HWP has a different body structure")
    if tuple(sha256(value).hexdigest() for tag, value in items if tag == 67) != paragraphs:
        raise ValueError("The archived fixture HWP text differs")


def verify_physical_page(data, stem):
    import pypdfium2
    from pypdfium2 import raw

    with pypdfium2.PdfDocument(data) as pdf:
        metadata = (pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer"))
        if len(pdf) != 1 or metadata != ("Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The archived Hancom page-border Print metadata differs")
        with closing(pdf[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() != 0:
                raise ValueError("The archived page-border Print is not the original whole A4 page")
            with closing(page.get_textpage()) as text:
                if "".join(text.get_text_range().split()) != "테두리검증":
                    raise ValueError("The page-border Print contains different text")
            # The entire physical page has only the fixture text and the four
            # sides of its border. This is scoped to the reviewed exact pairs.
            sides = Counter()
            text_objects = 0
            for obj in page.get_objects():
                if obj.type == raw.FPDF_PAGEOBJ_TEXT:
                    text_objects += 1
                    continue
                if obj.type != raw.FPDF_PAGEOBJ_PATH:
                    raise ValueError("Unexpected object in the page-border Print")
                x0, y0, x1, y1 = obj.get_bounds()
                if x1 - x0 < 10 and y1 - y0 > 670:
                    sides["left" if x0 < 595 / 2 else "right"] += 1
                elif y1 - y0 < 10 and x1 - x0 > 440:
                    sides["bottom" if y0 < 841 / 2 else "top"] += 1
                else:
                    raise ValueError("Unexpected drawing on the page-border Print")
            per_side = 2 if "-double-" in stem else 1
            if text_objects != 2 or sides != dict.fromkeys(("left", "right", "top", "bottom"), per_side):
                raise ValueError("The physical page does not contain the fixture text and border")


def verify_print(doc, raw, read):
    path, revision = doc["input"], doc["reference_revision"]
    if not matches(doc["reference_evidence"], path):
        raise ValueError("Unknown page-border Print input")
    stem = PurePosixPath(path).name.removesuffix("-hancom-2020.hwp")
    metadata = (doc["pdf"], doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                doc["input_preprocess"], doc["compat"], doc["pages"])
    if (metadata != (f"{FOLDER}/{stem}-print-2020.pdf", "2020", "11.0.0.9136", MODES["2020"][1],
                     0, "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or not PRINT_JOB.fullmatch(doc["job_id"])):
        raise ValueError("The registered page-border Print conditions differ")
    note = raw.decode()
    conditions = "engine 2020 / 한컴 11.0.0.9136 / PrintMethod 0 / one-up, 각 전체 한 쪽"
    quote = chr(96)
    expected = (stem, doc["job_id"], quote + doc["source_sha256"] + quote, quote + doc["pdf_sha256"] + quote)
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in note.splitlines()
            if line.startswith(f"| {stem} |")]
    if (conditions not in note or len(rows) != 1 or len(rows[0]) != 5
            or not PRINT_JOB.fullmatch(rows[0][1]) or tuple(rows[0][i] for i in (0, 2, 3, 4)) != expected):
        raise ValueError("The archived page-border job does not bind the frozen HWP and PDF")
    source = checked_asset(read, revision, path, doc["source_sha256"])
    data = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    if len(data) != doc["pdf_bytes"] or layout_source(source, doc) != "2022":
        raise ValueError("The archived page-border size or saved layout differs")
    verify_source(source, revision, read)
    verify_physical_page(data, stem)
