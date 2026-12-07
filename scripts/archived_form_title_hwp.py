"""Verify the original HWP Print evidence for the #8093 form and #8144 title cases."""

from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re

from archived_coanchored_hwp import verify_twinned_pages
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source
from recovered_print_tables import FORM, MICROSOFT_ONE_UP, NOTE_ATTESTATIONS, TITLE_DESKTOP


FORM_HWP = "tests/fixtures/pr8093_form_caret/form-slot.hwp"
TITLE_HWP = "samples/title-table-after-empty-paragraph.hwp"
REVIEWED = {
    FORM_HWP: (FORM, "pdf/pr8093_review/form-slot-hwp-2020.pdf",
               "2020", "11.0.0.9136", "2022", MODES["2020"][1], 0, "Hancom PDF 1.3.0.550"),
    TITLE_HWP: (TITLE_DESKTOP, "pdf/title_page_start/title-table-after-empty-paragraph-hwp-2024.pdf",
                "2024", "13.0.0.711", "2024", MICROSOFT_ONE_UP, "not recorded", "Microsoft: Print To PDF"),
}


def matches(report, source):
    return source in REVIEWED and report == REVIEWED[source][0]


def note_digest(note, path):
    name = PurePosixPath(path).name
    found = []
    for line in note.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
        for key, value in zip(cells, cells[1:]):
            if key in {path, name} and re.fullmatch(r"[0-9a-f]{64}", value):
                found.append(value)
    if len(found) != 1:
        raise ValueError("The original Print note does not identify one hash for the file")
    return found[0]


def verify_print(doc, raw, read, verify_hwpx):
    import olefile
    import pypdfium2

    path, revision = doc["input"], doc["reference_revision"]
    report, pdf, engine, version, compat, mode, method, producer = REVIEWED[path]
    note = raw.decode()
    if not all(statement in " ".join(note.split()) for statement in NOTE_ATTESTATIONS[report]):
        raise ValueError("The archived form or title Print criteria differ")
    fields = ("pdf", "hancom", "hancom_version", "compat", "print_mode", "print_method", "input_preprocess", "pages")
    if (tuple(doc[key] for key in fields) != (pdf, engine, version, compat, mode, method, "not recorded", 1)
            or type(doc["print_method"]) is not type(method) or "job_id" in doc):
        raise ValueError("The registered form or title Print settings differ")
    if (note_digest(note, path), note_digest(note, pdf)) != (doc["source_sha256"], doc["pdf_sha256"]):
        raise ValueError("The archived form or title pair no longer names the same bytes")
    source = checked_asset(read, revision, path, doc["source_sha256"])
    twin = checked_asset(read, revision, path + "x", note_digest(note, path + "x"))
    if layout_source(source, doc) != compat or layout_source(twin, {"input": path + "x"}) != compat:
        raise ValueError("The archived form or title has a different layout generation")
    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    if path == TITLE_HWP:
        with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
            link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        if (link[:2] != bytes(2) or sha256(link).hexdigest() !=
                "05346de71d91d5ac64d5af37cdaf56cd9bb32a8cfcbfeab839c8a7f495bc8c78"):
            raise ValueError("The archived title link-document stream differs")
        blank["DocOptions/_LinkDoc"] = link
    verify_self_contained_hwp(source, blank)
    verify_hwpx(twin, accept_empty_layout_field=True)

    reference = checked_asset(read, revision, pdf, doc["pdf_sha256"])
    twin_pdf = pdf.replace("-hwp-", "-hwpx-")
    twin_ref = checked_asset(read, revision, twin_pdf, note_digest(note, twin_pdf))
    if len(reference) != doc["pdf_bytes"] or reference == twin_ref:
        raise ValueError("The archived form or title must have two distinct Print files")
    for content in (reference, twin_ref):
        with pypdfium2.PdfDocument(content) as printed:
            creator = printed.get_metadata_value("Creator")
            if (len(printed) != 1 or printed.get_metadata_value("Producer") != producer
                    or (creator if engine == "2024" else not creator.startswith("Hwp 2020 "))):
                raise ValueError("The physical form or title Print product differs")
    return verify_twinned_pages(reference, twin_ref, 1)
