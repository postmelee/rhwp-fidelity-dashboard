"""Verify exact archived Hancom 2020 desktop Prints for three HWPX sources."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
SOURCES = {
    "samples/issue8969/36400485-owned-tac-lines.hwpx": (8976, 1),
    "samples/issue9062/ws-host-tac-above-offset-float.hwpx": (9064, 0),
    "samples/issue9055/36400525-page-band-empty-host-line.hwpx": (9065, 1),
}
UNKNOWN = "not recorded"
CREATOR = "Hwp 2020 0.0.0.0"
PRODUCER = "Hancom PDF 1.3.0.550"


def evidence(source):
    pr, _ = SOURCES[source]
    return f"mydocs/pr/archives/pr_{pr}_review.md"


def matches(report, source):
    return source in SOURCES and report == evidence(source)


def print_conditions(source):
    if source not in SOURCES:
        raise ValueError("Unknown reviewed desktop Print")
    return UNKNOWN, UNKNOWN, UNKNOWN


def print_engine(source):
    if source not in SOURCES:
        raise ValueError("Unknown reviewed desktop Print")
    return "2020"


def archive_pair(source, report):
    body = report.decode()
    if "실제 데스크톱 한컴 2020 Print를 사용했다." not in body:
        raise ValueError("The reviewer does not attest an independent Hancom desktop Print")
    originals = re.findall(r"(?m)^- 원문: \`?\[\`([^\`]+)\`\]\([^\n]+?\), SHA-256 \`([0-9a-f]{64})\`\.$", body)
    references = re.findall(r"(?m)^- 독립 PDF: \`?\[\`([^\`]+)\`\]\([^\n]+?\), (\d+)쪽, SHA-256 \`([0-9a-f]{64})\`\.$", body)
    if len(originals) != 1 or len(references) != 1 or originals[0][0] != source:
        raise ValueError("The review does not bind exactly one source and Print")
    pdf, pages, pdf_sha = references[0]
    return pdf, int(pages), originals[0][1], pdf_sha


def verify_print(document, report, read, verify_hwpx):
    import pypdfium2

    path = document["input"]
    if not matches(document["reference_evidence"], path):
        raise ValueError("Unknown independently reviewed original")
    fields = ("reference_revision", "reference_evidence_sha256", "hancom", "hancom_version", "print_mode",
              "print_method", "input_preprocess", "compat", "job_id")
    if tuple(document.get(field) for field in fields) != (
            FIXED, sha256(report).hexdigest(), "2020", UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN, "2022", None):
        raise ValueError("The registered historical Print conditions differ")
    pdf, pages, source_sha, pdf_sha = archive_pair(path, report)
    if (document["pdf"], document["pages"], document["source_sha256"], document["pdf_sha256"]) != (
            pdf, pages, source_sha, pdf_sha):
        raise ValueError("The saved original and independent Print must match the review")
    source = checked_asset(read, FIXED, path, source_sha)
    printed = checked_asset(read, FIXED, pdf, pdf_sha)
    if len(printed) != document["pdf_bytes"] or layout_source(source, document) != "2022":
        raise ValueError("The saved source layout or PDF byte count differs")
    _, local_fields = SOURCES[path]
    verify_hwpx(source, local_field_count=local_fields, accept_empty_layout_field=True)
    paper = set()
    with ZipFile(BytesIO(source)) as package:
        for part in package.namelist():
            if re.fullmatch(r"Contents/section\d+\.xml", part):
                for node in ElementTree.fromstring(package.read(part)).iter():
                    if node.tag.endswith("}pagePr"):
                        points = tuple(int(node.attrib[side]) // 100 for side in ("width", "height"))
                        paper.add(tuple(sorted(points, reverse=node.get("landscape") == "NARROWLY")))
    if not paper:
        raise ValueError("The original page size is missing")
    with pypdfium2.PdfDocument(printed) as result:
        if (len(result), result.get_metadata_value("Creator"), result.get_metadata_value("Producer")) != (
                pages, CREATOR, PRODUCER):
            raise ValueError("The independent Print product or matching physical paper count differs")
        for index in range(pages):
            with closing(result[index]) as page:
                if (page.get_size() not in paper or page.get_rotation()
                        or page.get_cropbox() != page.get_mediabox()):
                    raise ValueError("The PDF changed the expected original physical sheet")
