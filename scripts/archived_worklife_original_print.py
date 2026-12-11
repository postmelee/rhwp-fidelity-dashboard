"""Match the independent six-page worklife Print reviewed for issue #10151."""

from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json

from archived_hwpx_controls import EXTERNAL_TEXT, verify_field_start
from indexed_print import checked_asset, layout_source
from recovered_print_tables import HWPX_PARAGRAPH


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVISION = "76c42f927d464edd9bb4c28ddf604e7ee957a68e"
SOURCE = "samples/issue6145/worklife_balance_index_156607916.hwpx"
PDF = "pdf/issue10151/worklife_balance_index_156607916-hancom2020.pdf"
REPORT = "mydocs/pr/assets/issue_10151/worklife_font_exception.json"
ORIGIN = "mydocs/pr/assets/issue_10151/README.md"
ORIGIN_SHA256 = "4165b6643077a3f0f48e1dd01e88e0fa8f01301cc03bfc37e6530b269f5d8e3f"
REPORTS = {SOURCE: REPORT}
BUILD = "11.0.0.9172"
UNRECORDED = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_conditions(source):
    if source != SOURCE:
        raise ValueError("Unknown worklife Print source")
    return BUILD, UNRECORDED, UNRECORDED


def print_engine(source):
    if source != SOURCE:
        raise ValueError("Unknown worklife Print source")
    return "2020"


def fields(source, raw):
    if source != SOURCE:
        raise ValueError("Unknown worklife Print source")
    report = json.loads(raw)
    return dict(input=SOURCE, source_sha256=report["hwp_sha256"], pdf=PDF, pdf_sha256=report["pdf_sha256"],
                pages=6, pdf_bytes=356276, compat="2022", hancom="2020", hancom_version=BUILD,
                print_method=UNRECORDED, print_mode=UNRECORDED, input_preprocess=UNRECORDED,
                reference_revision=REVISION, reference_evidence=REPORT)


def verify_worklife_field(node):
    if len(node) != 2 or node[1].tag != HWPX_PARAGRAPH + "metaTag" or len(node[1]) or node[1].attrib:
        raise ValueError("The original worklife edit field has unexpected metadata")
    params, metadata = node
    if len(params) != 4 or params.get("cnt") != "4":
        raise ValueError("The original worklife edit field has unexpected parameters")
    help_state = params[3]
    if help_state.tag != HWPX_PARAGRAPH + "stringParam" or help_state.get("name") != "HelpState" or len(help_state):
        raise ValueError("The additional field value is not a local help string")
    for value, expected in (
        (help_state.text or "", "56b813f5f7e067b64865e6ee056ca195d01a0d3ebf86f2dfbe1057460faf8023"),
        (metadata.text or "", "2db0bdd4ee54315215e4671660c2208a0f9e7aadad926d33407ed52837d87613"),
    ):
        if EXTERNAL_TEXT.search(value) or sha256(value.encode()).hexdigest() != expected:
            raise ValueError("The local help or tag value differs from the reviewed source")
    view = deepcopy(node)
    view.remove(view[1])
    view[0].remove(view[0][3])
    view[0].set("cnt", "3")
    verify_field_start(view)


def verify_print(document, raw, read, verify_hwpx):
    import pypdfium2

    if any(document[key] != value for key, value in fields(document["input"], raw).items()):
        raise ValueError("The worklife source or Print differs from the archived pair")
    note = checked_asset(read, REVISION, ORIGIN, ORIGIN_SHA256).decode().replace(chr(96), "")
    if not all(value in note for value in (SOURCE, PDF, "MCP hwp2024Convert engine 2020",
                                           f"Hwp 2020 {BUILD} Hancom PDF Print", "| 6/6 |")):
        raise ValueError("The independent Hancom Print review does not match this pair")
    original = checked_asset(read, FIXED, SOURCE, document["source_sha256"])
    reviewed = checked_asset(read, REVISION, SOURCE, document["source_sha256"])
    if original != reviewed or layout_source(original, document) != document["compat"]:
        raise ValueError("The worklife original has a different layout profile")
    verify_hwpx(original, local_field_count=1, validate_contextual_start=verify_worklife_field)
    printed = checked_asset(read, REVISION, PDF, document["pdf_sha256"])
    if len(printed) != document["pdf_bytes"]:
        raise ValueError("The retained worklife Print length differs")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            6, f"Hwp 2020 {BUILD}", "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The archived worklife Print metadata differs")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_mediabox() != page.get_cropbox():
                    raise ValueError("The archived worklife Print sheet differs")
    return original, printed
