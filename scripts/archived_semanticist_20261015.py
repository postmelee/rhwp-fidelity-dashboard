"""Verify the original desktop Prints of the 2026-10-15 synthetic fixture review."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re

from archived_coanchored_hwp import verify_twinned_pages
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source


ROOT = "tests/fixtures/semanticist21_20261015"
PDF_ROOT = "pdf/semanticist21-20261015"
REPORT = "mydocs/pr/assets/semanticist21_20261015/README.md"
UNRECORDED = "not recorded"
WIDTH_HWP = f"{ROOT}/pr7673-width-hancom.hwp"
WIDTH_LINK = "cd2622edc2d754cab8d0f2041627c3303d30e38610e767297b516987a8d30686"
ROW = re.compile(
    r"^\| \[([^\]]+)\]\(\.\./\.\./\.\./\.\./([^)]+)\) \| `([a-f0-9]{64})`"
    r" \| \[([^\]]+)\]\(\.\./\.\./\.\./\.\./([^)]+)\) \| `([a-f0-9]{64})` \| ([0-9]+) / ([0-9]+) \|$"
)


def matches(report, source):
    path = PurePosixPath(source)
    return (report == REPORT and str(path.parent) == ROOT and path.suffix in (".hwp", ".hwpx")
            and re.fullmatch(r"pr(?:7663|7670|7671|7673)-[a-z0-9-]+", path.stem) is not None)


def original_row(note, source):
    rows = [match.groups() for line in note.splitlines() if (match := ROW.fullmatch(line)) and match[1] == source]
    if len(rows) != 1:
        raise ValueError("Expected one typed desktop Print row matching the frozen source path")
    path, linked_path, source_sha, filename, pdf, pdf_sha, size, pages = rows[0]
    if path != linked_path or pdf != f"{PDF_ROOT}/{filename}" or filename != PurePosixPath(filename).name:
        raise ValueError("Archive row refers to a different original or physical Print")
    return source_sha, pdf, pdf_sha, int(size), int(pages)


def verify_print(doc, raw, read, verify_hwpx):
    import olefile
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown original synthetic Print")
    revision = doc["reference_revision"]
    note = raw.decode()
    if "Hancom Office2020 MCP managed direct DLL host, PrintMethod0 / one_up" not in " ".join(note.split()):
        raise ValueError("The synthetic fixture note does not identify the desktop Print conditions")

    source_sha, pdf_path, pdf_sha, size, pages = original_row(note, source)
    expected = (source_sha, pdf_path, pdf_sha, size, pages, "2020", UNRECORDED, MODES["2020"][1], 0, UNRECORDED, "2022")
    fields = ("source_sha256", "pdf", "pdf_sha256", "pdf_bytes", "pages", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "compat")
    if tuple(doc[field] for field in fields) != expected or type(doc["print_method"]) is not int or "job_id" in doc:
        raise ValueError("The typed archived Print row does not match the registered case")

    original = checked_asset(read, revision, source, source_sha)
    pdf = checked_asset(read, revision, pdf_path, pdf_sha)
    if len(pdf) != size or layout_source(original, doc) != "2022":
        raise ValueError("The archived size or original layout is different")
    if source.endswith(".hwpx"):
        verify_hwpx(original, accept_empty_layout_field=True)
    else:
        blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + name)
                 for stream, name in BLANK_STREAMS.items()}
        if source == WIDTH_HWP:
            with closing(olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT)) as hwp:
                link = hwp.openstream("DocOptions/_LinkDoc").read(525)
            if len(link) != 524 or link[:2] != bytes(2) or sha256(link).hexdigest() != WIDTH_LINK:
                raise ValueError("The reviewed width-control link marker differs")
            blank["DocOptions/_LinkDoc"] = link
            twin_sha, twin_pdf, twin_pdf_sha, twin_size, twin_pages = original_row(note, source + "x")
            verify_hwpx(checked_asset(read, revision, source + "x", twin_sha), accept_empty_layout_field=True)
            twin = checked_asset(read, revision, twin_pdf, twin_pdf_sha)
            if len(twin) != twin_size or twin_pages != pages:
                raise ValueError("The separate HWPX Print differs from the archived width control")
            verify_twinned_pages(pdf, twin, pages)
        verify_self_contained_hwp(original, blank)

    with pypdfium2.PdfDocument(pdf) as result:
        if (len(result) != pages or result.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or not re.fullmatch(r"Hwp 2020 (?:[0-9]+\.){3}[0-9]+", result.get_metadata_value("Creator"))):
            raise ValueError("The original 2020 desktop Print metadata or physical page count differs")
        for ordinal in range(pages):
            with closing(result[ordinal]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() != 0:
                    raise ValueError("Expected the original full A4 page")
