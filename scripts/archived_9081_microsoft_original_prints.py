"""Verify the Microsoft Print PDFs of the paired #9076 HWP documents."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import re
from struct import unpack_from
import zlib

from hwp_print_alias import BLANK_STREAMS, records, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REPORT = "mydocs/pr/archives/pr_9081_review.md"
VERSION = "12.0.0.535"
MODE = "microsoft_print_to_pdf_one_up"
METHOD = "not recorded"
HWP = "samples/issue9076/textbox_unfilled_field_tac_tables"
LOCAL_FIELD = {
    f"{HWP}.hwp": "8e57a976ec33866f9bba65b06eaf90d421694db6971a8b1405b9a9ed8bc656d5",
    f"{HWP}_nofield.hwp": None,
}
STOCK_LINK = "c1dcdd7d8c2a5d273f73cca0b55d798344bf94f5834c1a6b852cb0ee709278d7"
STOCK_SCRIPT = "039580e3aadc69199e16093c2e9137e073439d01936150bd7606bf1f6c549d06"
ORIGINAL_PAPER = (595.28, 841.86)


def archive_pairs(report):
    normalized = " ".join(report.decode().split())
    statements = ('한/글 2022 `12.0.0.535`의 저장본과 동일 제품의 Microsoft Print to PDF 출력이다.',
                  '두 문서 모두 전체 1쪽이고 인쇄 글자는 없다.')
    if not all(statement in normalized for statement in statements):
        raise ValueError("The reviewer does not attest original Hancom 2022 Print and page count")
    pattern = (
        r"^\| `(samples/issue9076/[^ `]+\.hwp)` · `(pdf/issue9076/[^ `]+-2022\.pdf)`"
        r" \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|$"
    )
    rows = re.findall(pattern, report.decode(), re.MULTILINE)
    if len(rows) != len(LOCAL_FIELD) or {row[0] for row in rows} != set(LOCAL_FIELD):
        raise ValueError("The archived original HWP and Print rows differ")
    return {path: (pdf, source_sha, pdf_sha) for path, pdf, source_sha, pdf_sha in rows}


def matches(report, source):
    return report == REPORT and source in LOCAL_FIELD


def print_conditions(source):
    assert source in LOCAL_FIELD
    return VERSION, MODE, METHOD


def print_engine(source):
    assert source in LOCAL_FIELD
    return "2022"


def verify_print(document, report, read):
    import olefile
    import pypdfium2
    from pypdfium2 import raw as pdfium

    path = document["input"]
    if not matches(document["reference_evidence"], path):
        raise ValueError("Unknown #9076 original Print")
    fields = ("reference_revision", "hancom", "hancom_version", "print_mode", "print_method",
              "input_preprocess", "compat", "pages", "job_id", "reference_evidence_sha256")
    conditions = (FIXED, "2022", VERSION, MODE, METHOD, "not recorded", "2022", 1, None,
                  sha256(report).hexdigest())
    if tuple(document.get(field) for field in fields) != conditions:
        raise ValueError("The Microsoft Print conditions differ from the archived review")
    pdf, source_sha, pdf_sha = archive_pairs(report)[path]
    if (document["pdf"], document["source_sha256"], document["pdf_sha256"]) != (pdf, source_sha, pdf_sha):
        raise ValueError("The reviewed report does not bind the exact original and Print")
    source = checked_asset(read, FIXED, path, source_sha)
    printed = checked_asset(read, FIXED, pdf, pdf_sha)
    if len(printed) != document["pdf_bytes"] or layout_source(source, document) != "2022":
        raise ValueError("The saved HWP format or Print byte count differs")
    blank = {stream: read(FIXED, "src/parser/hwpx/blank2010_assets/" + name)
             for stream, name in BLANK_STREAMS.items()}
    with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
        for stream, digest in (("DocOptions/_LinkDoc", STOCK_LINK), ("Scripts/DefaultJScript", STOCK_SCRIPT)):
            data = hwp.openstream(stream).read(525)
            if sha256(data).hexdigest() != digest:
                raise ValueError("A reviewed factory resource changed")
            blank[stream] = data
        page_settings = [data for tag, data in records(zlib.decompress(hwp.openstream("BodyText/Section0").read(), -15))
                         if tag == 73]
        if len(page_settings) != 1 or tuple(value / 100 for value in unpack_from("<II", page_settings[0])) != ORIGINAL_PAPER:
            raise ValueError("The stored A4 page dimensions differ")
    verify_self_contained_hwp(source, blank, local_field_sha256=LOCAL_FIELD[path])
    with pypdfium2.PdfDocument(printed) as result:
        if (len(result), result.get_metadata_value("Producer")) != (1, "Microsoft: Print To PDF"):
            raise ValueError("The original Microsoft Print product or sheet count differs")
        with closing(result[0]) as page, closing(page.get_textpage()) as text:
            if (any(abs(a - b) > 0.1 for a, b in zip(page.get_size(), ORIGINAL_PAPER, strict=True))
                    or page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                    or text.get_text_range().strip()):
                raise ValueError("The claimed text-free full-size Print sheet differs")
            objects = Counter(obj.type for obj in page.get_objects(max_depth=3))
            if not objects[pdfium.FPDF_PAGEOBJ_PATH] or set(objects) - {pdfium.FPDF_PAGEOBJ_PATH}:
                raise ValueError("The Print PDF contains unexpected drawing objects")
