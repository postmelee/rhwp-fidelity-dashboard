"""Verify the exact symbol, font, and layout Prints retained by the integration review."""

from contextlib import closing
import json
import re

from indexed_print import checked_asset, layout_source


ROOT = "mydocs/pr/assets/integration-planet6897/final-validation-20261025"
REPORT = f"{ROOT}/EVIDENCE.md"
SYMBOL_REPORT = "mydocs/pr/archives/pr_8141_review.md"
LAYOUT_REPORT = "mydocs/pr/assets/issue_8105_complete_cell_closing_slot/README.md"
FONT_REPORT = "mydocs/tech/investigations/issue-7702/probes/humanmyeongjo-provenance.json"
UNKNOWN = "not recorded"
SYMBOL = "samples/lang_slot/symbol_slot_bullets.hwpx"
LAYOUT = "samples/issue1880_takeplace_host_before.hwpx"
FONT_ASCII = "samples/issue7702/humanmyeongjo_ascii_10pt_m10.hwpx"
FONT_CONDENSE = "samples/issue7702/humanmyeongjo_condense_end_fine.hwpx"
ARCHIVE = {
    SYMBOL: ("pdf/lang_slot/symbol_slot_bullets-2020.pdf", 1, "2020", UNKNOWN),
    LAYOUT: ("pdf/issue1880/issue1880_takeplace_host_before-2024.pdf", 10, "2024", UNKNOWN),
    FONT_ASCII: ("pdf/issue7702/humanmyeongjo_ascii_10pt_m10-2024.pdf", 3, "2024", "13.0.0.3901"),
    FONT_CONDENSE: ("pdf/issue7702/humanmyeongjo_condense_end_fine-2024.pdf", 2, "2024", "13.0.0.3901"),
}
LINE = re.compile(
    r"^\| `[a-z0-9-]+` \| `([^`]+\.hwpx)` / `([a-f0-9]{64})`"
    r" \| `([^`]+\.pdf)` / `([a-f0-9]{64})` \|$"
)


def matches(report, source):
    return report == REPORT and source in ARCHIVE


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown integration Print")
    pdf, pages, engine, version = ARCHIVE[source]
    note = raw.decode()
    rows = [match.groups()[1:] for line in note.splitlines()
            if (match := LINE.fullmatch(line)) and match[1] == source and match[3] == pdf]
    expected = (doc["source_sha256"], pdf, doc["pdf_sha256"])
    registered = tuple(doc[field] for field in ("pdf", "pages", "hancom", "hancom_version"))
    conditions = tuple(doc[field] for field in ("print_mode", "print_method", "input_preprocess"))
    if (rows != [expected] or registered != ARCHIVE[source] or conditions != (UNKNOWN, UNKNOWN, UNKNOWN)
            or "| 독립 Print PDF / SHA-256 |" not in note):
        raise ValueError("The integration row or recorded Print conditions differ")
    revision = doc["reference_revision"]

    if source == SYMBOL:
        review = read(revision, SYMBOL_REPORT).decode()
        if f"실행 원본: `{source}`." not in review or f"독립 Print PDF: `{pdf}`." not in review:
            raise ValueError("The original independent symbol Print is not attested")
    elif source == LAYOUT:
        review = read(revision, LAYOUT_REPORT).decode()
        if f"한컴 2024 독립 Print PDF](../../../../{pdf})" not in review:
            raise ValueError("The original independent layout Print is not attested")
    else:
        manifest = json.loads(read(revision, FONT_REPORT))
        receipt, = [row for row in manifest if (row["input"], row["pdf"]) == (source, pdf)]
        if (receipt["input_sha256"], receipt["pdf_sha256"], receipt["converter"]) != (
            doc["source_sha256"], doc["pdf_sha256"], "hwp2024 MCP convert --engine 2024 (한/글 13.0.0.3901)"
        ):
            raise ValueError("The historical font fixture Print describes different bytes")

    contents = checked_asset(read, revision, source, doc["source_sha256"])
    output = checked_asset(read, revision, pdf, doc["pdf_sha256"])
    if layout_source(contents, doc) != doc["compat"] or len(output) != doc["pdf_bytes"]:
        raise ValueError("The original layout or Print byte count differs")
    verify_hwpx(contents)
    with pypdfium2.PdfDocument(output) as printed:
        creator = printed.get_metadata_value("Creator")
        producer = printed.get_metadata_value("Producer")
        if len(printed) != pages or producer != "Hancom PDF 1.3.0.550":
            raise ValueError("The independent Hancom Print metadata differs")
        if (engine == "2020" and not re.fullmatch(r"Hwp 2020 (?:[0-9]+\.){3}[0-9]+", creator)
                or engine == "2024" and creator != producer):
            raise ValueError("The archived physical Print product marker differs")
        for index in range(pages):
            with closing(printed[index]) as page:
                width, height = page.get_size()
                if abs(width - 595) > 2 or abs(height - 841) > 2 or page.get_rotation() != 0:
                    raise ValueError("The archived Print page is not full A4")
