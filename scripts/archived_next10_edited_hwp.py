"""Verify the independent Prints of the remaining edited Next10 HWP controls."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from struct import unpack_from
import re

from hwp_print_alias import BLANK_STREAMS, STATIC_STREAMS, records, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source
from recovered_print_tables import NOTE_ATTESTATIONS, NOV5, note_paths


EDITED = "tests/fixtures/semanticist21_next10_review"
TABLES = "tests/fixtures/table_equal_cell_sizes"
BULLET = f"{EDITED}/paragraph-head-edited.hwp"
BULLET_NOTE = "mydocs/pr/assets/issue_8594/linked-picture-bullet-20261106/README.md"
PDF_ROOT = "pdf/semanticist21-20261105-next10"
PROFILES = {
    f"{EDITED}/footnote-shape-applied.hwp": ("footnote-shape-applied-hwp-2020.pdf", 2,
        "c1dcdd7d8c2a5d273f73cca0b55d798344bf94f5834c1a6b852cb0ee709278d7"),
    BULLET: ("paragraph-head-edited-hwp-2020.pdf", 1, ""),
    f"{TABLES}/original.hwp": ("equalize-original-2020.pdf", 7,
        "34b89c895e89298b0795eaecc901950e1bb24a40d41e0645d32a33599804ec46"),
    f"{TABLES}/uneven-height.hwp": ("uneven-height-original-2020.pdf", 1, ""),
    f"{TABLES}/uneven-width.hwp": ("uneven-width-original-2020.pdf", 1, ""),
}


def matches(report, path):
    return report == NOV5 and path in PROFILES


def verify_linked_bullet_source(doc, blank):
    image = "BinData/BIN0001.png"
    body = "BodyText/Section0"
    paths = {"/".join(parts) for parts in doc.listdir()}
    header = doc.openstream("FileHeader").read(40)
    if (header[:32].rstrip(b"\0") != b"HWP Document File" or header[35] != 5
            or unpack_from("<I", header, 36)[0] != 0 or paths - STATIC_STREAMS - {body, image}):
        raise ValueError("Unexpected streams or storage mode in the linked-bullet fixture")
    read = lambda path: doc.openstream(path).read()
    if (read("DocOptions/_LinkDoc") != blank["DocOptions/_LinkDoc"]
            or read("Scripts/JScriptVersion") != blank["Scripts/JScriptVersion"]
            or sha256(read("Scripts/DefaultJScript")).hexdigest() !=
            "17a46ab1a6e4ed76a21a0e9c8bf91d42e072907c4579ce8cb2c5a5de7bb9f064"):
        raise ValueError("Unexpected stored script or linked document marker")
    sources = [data for tag, data in records(read("DocInfo")) if tag == 18]
    if (len(sources) != 1 or sources[0][0] & 15 != 0 or sha256(sources[0]).hexdigest() !=
            "d86923dce9fb8694e3a8a9033c9b235b95443243d4e2ebd568099cb1a1da5c2b"
            or sha256(read(image)).hexdigest() != "1c717cf69901dc1ed4c6745c11860c6904546f8ad08a084469387ab2c4340b7f"):
        raise ValueError("The saved link-only BinData and inactive PNG differ")
    tags = {tag for tag, _ in records(read(body))}
    if tags != {66, 67, 68, 69, 71, 73, 74, 75}:
        raise ValueError("The original fixture includes unexpected body controls")


def verify_bullet_page(page, objects):
    from pypdfium2 import raw as pdfium

    if objects != {pdfium.FPDF_PAGEOBJ_TEXT: 206}:
        raise ValueError("The linked-bullet Print includes unexpected drawing objects")
    with closing(page.get_textpage()) as text:
        term = "Golf picture bullet"
        starts = [i for i in range(text.count_chars()) if text.get_text_range(i, len(term)) == term]
        if len(starts) != 1:
            raise ValueError("The linked-bullet Print omits or repeats the documented paragraph")
        x0, y0, _, y1 = text.get_charbox(starts[0])
        for index in range(text.count_chars()):
            if not text.get_text_range(index, 1).strip():
                continue
            left, bottom, _, top = text.get_charbox(index)
            overlap = max(0, min(y1, top) - max(y0, bottom))
            if overlap >= 0.6 * (y1 - y0) and left < x0 - 1:
                raise ValueError("The linked-bullet paragraph unexpectedly prints a preceding mark")


def verify_print(doc, raw, read):
    import olefile
    import pypdfium2
    from pypdfium2 import raw as pdfium

    path, revision = doc["input"], doc["reference_revision"]
    if not matches(doc["reference_evidence"], path):
        raise ValueError("Unknown remaining Next10 HWP Print")
    filename, pages, custom_link = PROFILES[path]
    pdf_path = f"{PDF_ROOT}/{filename}"
    fields = ("pdf", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")
    if (tuple(doc[field] for field in fields) != (pdf_path, "2020", "11.0.0.9136", MODES["2020"][1], 0,
                                                 "not recorded", "2022", pages)
            or type(doc["print_method"]) is not int or "job_id" in doc):
        raise ValueError("The archived Next10 HWP Print conditions differ")

    note = raw.decode()
    if not all(statement in " ".join(note.split()) for statement in NOTE_ATTESTATIONS[NOV5]):
        raise ValueError("The operator does not identify the Next10 desktop Print conditions")
    rows = [line for line in note.splitlines() if line.startswith(f"| `{path}` |") and pdf_path in note_paths(line, NOV5)]
    if len(rows) != 1 or re.findall(r"`([0-9a-f]{64})`", rows[0]) != [doc["source_sha256"], doc["pdf_sha256"]]:
        raise ValueError("The edited Next10 report does not bind both exact byte hashes")

    source = checked_asset(read, revision, path, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if len(pdf) != doc["pdf_bytes"] or layout_source(source, doc) != "2022":
        raise ValueError("The Next10 Print page source or layout differs")
    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + name)
             for stream, name in BLANK_STREAMS.items()}
    with closing(olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT)) as hwp:
        if path == BULLET:
            linked_note = read(revision, BULLET_NOTE).decode()
            if not all(term in linked_note for term in ("그림·문자 마커가 모두 없다", path, pdf_path,
                                                        doc["source_sha256"], doc["pdf_sha256"])):
                raise ValueError("The reviewed linked-bullet resource outcome is not bound to the original")
            verify_linked_bullet_source(hwp, blank)
        if custom_link:
            link = hwp.openstream("DocOptions/_LinkDoc").read(525)
            if len(link) != 524 or link[:2] != bytes(2) or sha256(link).hexdigest() != custom_link:
                raise ValueError("The scoped Next10 link marker differs from the reviewed source")
            blank["DocOptions/_LinkDoc"] = link
    if path != BULLET:
        verify_self_contained_hwp(source, blank)

    with pypdfium2.PdfDocument(pdf) as result:
        if (len(result), result.get_metadata_value("Creator"), result.get_metadata_value("Producer")) != (
                pages, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The original desktop release and physical page count differ")
        for ordinal in range(pages):
            with closing(result[ordinal]) as page:
                objects = Counter(obj.type for obj in page.get_objects(max_depth=3))
                if (page.get_size() != (595, 841) or page.get_rotation() != 0
                        or pdfium.FPDF_PAGEOBJ_TEXT not in objects
                        or objects.keys() - {pdfium.FPDF_PAGEOBJ_TEXT, pdfium.FPDF_PAGEOBJ_PATH}):
                    raise ValueError("The full Next10 Print page contains unexpected resources")
                if path == BULLET:
                    verify_bullet_page(page, objects)
