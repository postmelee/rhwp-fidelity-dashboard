"""Verify the HWP resources and paired independent Prints for the #3587 form."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from struct import unpack_from
import zlib

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp


FOLDER = "mydocs/pr/assets/coanchored_float_outer_frame_20261020"
REPORT = f"{FOLDER}/provenance.json"
INPUT = "samples/issue3587/c-form-labnote-001-stage11-filled.hwp"
TWIN = INPUT + "x"


def verify_resources(source, revision, read):
    import olefile

    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
        link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        script = hwp.openstream("Scripts/DefaultJScript").read(137)
    if (link[:2] != bytes(2) or sha256(link).hexdigest() !=
            "ed2818f7461cdc18cfc9932832d7e1a2741dc02f0e69b2603cb2859006fd4b27"):
        raise ValueError("The original #3587 link-document stream differs")
    if sha256(script).hexdigest() != "1aa01fb10197cfd3ef4406d62e34b98717d4793e9e756c9e0cf32a1c055612c9":
        raise ValueError("The original #3587 script differs")
    decoder = zlib.decompressobj(-15)
    record = decoder.decompress(script, 273)
    units, = unpack_from("<I", record)
    end = 4 + 2 * units
    declarations = "var Documents = XHwpDocuments;\r\nvar Document = Documents.Active_XHwpDocument;\r\n"
    if (not decoder.eof or record[4:end].decode("utf-16-le") != declarations or
            sha256(record[end:]).hexdigest() != "4daf7ed8a600a3cf2a3af2a5cb99a825c2d5098432d33ecd488a0d7cf07e90f2"):
        raise ValueError("The archived #3587 script has changed the declarations or empty callback")
    blank["DocOptions/_LinkDoc"] = link
    blank["Scripts/DefaultJScript"] = script
    verify_self_contained_hwp(source, blank)


def verify_twinned_pages(first, second, count):
    import pypdfium2

    digests = []
    with pypdfium2.PdfDocument(first) as hwp, pypdfium2.PdfDocument(second) as hwpx:
        if len(hwp) != count or len(hwpx) != count:
            raise ValueError("The archived #3587 Prints have a different page count")
        for left, right in zip(hwp, hwpx, strict=True):
            with closing(left.get_textpage()) as left_text, closing(right.get_textpage()) as right_text:
                if (left.get_size(), left.get_rotation(), left_text.get_text_range()) != (
                        right.get_size(), right.get_rotation(), right_text.get_text_range()):
                    raise ValueError("The archived #3587 Print pages differ in geometry or text")
            for dpi in (96, 192):
                with closing(left.render(scale=dpi / 72, prefer_bgrx=True)) as a:
                    with closing(right.render(scale=dpi / 72, prefer_bgrx=True)) as b:
                        first_hash = sha256(a.buffer).hexdigest()
                        if (a.width, a.height, a.stride, a.format, first_hash) != (
                                b.width, b.height, b.stride, b.format, sha256(b.buffer).hexdigest()):
                            raise ValueError("The #3587 HWP Print differs from the self-contained HWPX Print")
                        digests.append(first_hash)
    return digests
