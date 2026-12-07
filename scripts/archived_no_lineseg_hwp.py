"""Verify the original 2020 Prints preserved for the thirteen #7642 picture fixtures."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from itertools import permutations
from math import sqrt
from pathlib import PurePosixPath
from struct import unpack_from
import unicodedata
import zlib

from archived_page_border_hwp import PRINT_JOB, SCRIPT_SHA256
from hwp_print_alias import BLANK_STREAMS, MAX_STREAM, records, verify_embedded_image_references, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source


ROOT = "tests/fixtures/issue_7642/no-ls"
REPORT = f"{ROOT}/README.md"
UNRECORDED = "not recorded"
EXTENDED_TEXT_CONTROLS = frozenset((*range(1, 10), 11, 12, *range(14, 24)))
STEMS = frozenset((
    "normalized-quarter-reflow-false", "normalized-quarter-reflow-true",
    "picture-flow-same-row-no-ls", "picture-flow-wrapped-row-no-ls", "picture-flow-center-row-no-ls",
    "picture-flow-authored-break-no-ls", "picture-flow-column-transition-no-ls",
    "picture-flow-mixed-center-row-no-ls", "picture-flow-mixed-end-picture-no-ls",
    "picture-flow-outer-margin-row-no-ls", "picture-flow-tail-gap-boundary-no-ls",
    "picture-flow-tail-gap-only-fit-no-ls", "picture-flow-relative-font-row-no-ls",
))


def matches(report, source):
    path = PurePosixPath(source)
    return report == REPORT and str(path.parent) == ROOT and path.suffix == ".hwp" and path.stem in STEMS


def words(text):
    return Counter(char for char in unicodedata.normalize("NFKC", text) if char.isalnum())


def paragraph_text(payload):
    units = memoryview(payload).cast("H")
    text = bytearray()
    index = 0
    while index < len(units):
        unit = units[index]
        if unit == 13:
            break
        if unit >= 32:
            text.extend(payload[index * 2:index * 2 + 2])
        index += 8 if unit in EXTENDED_TEXT_CONTROLS else 1
    return text.decode("utf-16le")


def source_content(data, revision, read):
    import olefile
    from PIL import Image

    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + name)
             for stream, name in BLANK_STREAMS.items()}
    with closing(olefile.OleFileIO(BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT)) as hwp:
        link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        script = hwp.openstream("Scripts/DefaultJScript").read(86)
        if len(link) != 524 or link[:2] != bytes(2) or sha256(script).hexdigest() != SCRIPT_SHA256:
            raise ValueError("The original scope has a different link marker or stored script")
        blank.update({"DocOptions/_LinkDoc": link, "Scripts/DefaultJScript": script})
        verify_self_contained_hwp(data, blank)
        compressed = unpack_from("<I", hwp.openstream("FileHeader").read(40), 36)[0] & 1

        def read_stream(path):
            stream = hwp.openstream(path).read(MAX_STREAM + 1)
            if len(stream) > MAX_STREAM:
                raise ValueError("Unexpected large picture fixture stream")
            if compressed:
                decoder = zlib.decompressobj(-15)
                stream = decoder.decompress(stream, MAX_STREAM + 1)
                if len(stream) > MAX_STREAM or not decoder.eof:
                    raise ValueError("Incomplete picture fixture stream")
            return stream

        paths = ["/".join(entry) for entry in hwp.listdir()]
        embedded = [path for path in paths if path.startswith("BinData/")]
        definitions = [payload for tag, payload in records(read_stream("DocInfo")) if tag == 18]
        verify_embedded_image_references(definitions, embedded, ())
        bodies = [path for path in paths if path.startswith("BodyText/")]
        body = [record for path in bodies for record in records(read_stream(path))]
        if any(tag == 69 for tag, _ in body):
            raise ValueError("The archived picture control must have no saved line segments")
        pictures = [unpack_from("<H", payload, 71)[0] for tag, payload in body if tag == 85]
        if not 1 <= len(pictures) <= 2 or any(not 1 <= picture <= len(definitions) for picture in pictures):
            raise ValueError("Expected only the original embedded picture references")
        text = words("".join(paragraph_text(payload) for tag, payload in body if tag == 67))
        images = []
        for picture in pictures:
            ref = definitions[picture - 1]
            storage, = unpack_from("<H", ref, 2)
            extension = bytes(ref[6:]).decode("utf-16le")
            filename, = [name for name in embedded if name.casefold() == f"BinData/BIN{storage:04X}.{extension}".casefold()]
            image = hwp.openstream(filename).read(MAX_STREAM + 1)
            try:
                image = zlib.decompress(image, -15)
            except zlib.error:
                pass
            with Image.open(BytesIO(image)) as decoded:
                images.append(decoded.convert("RGB"))
    return text, images


def texture(image):
    from PIL import Image

    pixels = list(image.convert("L").resize((48, 48), Image.Resampling.BILINEAR).tobytes())
    mean = sum(pixels) / len(pixels)
    centered = [value - mean for value in pixels]
    norm = sqrt(sum(value * value for value in centered))
    if not norm:
        raise ValueError("Expected a recognizable image from the original fixture")
    return [value / norm for value in centered]


def match_pictures(source, printed):
    from PIL import ImageOps

    if len(source) != len(printed):
        raise ValueError("The independent Print has a different number of pictures")
    targets = [[texture(image) for image in (item, ImageOps.flip(item), ImageOps.mirror(item),
                                             ImageOps.flip(ImageOps.mirror(item)))] for item in printed]
    similarities = []
    for image in source:
        vector = texture(image)
        similarities.append([max(sum(a * b for a, b in zip(vector, option, strict=True)) for option in choices)
                             for choices in targets])
    if not any(all(similarities[index][target] >= 0.995 for index, target in enumerate(order))
               for order in permutations(range(len(printed)))):
        raise ValueError("The independent Print pictures differ from the original embedded bitmap content")


def verify_print(doc, raw, read):
    import pypdfium2
    from pypdfium2 import raw as pdfium

    path, revision = doc["input"], doc["reference_revision"]
    if not matches(doc["reference_evidence"], path):
        raise ValueError("Unknown archived #7642 Print fixture")
    stem = PurePosixPath(path).stem
    pdf_path = f"{ROOT}/{stem}-print-2020.pdf"
    fields = ("pdf", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")
    if (tuple(doc[field] for field in fields) != (pdf_path, "2020", UNRECORDED, MODES["2020"][1], 0,
                                                 UNRECORDED, "2022", 2)
            or type(doc["print_method"]) is not int or not PRINT_JOB.fullmatch(doc.get("job_id", ""))):
        raise ValueError("The original 2020 Print profile or recorded page count differs")

    note = raw.decode()
    if "같은 NO_LS 입력을 다시 MCP의 한컴 PrintMethod 0 / one-up으로 출력했다." not in " ".join(note.split()):
        raise ValueError("The archive does not identify independent Print of the same input")
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in note.splitlines()
            if line.startswith(f"| {stem} |")]
    if (len(rows) != 1 or len(rows[0]) != 5 or rows[0][2:] !=
            [doc["job_id"], "`" + doc["source_sha256"] + "`", "`" + doc["pdf_sha256"] + "`"]):
        raise ValueError("The original Print row does not bind the exact HWP and PDF hashes")

    source = checked_asset(read, revision, path, doc["source_sha256"])
    reference = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if len(reference) != doc["pdf_bytes"] or layout_source(source, doc) != "2022":
        raise ValueError("The retained original or Print size and layout differs")
    expected_text, expected_images = source_content(source, revision, read)
    printed_images = []
    printed_text = Counter()
    creator = "Hwp 2020 0.49.0.0" if stem == "picture-flow-same-row-no-ls" else "Hwp 2020 0.0.0.0"
    with pypdfium2.PdfDocument(reference) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                2, creator, "Hancom PDF 1.3.0.550"):
            raise ValueError("Expected both physical pages from the original 2020 Print")
        for ordinal in range(2):
            with closing(pdf[ordinal]) as page, closing(page.get_textpage()) as text:
                if page.get_size() != (595, 841) or page.get_rotation() != 0:
                    raise ValueError("Expected the whole original A4 page")
                printed_text.update(words(text.get_text_range()))
                for obj in page.get_objects(max_depth=4):
                    if obj.type == pdfium.FPDF_PAGEOBJ_IMAGE:
                        with closing(obj.get_bitmap(render=False)) as bitmap:
                            printed_images.append(bitmap.to_pil().convert("RGB"))
    if printed_text != expected_text:
        raise ValueError("The complete Print differs from the source letters and numbers")
    match_pictures(expected_images, printed_images)
