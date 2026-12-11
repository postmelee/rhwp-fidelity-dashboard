"""Validate the independent Print made on the frozen pattern probe's declared paper."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
FOLDER = "pdf/issue7642-border-pattern-matrix-20261015"
SOURCE = f"{FOLDER}/border-pattern-probe.hwpx"
SOURCE_SHA256 = "681899303a964004f66d8324727a8f868995422868694123296615051e1dc680"
PDF = f"{FOLDER}/border-pattern-probe-2020.pdf"
PDF_SHA256 = "6bbb0ef14145bb4ee9970111f0ea40dc22b0f99e749811f9650a308aab235702"
REVIEW = "mydocs/working/task_m100_7642_stage1238.md"
REVIEW_SHA256 = "dcbc496c88306a5bd73b1ef137fbc7765e8a2f274de5909abb72345280ad88ac"
JOB = "c89e8437-d343-438f-86d3-749551a06324"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REVIEW, SOURCE)


def print_engine(source):
    return "2020"


def print_conditions(source):
    return "11.0.0.9136", "hancom2020_pdf_driver_one_up", 0


def section_paper(source):
    with ZipFile(BytesIO(source)) as package:
        roots = (ElementTree.fromstring(package.read(name)) for name in package.namelist()
                 if name.startswith("Contents/section") and name.endswith(".xml"))
        return {(int(node.attrib["width"]) / 100, int(node.attrib["height"]) / 100)
                for root in roots for node in root.iter() if node.tag.endswith("}pagePr")}


def verify_print(doc, report, read, verify_hwpx):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA256, pdf=PDF, pdf_sha256=PDF_SHA256,
                    reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, job_id=JOB, pdf_bytes=277137, pages=20, compat="2024")
    if any(doc.get(key) != value for key, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The frozen probe or independent Print conditions differ")
    note = report.decode()
    if (sha256(report).hexdigest() != REVIEW_SHA256 or SOURCE_SHA256 not in note or FOLDER not in note
            or not any(all(value in line for value in (JOB, version, mode, "method 0", "20"))
                       for line in note.splitlines())):
        raise ValueError("The probe digest and exact one-up Print are no longer attested")
    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA256)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA256)
    verify_hwpx(source, accept_empty_layout_field=True)
    if layout_source(source, doc) != doc["compat"] or section_paper(source) != {(1190.56, 841.88)}:
        raise ValueError("The probe layout or declared paper changed")
    if len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The independent Print length changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        product = (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer"))
        if product != (20, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The Hancom product or page count changed")
        for index in range(len(pdfdoc)):
            with closing(pdfdoc[index]) as page:
                if page.get_size() != (1190, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The independent Print no longer matches the declared paper")
