"""Verify the authored masked-vpos HWPX and its recorded Hancom 2020 output."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
SOURCE = "samples/masked_stale_vpos/masked_stale_vpos.hwpx"
PDF = "pdf/masked_stale_vpos/masked_stale_vpos-2020.pdf"
REPORT = "mydocs/pr/archives/pr_7611_review.md"
GENERATOR = "samples/masked_stale_vpos/make_masked_stale_vpos.py"
UNKNOWN = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_conditions(source):
    if source != SOURCE:
        raise ValueError("Unknown masked-vpos original")
    return UNKNOWN, UNKNOWN, UNKNOWN


def print_engine(source):
    if source != SOURCE:
        raise ValueError("Unknown masked-vpos original")
    return "2020"


def paired_hashes(report):
    note = report.decode()
    matches_by_role = {}
    for role, path in (("hwp", SOURCE), ("pdf", PDF)):
        pattern = (rf"^\| masked-vpos / {role} \| \[{re.escape(path)}\]\(<[^\n>]+>\)"
                   rf" \| `([a-f0-9]{{64}})` \|$")
        matches = re.findall(pattern, note, re.MULTILINE)
        if len(matches) != 1:
            raise ValueError("The maintainer review does not bind the exact masked-vpos pair")
        matches_by_role[role] = matches[0]
    return matches_by_role["hwp"], matches_by_role["pdf"]


def verify_print(row, report, read, verify_hwpx):
    import pypdfium2

    if not matches(row["reference_evidence"], row["input"]):
        raise ValueError("Unknown reviewed masked-vpos original")
    source_sha, pdf_sha = paired_hashes(report)
    conditions = ("reference_revision", "reference_evidence_sha256", "source_sha256", "pdf_sha256", "pdf", "pages",
                  "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "job_id")
    expected = (FIXED, sha256(report).hexdigest(), source_sha, pdf_sha, PDF, 1, "2020",
                UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN, "2022", None)
    if tuple(row.get(field) for field in conditions) != expected:
        raise ValueError("The archived masked-vpos reference or known conditions differ")
    generation = read(FIXED, GENERATOR).decode()
    if "정본 PDF 는 이 mask 출력을 한/글 2020 으로 PDF 출력한 것이다." not in generation:
        raise ValueError("The generator no longer attests how the unchanged original was printed")
    source, printed = checked_asset(read,FIXED,SOURCE,source_sha), checked_asset(read,FIXED,PDF,pdf_sha)
    if len(printed) != row["pdf_bytes"] or layout_source(source,row) != "2022":
        raise ValueError("The PDF length or original layout differs")
    verify_hwpx(source, accept_empty_layout_field=True)
    with ZipFile(BytesIO(source)) as package:
        section = ElementTree.fromstring(package.read("Contents/section0.xml"))
        paper = {(int(node.attrib["width"]) // 100, int(node.attrib["height"]) // 100)
                 for node in section.iter() if node.tag.endswith("}pagePr") and node.get("landscape") == "WIDELY"}
    with pypdfium2.PdfDocument(printed) as doc:
        if (len(doc),doc.get_metadata_value("Creator"),doc.get_metadata_value("Producer")) != (
                1,"Hwp 2020 0.0.0.0","Hancom PDF 1.3.0.550"):
            raise ValueError("The native desktop Hancom PDF metadata differs")
        with closing(doc[0]) as page:
            if {page.get_size()} != paper or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The saved HWPX and independent physical sheet differ")
