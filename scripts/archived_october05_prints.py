"""Verify the twelve frozen originals printed in the October 5 layout reviews."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import re

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source


UNKNOWN = "not recorded"
MODE = "hancom2020_pdf_driver_one_up"
ASSETS = "mydocs/pr/assets/semanticist21-20261005"
PDF = "pdf/semanticist21-20261005"
SMALLFIT = "tests/fixtures/issue7491/smallfit-measured.hwp"
SMALLFIT_COPY = f"{ASSETS}/pr7491/pr7491-smallfit.hwp"
LINK_SHA = "8653029c6bec79254e796cd6d5254928463f8f1d257dc4fc51500edd708649f9"
ARCHIVE = {
    SMALLFIT: (7491, "issue6190-smallfit-measured-2020.pdf"),
    SMALLFIT_COPY: (7491, "pr7491-smallfit-2020.pdf"),
    "samples/issue6190/center_align_first_line_indent.hwp": (7491, "issue6190-column-probe-2020.pdf"),
    "tests/fixtures/issue7491/center_align_first_line_indent_edited.hwp": (7491, "issue6190-column-insert-outer-2020.pdf"),
    **{f"{ASSETS}/pr7562/pr7562-axis-{name}.hwpx": (7562, f"pr7562-axis-{name}-hwpx-2020.pdf")
       for name in ("control-hwp3", "fixed-edited", "fixed-legacy-reexport", "fixed-long", "fixed-word")},
    f"{ASSETS}/pr7571/pr7571-anchor-fixed-before-table.hwp": (7571, "pr7571-anchor-fixed-before-table-hwp-2020.pdf"),
    f"{ASSETS}/pr7571/pr7571-anchor-fixed-column-table.hwpx": (7571, "pr7571-anchor-fixed-column-table-hwpx-2020.pdf"),
    "tests/fixtures/issue7571/column-table-outer-box.hwp": (7571, "pr7571-anchor-fixed-column-table-hwp-2020.pdf"),
}
TABLE_ROW = re.compile(
    r"^\| `([^`]+)` \| `([a-f0-9]{64})` \| `([^`]+\.pdf)` \| `([a-f0-9]{64})`"
    r" \| `[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}` \|$"
)


def matches(report, source):
    return source in ARCHIVE and report == f"mydocs/pr/archives/pr_{ARCHIVE[source][0]}_review.md"


def print_conditions(source):
    smallfit = source in {SMALLFIT, SMALLFIT_COPY}
    if smallfit:
        return "11.0.0.9136", MODE, 0
    if ARCHIVE[source][0] == 7562:
        return UNKNOWN, MODE, 0
    return UNKNOWN, UNKNOWN, UNKNOWN


def verify_hwp(original, read, revision, column):
    import olefile

    stock = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{name}")
             for stream, name in BLANK_STREAMS.items()}
    if column:
        with closing(olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT)) as hwp:
            link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        if len(link) != 524 or link[:2] != bytes(2) or sha256(link).hexdigest() != LINK_SHA:
            raise ValueError("The archived column fixture's pointer-free link record differs")
        stock["DocOptions/_LinkDoc"] = link
    verify_self_contained_hwp(original, stock)


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown October 5 layout Print")
    review, name = ARCHIVE[source]
    pdf_path = f"{PDF}/pr{review}/mcp/{name}"
    build, mode, method = print_conditions(source)
    effective = tuple(doc[field] for field in ("pdf", "pages", "compat", "hancom", "hancom_version",
                                              "print_mode", "print_method", "input_preprocess"))
    if effective != (pdf_path, 1, "2022", "2020", build, mode, method, UNKNOWN) or type(doc["print_method"]) is not type(method):
        raise ValueError("The October 5 layout Print conditions differ")
    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if layout_source(original, doc) != "2022" or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The saved October 5 layout or Print byte count differs")

    note = raw.decode()
    expected = (source, doc["source_sha256"], pdf_path, doc["pdf_sha256"])
    if review == 7491:
        link = (f"](../../../{source}), SHA-256 `{expected[1]}` → "
                f"[독립 Print PDF](../../../{pdf_path}), SHA-256 `{expected[3]}`.")
        if sum(line.startswith("- [") and line.endswith(link) for line in note.splitlines()) != 1:
            raise ValueError("The archived October column input and Print hashes differ")
        if source in {SMALLFIT, SMALLFIT_COPY}:
            donor_pdf = f"{PDF}/pr7491/mcp/{ARCHIVE[SMALLFIT][1]}"
            if (f"`{SMALLFIT}`와 Windows MCP engine2020의 Print(method0/one-up, 한컴11.0.0.9136," not in note
                    or original != checked_asset(read, revision, SMALLFIT, doc["source_sha256"])
                    or pdf != checked_asset(read, revision, donor_pdf, doc["pdf_sha256"])):
                raise ValueError("The exact one-up smallfit Print is not attested")
    else:
        rows = [row.groups() for line in note.splitlines() if (row := TABLE_ROW.fullmatch(line)) and row[1] == source]
        statement = ("새 public API 저장본5개는 모두 한컴2020 Print(method0/one-up) 성공" if review == 7562
                     else "다시 만든 단 나누기/표 입력 HWP·HWPX는 모두 한컴2020 Print 성공이다.")
        if rows != [expected] or statement not in note:
            raise ValueError("The archived October job row or Print statement differs")

    if source.endswith(".hwpx"):
        verify_hwpx(original)
    else:
        verify_hwp(original, read, revision, column=review == 7491 and mode == UNKNOWN)
    with pypdfium2.PdfDocument(pdf) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The October 5 independent Print metadata differs")
        with closing(printed[0]) as page:
            width, height = page.get_size()
            if abs(width - 595) > 2 or abs(height - 841) > 2 or page.get_rotation() != 0:
                raise ValueError("The October 5 Print page is not full A4")
