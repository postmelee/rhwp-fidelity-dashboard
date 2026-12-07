"""Recognize a restricted HWP5 package whose Print inputs do not depend on its path."""
from hashlib import sha256
from io import BytesIO
import re
from struct import unpack_from
import zlib


BLANK_STREAMS = {
    "DocOptions/_LinkDoc": "doc_options_link_doc.bin",
    "Scripts/DefaultJScript": "scripts_default_jscript.bin",
    "Scripts/JScriptVersion": "scripts_jscript_version.bin",
}
HWPX_ORIGIN_STREAM = "RhwpHwpxOrigin"
STATIC_STREAMS = {"FileHeader", "DocInfo", "\x05HwpSummaryInformation", "HwpSummaryInformation",
                  "PrvText", "PrvImage", "RhwpLineSegTags", "XhwpHwpxOrigin", HWPX_ORIGIN_STREAM, *BLANK_STREAMS}
MAX_STREAM = 32 * 1024 * 1024


def records(data):
    offset = 0
    while offset < len(data):
        if len(data) - offset < 4:
            if not any(data[offset:]):
                return
            raise ValueError("Truncated HWP record header")
        header, = unpack_from("<I", data, offset)
        if header == 0 and not any(data[offset:]):
            return
        offset += 4
        tag, size = header & 1023, header >> 20
        if size == 4095:
            if len(data) - offset < 4:
                raise ValueError("Truncated HWP extended record header")
            size, = unpack_from("<I", data, offset)
            offset += 4
        if tag < 16 or offset + size > len(data):
            raise ValueError("Invalid HWP alias record")
        yield tag, memoryview(data)[offset:offset + size]
        offset += size


def verify_embedded_image_references(image_records, images, unused_images):
    referenced = set()
    for entry in image_records:
        if len(entry) < 6 or entry[0] & 15 != 1:
            raise ValueError("HWP image record is not embedded")
        storage_id, extension_size = unpack_from("<HH", entry, 2)
        extension = str(bytes(entry[6:]), "utf-16le", errors="replace")
        if len(entry) != 6 + extension_size * 2 or not re.fullmatch(r"(?i:bmp|gif|jpe?g|png)", extension):
            raise ValueError("HWP embedded image record has an invalid extension")
        referenced.add(f"BinData/BIN{storage_id:04X}.{extension}".casefold())
    available = {image.casefold() for image in images}
    unused = {image.casefold() for image in unused_images}
    if (len(referenced) != len(image_records) or len(available) != len(images)
            or referenced & unused or referenced | unused != available):
        raise ValueError("HWP image references or expected unused streams differ")


def verify_self_contained_hwp(raw, blank, *, local_field_sha256=None, unused_images=(), validate_hyperlink=None,
                              validate_formula=None):
    import olefile

    try:
        with olefile.OleFileIO(BytesIO(raw), raise_defects=olefile.DEFECT_INCORRECT) as doc:
            header = doc.openstream("FileHeader").read(40)
            if len(header) != 40 or header[:32].rstrip(b"\0") != b"HWP Document File" or header[35] != 5:
                raise ValueError("Expected an ordinary HWP5 document")
            flags, = unpack_from("<I", header, 36)
            if flags & ~1:
                raise ValueError("Unsupported HWP alias flags")

            def stream(path):
                data = doc.openstream(path).read(MAX_STREAM + 1)
                if len(data) > MAX_STREAM:
                    raise ValueError("HWP alias stream exceeds its byte limit")
                if flags & 1:
                    decoder = zlib.decompressobj(-15)
                    data = decoder.decompress(data, MAX_STREAM + 1)
                    if len(data) > MAX_STREAM or not decoder.eof:
                        raise ValueError("Invalid compressed HWP alias stream")
                return data

            paths = {"/".join(parts) for parts in doc.listdir()}
            body = {p for p in paths if re.fullmatch(r"BodyText/Section[0-9]+", p)}
            images = {p for p in paths if re.fullmatch(r"BinData/BIN[0-9A-Fa-f]{4}[.](?i:bmp|gif|jpe?g|png)", p)}
            if not body or paths - STATIC_STREAMS - body - images:
                raise ValueError("Unsupported HWP alias streams")
            if HWPX_ORIGIN_STREAM in paths and doc.openstream(HWPX_ORIGIN_STREAM).read(2) not in (b"1", b"2"):
                raise ValueError("Unsupported rhwp HWPX-origin marker")
            if any(path not in paths or doc.openstream(path).read(len(data) + 1) != data for path, data in blank.items()):
                raise ValueError("HWP alias has nondefault links or scripts")
            image_records = [value for tag, value in records(stream("DocInfo")) if tag == 18]
            if unused_images:
                verify_embedded_image_references(image_records, images, unused_images)
            elif (len(image_records) != len(images)
                  or any(len(data) < 2 or data[0] & 15 != 1 for data in image_records)):
                raise ValueError("HWP alias has an external or unknown binary resource")
            local_fields = 0
            for path in sorted(body):
                for tag, data in records(stream(path)):
                    if tag == 71 and len(data) >= 4 and bytes(data[:4]) == b"klc%" and local_field_sha256:
                        if sha256(data).hexdigest() != local_field_sha256:
                            raise ValueError("HWP local ClickHere field differs from the archived fixture")
                        local_fields += 1
                    elif tag == 71 and bytes(data[:4]) == b"klh%" and validate_hyperlink is not None:
                        validate_hyperlink(data)
                    elif tag == 71 and bytes(data[:4]) == b"umf%" and validate_formula is not None:
                        validate_formula(data)
                    elif tag == 84 or tag == 71 and (len(data) < 4 or data[3] == ord("%")):
                        raise ValueError("HWP alias has a dynamic field or an embedded OLE object")
            if local_field_sha256 and local_fields != 1:
                raise ValueError("Expected one archived local ClickHere field")
    except (OSError, zlib.error) as error:
        raise ValueError("Malformed HWP alias package") from error
