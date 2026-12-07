"""Check the original desktop Prints for the #8593 and #8594 HWP controls."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import PurePosixPath
from struct import pack, unpack_from
import zlib

from archived_page_border_hwp import PRINT_JOB, SCRIPT_SHA256
from hwp_print_alias import BLANK_STREAMS, MAX_STREAM, records, verify_embedded_image_references, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source


FOLDER = "mydocs/pr/assets/hyunmyungjanelee-20261106"
REPORT = f"{FOLDER}/input-reference-pairs.json"
BASE = "samples/ta-pic-001-r.hwp"
BASE_SHA256 = "6398447d985de6c498c0f8ec2d9805571822af269b24629d13536b90bba1c538"
SOFT = "samples/issue8593/picture_soft_edge.hwp"
LINK = "samples/issue8594/bindata_link_shift.hwp"
LINK_RECORD_SHA256 = "9e76a5f176926ef2382dd8c5acbfb4c9a596dad3166182c763eb060f607a4155"
PROFILES = {
    SOFT: ("8593", 130),
    LINK: ("8594", 74),
}


def matches(report, source):
    return report == REPORT and source in PROFILES


def picture_body(parent, insert_link):
    """Apply the documented changes to the two pictures in the frozen original."""
    result = []
    pictures = 0
    for tag, payload in parent:
        if tag == 85:
            if len(payload) != 91 or unpack_from("<H", payload, 71)[0] != pictures + 1:
                raise ValueError("The parent does not have two ordered embedded pictures")
            if insert_link:
                payload = payload[:71] + pack("<H", pictures + 2) + payload[73:]
            else:
                radius = 300.0 if pictures == 0 else 500.0
                end = len(payload) if pictures == 0 else len(payload) - 1
                payload = payload[:78] + pack("<If", 4, radius) + payload[82:end]
            pictures += 1
        result.append((tag, payload))
    if pictures != 2:
        raise ValueError("Expected both internal picture records")
    return result


def verified_source(original, source, revision, read, insert_link):
    import olefile

    with closing(olefile.OleFileIO(BytesIO(original))) as opened, closing(olefile.OleFileIO(BytesIO(source))) as changed:
        old_paths = {"/".join(path) for path in opened.listdir()}
        new_paths = {"/".join(path) for path in changed.listdir()}
        body_path, info_path = "BodyText/Section0", "DocInfo"
        expected_changes = {body_path, info_path} if insert_link else {body_path}
        if old_paths != new_paths or {path for path in old_paths if opened.openstream(path).read()
                                      != changed.openstream(path).read()} != expected_changes:
            raise ValueError("The picture fixture changed content outside the documented records")

        def unpack(doc, path):
            decoder = zlib.decompressobj(-15)
            raw = decoder.decompress(doc.openstream(path).read(MAX_STREAM + 1), MAX_STREAM + 1)
            if len(raw) > MAX_STREAM or not decoder.eof:
                raise ValueError("The picture fixture stream is not complete")
            return [(tag, bytes(data)) for tag, data in records(raw)]

        blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + name)
                 for stream, name in BLANK_STREAMS.items()}
        link = opened.openstream("DocOptions/_LinkDoc").read(525)
        script = opened.openstream("Scripts/DefaultJScript").read(86)
        if len(link) != 524 or link[:2] != bytes(2) or sha256(script).hexdigest() != SCRIPT_SHA256:
            raise ValueError("The frozen parent link marker or default script is different")
        blank.update({"DocOptions/_LinkDoc": link, "Scripts/DefaultJScript": script})
        verify_self_contained_hwp(original, blank)
        parent_info = unpack(opened, info_path)
        parent_images = [data for tag, data in parent_info if tag == 18]
        verify_embedded_image_references(parent_images, [p for p in old_paths if p.startswith("BinData/")], ())
        if unpack(changed, body_path) != picture_body(unpack(opened, body_path), insert_link):
            raise ValueError("The displayed pictures do not reference the expected embedded streams")
        if insert_link:
            changed_info = unpack(changed, info_path)
            tag, external = changed_info.pop(2)
            mapping_tag, counts = parent_info[1]
            parent_info[1] = (17, pack("<I", 3) + counts[4:])
            if (tag != 18 or sha256(external).hexdigest() != LINK_RECORD_SHA256
                    or mapping_tag != 17 or counts[:4] != pack("<I", 2) or changed_info != parent_info):
                raise ValueError("Expected only the unused external BinData slot and its count")


def verify_print(doc, raw, read):
    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown archived picture Print")
    revision = doc["reference_revision"]
    issue, tiles = PROFILES[source]
    stem = PurePosixPath(source).stem
    pdf_path = f"pdf/issue{issue}/{stem}-2020.pdf"
    fields = ("pdf", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")
    if (tuple(doc[field] for field in fields) != (pdf_path, "2020", "11.0.0.9136", MODES["2020"][1], 0,
                                                 "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or not PRINT_JOB.fullmatch(doc.get("job_id", ""))):
        raise ValueError("The archived picture Print conditions differ")
    matching = [row for row in json.loads(raw) if row["input"] == source]
    if matching != [dict(key=stem, input=source, input_sha256=doc["source_sha256"],
                          reference=pdf_path, reference_sha256=doc["pdf_sha256"])]:
        raise ValueError("The reviewed pair does not bind the exact original and PDF")

    provenance = json.loads(read(revision, pdf_path.removesuffix(".pdf") + ".provenance.json"))
    identity = ("input", "input_sha256", "job_id", "engine", "pdf_sha256")
    if tuple(provenance[field] for field in identity) != (
            source, doc["source_sha256"], doc["job_id"], "2020", doc["pdf_sha256"]):
        raise ValueError("The original Print receipt differs from the reviewed pair")
    settings = provenance
    if source == LINK:
        terminal = json.loads(read(revision, f"{FOLDER}/desktop-reference-results.json"))
        result, = [row for row in terminal if row["job_id"] == doc["job_id"]]
        if result != provenance or result["status"] != "succeeded":
            raise ValueError("The original link-slot Print did not finish with the archived PDF")
        settings = result["result"]
    settings_fields = ("hancom_version", "pdf_print_method", "pdf_output_mode", "bytes")
    if tuple(settings[field] for field in settings_fields) != ("11.0.0.9136", 0, MODES["2020"][1], doc["pdf_bytes"]):
        raise ValueError("The archived Print job settings differ from the registered Print")

    original = checked_asset(read, revision, BASE, BASE_SHA256)
    hwp = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if len(pdf) != doc["pdf_bytes"] or layout_source(hwp, doc) != "2022":
        raise ValueError("The archived picture Print size or original layout differs")
    verified_source(original, hwp, revision, read, source == LINK)

    import pypdfium2
    from pypdfium2 import raw as pdfium

    with pypdfium2.PdfDocument(pdf) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("Expected the entire original Hancom 2020 Print")
        with closing(document[0]) as page:
            objects = Counter(obj.type for obj in page.get_objects(max_depth=5))
            expected = {pdfium.FPDF_PAGEOBJ_TEXT: 18, pdfium.FPDF_PAGEOBJ_PATH: 10, pdfium.FPDF_PAGEOBJ_IMAGE: tiles}
            if page.get_size() != (595, 841) or page.get_rotation() != 0 or objects != expected:
                raise ValueError("The archived page differs from the reviewed full A4 picture Print")
