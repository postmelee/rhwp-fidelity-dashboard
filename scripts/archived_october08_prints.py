"""Verify the archived October 8 layout Prints against their exact frozen inputs."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from archived_legacy_chart_prints import check_resources as verify_embedded_chart
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source
from recovered_print_tables import HWPX_PARAGRAPH, verify_content


CURRENT_INPUTS = "mydocs/pr/assets/semanticist21-20261008/current-print-inputs-v175"
AXES_INPUTS = "mydocs/pr/assets/semanticist21-20261008/initial-edit-axes-v86-retry2"
PDF_PREFIX = "pdf/semanticist21-20261008"
MODE = "hancom2020_pdf_driver_one_up"
BUILD = "11.0.0.9136"
ASSETS = "mydocs/pr/assets/semanticist21-20261008"
CURRENT = f"{ASSETS}/original-current-proof-v452/README.md"
CURRENT_SOURCE = f"{ASSETS}/current-print-inputs-v175/README.md"
AXES = f"{ASSETS}/initial-edit-axes-v86-retry2/README.md"
WRAPPER = f"{ASSETS}/wrapper-anchor-counters-v289"
WRAPPER_REPORT = f"{WRAPPER}/README.md"
AXIS_CONTROL = f"{ASSETS}/initial-edit-axes-v86-retry2/inline_table_after_field_or_bookmark-0250-4536c5dce2d6/input.hwpx"
WRAPPER_CONTROL = f"{ASSETS}/current-print-inputs-v175/clickhere-wrapper-current-v175.hwpx"
CONTROL_PAIR = (
    "0db043223aeb8abeae3ff22a3f3366c3538d43b40e2fbe2790c379607f286e5e",
    "2c40290526aa58a5613504f99fc2439533c61e68afc274e3e4b1c99d38d8ee18",
    "c8d1530ab26cf9549ee0f12a5baf2746e9db243057ad42d997d9b276edbc1b01",
    "9495ab8cf5e14988c0a12682b72b7a4c7568132d0bb8f1106c02052c67e6b59f",
)
AXIS_PAIR = ("5950dc4fa154a2fab010185a90925b378d8e0b628b9fe94831244b9f4e5f8592", CONTROL_PAIR[1])
EXTERNAL_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://|(?:^|\s)[A-Za-z]:[\\/]|[\\/]{2}|(?:\.{1,2}|~)?[/\\](?:[\w .-]+[/\\])+")
UNKNOWN = "not recorded"
CHARTS = {
    f"{CURRENT_INPUTS}/additional-edited-note-style-hancom-hwp-endnote-v175.hwpx":
        (CURRENT, "pr-preparation-current-inputs-v175/additional-edited-note-style-hancom-hwp-endnote-v175-fd079a4fe1a5-2020.pdf", 2),
    f"{CURRENT_INPUTS}/additional-edited-note-style-hancom-hwp-footnote-v175.hwpx":
        (CURRENT, "new_note_paragraph_style-0464-b3c9896ea898-2020.pdf", 1),
}
ENDNOTE_INPUTS = f"{ASSETS}/endnote-boundary-v95"
ENDNOTE_REPORT = f"{ENDNOTE_INPUTS}/README.md"
ENDNOTES = {
    f"{ENDNOTE_INPUTS}/endnote-boundary-{name}-v95.hwpx":
        (ENDNOTE_REPORT, f"endnote-boundary-v95/endnote-boundary-{name}-v95-{prefix}-2020.pdf", 1)
    for name, prefix in (("short-text", "ea85f1e1e5b6"), ("two-paragraphs", "9368eb3141b5"),
                         ("explicit-note-gap", "574239ee15f3"))
}
ARCHIVE = {
    **CHARTS,
    **ENDNOTES,
    f"{CURRENT_INPUTS}/additional-edited-note-style-blank-endnote-v175.hwpx": (CURRENT, "new_note_paragraph_style-0460-31414e6363d5-2020.pdf", 1),
    f"{CURRENT_INPUTS}/additional-edited-note-style-blank-footnote-v175.hwpx": (CURRENT, "new_note_paragraph_style-0458-56839e167e11-2020.pdf", 1),
    f"{CURRENT_INPUTS}/additional-edited-note-style-missing-named-style-v175.hwpx": (CURRENT, "new_note_paragraph_style-0462-6b4f6a375029-2020.pdf", 2),
    f"{AXES_INPUTS}/column_top_table_reserves_outer_margins-0015-0aad3cf3a347/input.hwpx": (AXES, "column_top_table_reserves_outer_margins-0015-0aad3cf3a347-2020.pdf", 1),
    f"{AXES_INPUTS}/column_top_table_reserves_outer_margins-0021-80d658ee147e/input.hwpx": (AXES, "column_top_table_reserves_outer_margins-0021-80d658ee147e-2020.pdf", 1),
    f"{AXES_INPUTS}/created_table_after_table_starts_below_it-0010-e93fb91c8b2c/input.hwp": (AXES, "created_table_after_table_starts_below_it-0010-e93fb91c8b2c-2020.pdf", 1),
    f"{AXES_INPUTS}/created_table_after_table_starts_below_it-0011-bb7be43f0149/input.hwpx": (AXES, "created_table_after_table_starts_below_it-0011-bb7be43f0149-2020.pdf", 1),
    f"{AXES_INPUTS}/inline_table_after_field_or_bookmark-0244-1792e69cfaf2/input.hwpx": (AXES, "inline_table_after_field_or_bookmark-0244-1792e69cfaf2-2020.pdf", 1),
    f"{AXES_INPUTS}/inline_table_after_field_or_bookmark-0257-dbaa6d12fde5/input.hwpx": (AXES, "inline_table_after_field_or_bookmark-0257-dbaa6d12fde5-2020.pdf", 1),
    f"{AXES_INPUTS}/updated_style_keeps_tabs_and_borders-0545-e0a6bc5b14ba/input.hwpx": (AXES, "updated_style_keeps_tabs_and_borders-0545-e0a6bc5b14ba-2020.pdf", 1),
    f"{AXES_INPUTS}/updated_style_keeps_tabs_and_borders-0547-e1b58ace1b99/input.hwpx": (AXES, "updated_style_keeps_tabs_and_borders-0547-e1b58ace1b99-2020.pdf", 1),
    f"{CURRENT_INPUTS}/clickhere-wrapper-current-v175.hwpx": (CURRENT, "pr-preparation-current-inputs-v175/clickhere-wrapper-current-v175-17a174162fd3-2020.pdf", 1),
    f"{AXES_INPUTS}/inline_table_after_field_or_bookmark-0250-4536c5dce2d6/input.hwpx": (AXES, "inline_table_after_field_or_bookmark-0250-4536c5dce2d6-2020.pdf", 1),
    f"{WRAPPER}/child-flow-faeb7331e8fb.hwpx": (WRAPPER_REPORT, "wrapper-anchor-counters-v289/child-flow-2020.pdf", 1),
    f"{WRAPPER}/child-inline-fda0d3d71ef2.hwpx": (WRAPPER_REPORT, "wrapper-anchor-counters-v289/child-inline-2020.pdf", 1),
    f"{WRAPPER}/child-offset-8b1ec78415f1.hwpx": (WRAPPER_REPORT, "wrapper-anchor-counters-v289/child-offset-2020.pdf", 1),
    f"{WRAPPER}/parent-height-96f2cd69236d.hwpx": (WRAPPER_REPORT, "wrapper-anchor-counters-v289/parent-height-2020.pdf", 1),
    f"{WRAPPER}/parent-padding-61e9cbd25806.hwpx": (WRAPPER_REPORT, "wrapper-anchor-counters-v289/parent-padding-2020.pdf", 1),
}


def digest(data):
    return sha256(data).hexdigest()


def local_control_source(source):
    return source in {AXIS_CONTROL, WRAPPER_CONTROL} or source.startswith(WRAPPER + "/") and source.endswith(".hwpx")


def verify_local_controls(original, source):
    verify_content(original)
    fields, starts = [], set()
    with ZipFile(BytesIO(original)) as package:
        for member in package.infolist():
            if not member.filename.lower().endswith((".xml", ".hpf", ".rdf", ".rels")):
                continue
            if member.file_size > 32 * 1024 * 1024:
                raise ValueError("Oversized archived HWPX metadata")
            for node in ElementTree.fromstring(package.read(member)).iter():
                tag = node.tag.rsplit("}", 1)[-1].lower()
                if tag in ("fieldbegin", "fieldend"):
                    signature = digest(ElementTree.tostring(node))
                    if member.filename != "Contents/section0.xml":
                        raise ValueError("An archived control moved to another package part")
                    if node.tag == HWPX_PARAGRAPH + "fieldBegin":
                        field = node.get("id")
                        if (not field or not field.isascii() or not field.isdecimal() or field in starts
                                or node.get("type") != "CLICK_HERE"):
                            raise ValueError("The archived local control start changes")
                        values = [part.text or "" for part in node.iter()]
                        values.extend(v for part in node.iter() for v in part.attrib.values())
                        if any(EXTERNAL_TOKEN.search(value) for value in values):
                            raise ValueError("An archived click field contains an external token")
                        starts.add(field)
                    elif node.tag == HWPX_PARAGRAPH + "fieldEnd":
                        field = node.get("beginIDRef")
                        if field not in starts or set(node.attrib) != {"beginIDRef"} or len(node):
                            raise ValueError("The archived local control end is unmatched")
                        starts.remove(field)
                    else:
                        raise ValueError("Unexpected field element in the archived edit control")
                    fields.append(signature)
                elif any(label in tag for label in ("field", "hyperlink", "ole", "externaldata", "relationship")):
                    raise ValueError("The archived edit document contains another contextual object")
                if tag == "linkinfo" and (node.get("path") != "" or len(node) or (node.text or "").strip()
                                           or set(node.attrib) - {"path", "pageInherit", "footnoteInherit"}):
                    raise ValueError("The archived document carries a document link")
                if any(key.rsplit("}", 1)[-1].lower() in {"documentpath", "filename", "externalpath"} and value
                       for key, value in node.attrib.items()):
                    raise ValueError("The archived document explicitly names an external document")
    if starts or tuple(fields) != (AXIS_PAIR if source == AXIS_CONTROL else CONTROL_PAIR):
        raise ValueError("The exact archived local click control sequence differs")


def matches(report, source):
    return source in ARCHIVE and ARCHIVE[source][0] == report


def print_conditions(source):
    report = ARCHIVE[source][0]
    if report == CURRENT:
        return UNKNOWN, UNKNOWN, UNKNOWN
    if report == ENDNOTE_REPORT:
        return UNKNOWN, MODE, 0
    return BUILD, MODE, 0


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown October 8 layout Print")
    report, pdf_name, pages = ARCHIVE[source]
    pdf_path = f"{PDF_PREFIX}/{pdf_name}"
    build, mode, method = print_conditions(source)
    fields = ("pdf", "pages", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if (tuple(doc[field] for field in fields) != (pdf_path, pages, "2022", "2020", build, mode, method, UNKNOWN)
            or type(doc["print_method"]) is not type(method)):
        raise ValueError("The October 8 layout Print conditions differ")

    revision = doc["reference_revision"]
    input_sha, pdf_sha = doc["source_sha256"], doc["pdf_sha256"]
    verify_evidence(raw.decode(), report, source, pdf_path, pages, input_sha, pdf_sha)
    if report == CURRENT:
        original_report = read(revision, CURRENT_SOURCE).decode()
        if "원본·독립 한컴2020 Print·Native/fresh 출처를 연결한다." not in original_report:
            raise ValueError("Independent Hancom 2020 Print is not attested")
    original = checked_asset(read, revision, source, input_sha)
    pdf = checked_asset(read, revision, pdf_path, pdf_sha)
    if layout_source(original, doc) != "2022" or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The October 8 saved layout or Print byte count differs")

    if source in CHARTS:
        verify_embedded_chart(original)
    elif local_control_source(source):
        verify_local_controls(original, source)
    elif source.endswith(".hwpx"):
        verify_hwpx(original)
    else:
        stock = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{name}")
                 for stream, name in BLANK_STREAMS.items()}
        verify_self_contained_hwp(original, stock)
    with pypdfium2.PdfDocument(pdf) as printed:
        creator = printed.get_metadata_value("Creator")
        if (len(printed) != pages or printed.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or not re.fullmatch(r"Hwp 2020 (?:[0-9]+\.){3}[0-9]+", creator)):
            raise ValueError("The October 8 independent Print metadata differs")
        for index in range(pages):
            with closing(printed[index]) as page:
                width, height = page.get_size()
                if abs(width - 595) > 2 or abs(height - 841) > 2 or page.get_rotation() != 0:
                    raise ValueError("The October 8 Print page is not full A4")


def verify_evidence(note, report, source, pdf, pages, input_sha, pdf_sha):
    if report == CURRENT:
        cells = (f"| {pages} |", f"`{source}` / `{pdf}`<br>`{input_sha}` / `{pdf_sha}`")
        print_statement = "각 원본/독립 Print"
    elif report == ENDNOTE_REPORT:
        recorded = (re.escape(f"]({PurePosixPath(source).name}) | `{input_sha}` |"),
                    re.escape(f"](../../../../../{pdf}) / `{pdf_sha}` | ")
                    + r"`[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}` \|$")
        rows = [line for line in note.splitlines() if line.startswith("| ")
                and all(re.search(pattern, line) for pattern in recorded)]
        if len(rows) != 1 or "동일 입력을 실제 Hancom2020 MCP의 PrintMethod0(1-up)으로 출력한 PDF" not in note:
            raise ValueError("The exact endnote source, Print, or method differs")
        return
    elif report == AXES:
        input_link = source.removeprefix(AXES_INPUTS + "/")
        cells = (f"]({input_link}) | `{input_sha}` |", f"](../../../../../{pdf}) | `{pdf_sha}` |")
        print_statement = "실제 한컴2020 runtime11.0.0.9136/PrintMethod0/hancom2020_pdf_driver_one_up으로 출력한 독립 PDF"
    else:
        cells = (f"]({PurePosixPath(source).name}) | `{input_sha}` |", f"/{pdf}) | `{pdf_sha}` |")
        print_statement = ('모든 PDF는 실제 한컴2020 `11.0.0.9136`, `PrintMethod=0`,\n'
                           '`hancom2020_pdf_driver_one_up`으로 출력했다.')
    rows = [line for line in note.splitlines() if line.startswith("| ") and all(cell in line for cell in cells)]
    if len(rows) != 1 or print_statement not in note:
        raise ValueError("The October 8 archived input, Print hashes or conditions differ")
