"""Verify the HWP declarations and PDF hyperlink annotations in two desktop Print originals."""

from hashlib import sha256
from io import BytesIO
import re
from struct import unpack_from
from urllib.parse import urlsplit
import zlib

from archived_9074_annotations import pdf_uri_digests
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp


HWP_DECLARATION_PRINTS = {
    "samples/issue8934/square_host_lane_tail.hwp": (),
    "samples/issue8939/attach_form_reset.hwp": (
        "230e8850a8c2334f48f0b049b9c2e916a18eab948c43cc4dcb023f45ae7e26cb",
        "78ed4f06f54a7651ca90fa8f2fe24c70faff9e28b4e8c5662c626b3aa67ff13f",
    ),
}


def declaration_script(raw):
    import olefile

    with olefile.OleFileIO(BytesIO(raw), raise_defects=olefile.DEFECT_INCORRECT) as source:
        script = source.openstream("Scripts/DefaultJScript").read(86)
    if sha256(script).hexdigest() != "63bd6cef5092b8a28754c36955fdc9e753fa6b7d5fe4a323d20609d31e7c5dc0":
        raise ValueError("The HWP script differs from the archived declaration stream")
    record = zlib.decompress(script, -15)
    units, = unpack_from("<I", record)
    end = 4 + 2 * units
    expected = "var Documents = XHwpDocuments; var Document = Documents.Active_XHwpDocument;".split()
    if record[4:end].decode("utf-16-le").split() != expected or record[end:] != bytes(12) + b"\xff" * 4:
        raise ValueError("The HWP stream contains more than the two reviewed declarations")
    return script


def verify_declaration_hwp(raw, path, revision, read):
    blank = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{name}") for stream, name in BLANK_STREAMS.items()}
    blank["DocOptions/_LinkDoc"] = bytes(524)
    blank["Scripts/DefaultJScript"] = declaration_script(raw)
    expected_fields = HWP_DECLARATION_PRINTS[path]
    fields, links = [], []

    def verify_hyperlink(record):
        identifier = sha256(record).hexdigest()
        if identifier not in expected_fields:
            raise ValueError("A serialized HWP hyperlink differs from the reviewed annotation")
        units, = unpack_from("<H", record, 9)
        end = 11 + 2 * units
        if end + 4 > len(record):
            raise ValueError("Truncated HWP hyperlink command")
        command = bytes(record[11:end]).decode("utf-16-le")
        match = re.fullmatch(r"(https?\\://[^\\\s;]+);1;0;0;", command)
        if match is None:
            raise ValueError("The archived HWP hyperlink uses a different command format")
        uri = match[1].replace("\\:", ":", 1)
        url = urlsplit(uri)
        if not url.hostname or url.username or url.password:
            raise ValueError("The archived HWP hyperlink has an invalid web authority")
        fields.append(identifier)
        links.append(sha256(uri.encode()).hexdigest())

    verify_self_contained_hwp(raw, blank, validate_hyperlink=verify_hyperlink)
    if sorted(fields) != sorted(expected_fields):
        raise ValueError("The original has a different set of reviewed HWP hyperlinks")
    return links


def verify_declaration_pdf(document, links):
    if sorted(pdf_uri_digests(document)) != sorted(links):
        raise ValueError("The desktop Print does not contain the exact HWP link annotations")
