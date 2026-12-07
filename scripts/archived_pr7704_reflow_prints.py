"""Verify the three independent mixed-orientation Prints retained for #7704."""

from contextlib import closing
from io import BytesIO
from itertools import groupby
import json
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source


BASE = "tests/fixtures/pr7704_manual_reflow"
REPORT = f"{BASE}/README.md"
INDEX = f"{BASE}/MANIFEST.json"
UNKNOWN = "not recorded"
ARCHIVE = {f"{BASE}/6761-{name}.hwpx": (f"pdf/pr7704/6761-{name}-2020.pdf", count)
           for name, count in (("control", 103), ("shifted", 103), ("later", 104))}


def matches(report, source):
    return report == REPORT and source in ARCHIVE


def print_conditions(source):
    if source not in ARCHIVE:
        raise ValueError("Unknown #7704 reflow fixture")
    return UNKNOWN, UNKNOWN, UNKNOWN


def original_geometry(data):
    with ZipFile(BytesIO(data)) as package:
        sections = sorted((int(match[1]), path) for path in package.namelist()
                          if (match := re.fullmatch(r"Contents/section(\d+)\.xml", path)))
        sizes = []
        for _, path in sections:
            page, = [node for node in ElementTree.fromstring(package.read(path)).iter()
                     if node.tag.rsplit("}", 1)[-1] == "pagePr"]
            width, height = (int(page.get(key)) / 100 for key in ("width", "height"))
            orientation = page.get("landscape")
            if min(width, height) <= 0 or orientation not in {"WIDELY", "NARROWLY"}:
                raise ValueError("Unsupported #7704 stored physical page size")
            sizes.append((height, width) if orientation == "NARROWLY" else (width, height))
    return [size for size, _ in groupby(sizes)]


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown #7704 reflow control")
    pdf_path, pages = ARCHIVE[source]
    fields = ("pdf", "pages", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if tuple(doc[field] for field in fields) != (pdf_path, pages, "2022", "2020", UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN):
        raise ValueError("The archived #7704 Print conditions differ")
    note = raw.decode()
    if ("각 파일을 독립 한컴 2020에서 Print한 PDF와 비교했다." not in note
            or "control/shifted는 103쪽, later는 104쪽" not in note):
        raise ValueError("The original #7704 independent full Print is not attested")
    revision = doc["reference_revision"]
    cases = json.loads(read(revision, INDEX))["cases"]
    archived, = [row for row in cases if row["input"]["path"] == source]
    if (archived["input"]["sha256"], archived["pdf"]["path"], archived["pdf"]["sha256"], archived["compat"]) != (
            doc["source_sha256"], pdf_path, doc["pdf_sha256"], 2022):
        raise ValueError("The archived exact #7704 original and PDF differ")
    original = checked_asset(read, revision, source, doc["source_sha256"])
    output = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if layout_source(original, doc) != "2022" or len(output) != doc["pdf_bytes"]:
        raise ValueError("The #7704 archived saved layout or PDF length differs")
    verify_hwpx(original)
    geometry = original_geometry(original)
    sizes = []
    with pypdfium2.PdfDocument(output) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
                pages, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The retained #7704 PDF product or page count differs")
        for index in range(pages):
            with closing(printed[index]) as page:
                if page.get_cropbox() != page.get_mediabox() or page.get_rotation() != 0:
                    raise ValueError("A #7704 Print page is cropped or rotated")
                sizes.append(page.get_size())
    actual = [value for value, _ in groupby(sizes)]
    if len(actual) != len(geometry) or not all(
            abs(w - expected_w) <= 2 and abs(h - expected_h) <= 2
            for (w, h), (expected_w, expected_h) in zip(actual, geometry, strict=True)):
        raise ValueError("The #7704 Print sheet sizes and orientation sequence differ from the original layout")
