"""Authenticate the edited Next10 HWP files through their separate Print twins."""

from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re

from archived_coanchored_hwp import verify_twinned_pages
from archived_next10_formula import verify_sources as verify_formula_sources
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import MODES, checked_asset, layout_source
from recovered_print_tables import NOTE_ATTESTATIONS, NOV5, note_paths


FOLDER = "tests/fixtures/semanticist21_next10_review"
PAGES = {"endnote-continued": 4, "equal-height-edited": 7, "equal-width-edited": 7,
         "outline-id2": 1, "table-formula-recalculated": 1, "uneven-height-edited": 1, "uneven-width-edited": 1}
REVIEWED_LINK_DOC = "34b89c895e89298b0795eaecc901950e1bb24a40d41e0645d32a33599804ec46"


def matches(report, source):
    path = PurePosixPath(source)
    return report == NOV5 and str(path.parent) == FOLDER and path.suffix == ".hwp" and path.stem in PAGES


def original_pair(note, path):
    name = PurePosixPath(path)
    pdf = f"pdf/semanticist21-20261105-next10/{name.stem}-{name.suffix[1:]}-2020.pdf"
    rows = [line for line in note.splitlines() if line.startswith(f"| `{path}` |") and pdf in note_paths(line, NOV5)]
    if len(rows) != 1:
        raise ValueError("The Next10 note does not bind the original and PDF")
    hashes = re.findall(r"`([0-9a-f]{64})`", rows[0])
    if len(hashes) != 2:
        raise ValueError("The Next10 Print row must contain the source and PDF hashes")
    return path, pdf, *hashes


def verify_print(doc, raw, read, verify_hwpx):
    import olefile
    import pypdfium2

    path, revision = doc["input"], doc["reference_revision"]
    note = raw.decode()
    if not all(statement in " ".join(note.split()) for statement in NOTE_ATTESTATIONS[NOV5]):
        raise ValueError("The Next10 operator does not identify the independent Print conditions")
    pages = PAGES[PurePosixPath(path).stem]
    facts = ("hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "pages", "compat")
    expected = ("2020", "11.0.0.9136", MODES["2020"][1], 0, "not recorded", pages, "2022")
    if tuple(doc[key] for key in facts) != expected or type(doc["print_method"]) is not int or "job_id" in doc:
        raise ValueError("The registered Next10 Print conditions differ")
    files = original_pair(note, path)
    if files != (path, doc["pdf"], doc["source_sha256"], doc["pdf_sha256"]):
        raise ValueError("The registered Next10 pair differs from the archived Print")

    formula = path == f"{FOLDER}/table-formula-recalculated.hwp"
    sources, pdfs = [], []
    for input_path, pdf_path, source_sha, pdf_sha in (files, original_pair(note, path + "x")):
        source = checked_asset(read, revision, input_path, source_sha)
        pdf = checked_asset(read, revision, pdf_path, pdf_sha)
        # The older HWP save metadata uses version 8. The separate Hancom 2020
        # Print and the paired HWPX fix the Visual Sweep layout at 2022.
        if not (formula and input_path == path) and layout_source(source, {"input": input_path}) != "2022":
            raise ValueError("The original Next10 layout generation differs")
        with pypdfium2.PdfDocument(pdf) as output:
            if (len(output) != pages or output.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                    or not output.get_metadata_value("Creator").startswith("Hwp 2020 ")):
                raise ValueError("The physical Next10 Hancom Print differs from the archive")
        sources.append(source)
        pdfs.append(pdf)
    if len(pdfs[0]) != doc["pdf_bytes"]:
        raise ValueError("The original Next10 PDF size differs")
    hwp_source, hwpx_source = sources
    if formula:
        verify_formula_sources(hwp_source, hwpx_source, revision, read, verify_hwpx)
    else:
        blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
                 for stream, filename in BLANK_STREAMS.items()}
        if PurePosixPath(path).stem in {"equal-height-edited", "equal-width-edited"}:
            with olefile.OleFileIO(BytesIO(hwp_source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
                link = hwp.openstream("DocOptions/_LinkDoc").read(525)
            if link[:2] != bytes(2) or sha256(link).hexdigest() != REVIEWED_LINK_DOC:
                raise ValueError("The reviewed Next10 link-document stream differs")
            blank["DocOptions/_LinkDoc"] = link
        verify_self_contained_hwp(hwp_source, blank)
        verify_hwpx(hwpx_source)
    if pdfs[0] == pdfs[1]:
        raise ValueError("The Next10 HWP and HWPX must have separate archived Print files")
    return verify_twinned_pages(*pdfs, pages)
