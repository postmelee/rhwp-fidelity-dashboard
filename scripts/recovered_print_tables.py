"""Verify held inputs against the archived Print notes that name them."""

from io import BytesIO
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from core import digest
from indexed_print import MODES, checked_asset, relative
from supplemental_print_notes import SUPPLEMENTAL_NOTES, check_supplemental_note


NOV3 = "pdf/semanticist21-20261103/print-provenance.md"
NOV5 = "mydocs/pr/assets/semanticist21-20261105-next10/edited-print-provenance.md"
CAPTIONS = "tests/fixtures/issue265_object_number_ownership/README.md"
PREP = "mydocs/pr/assets/issue7642_prep_completed_table_page/README.md"
NESTED = "mydocs/pr/assets/issue_7833_nested_source/README.md"
NOTE_FIELDS = "mydocs/pr/assets/semanticist21_20261022/inline_note_page_fields/README.md"
ROW_BOUNDARY = "tests/fixtures/issue7642_complete_plain_row_boundary/README.md"
FORM = "tests/fixtures/pr8093_form_caret/README.md"
SOFT_HYPHEN = "mydocs/plans/pr_review_planet6897_20261018.md"
TITLE_DESKTOP = "pdf/title_page_start/README.md"
PAPER_FOOTER = "pdf/issue1950-paper-fixed-footer/README.md"
MICROSOFT_ONE_UP = "microsoft_print_to_pdf_one_up"
RECOVERED_NOTES = {NOV3, NOV5, CAPTIONS, PREP, NESTED, NOTE_FIELDS, ROW_BOUNDARY, FORM, SOFT_HYPHEN,
                   TITLE_DESKTOP, PAPER_FOOTER} | SUPPLEMENTAL_NOTES
CAPTION_HWP = "tests/fixtures/issue265_object_number_ownership/old-none-hwp.hwp"
HWPX_PARAGRAPH = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
RESOURCE_SCHEME = re.compile(r"^(?:[a-z][a-z0-9+-]*:|/|\\\\)", re.I)
MARKDOWN_PATH = re.compile(r"\]\(([^)]+)\)|`([^`]+\.(?:hwpx|hwp|pdf))`")
NOTE_ATTESTATIONS = {
    NOV3: ("용지·방향·100%·전쪽·1-up을 유지하고 원본 스크립트를 실행하지 않았다.",),
    NOV5: ("22개를 동일 bytes로 한컴에 전달했다.",
           "모두 engine 2020·한컴 11.0.0.9136·print method 0·`hancom2020_pdf_driver_one_up`의 실제 응답을 확인했다."),
    CAPTIONS: ("PDF는 engine2020/Hancom11.0.0.9136, Print method0, one-up, preprocess none이며 모두16쪽이다.",),
    PREP: ("원본 그대로 MCP `engine=2024`, 한컴 `13.0.0.3901`, `pdf_print_method=0`, `frame_print_to_pdf_ex_one_up`으로 인쇄했다.",),
    NESTED: ("아래 HWP/HWPX 원본은 모두 변경 없이 독립 Print와 비교했다.",
             "실제 한컴 `11.0.0.9136`, PrintMethod0·1-up 출력을 기준으로 했다.", "원문 HWPX의 기존 Print도 재사용했다."),
    NOTE_FIELDS: ("`11.0.0.9136`, `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`이다.",
                  "검증한 바이트 그대로 아래 정식 경로에 복사했다."),
    ROW_BOUNDARY: ("생성 ZIP과 MCP Print 입력은 바이트 그대로 보존했다.", "PDF 쪽수도 8쪽이다.",
                   "한컴 MCP의 `engine=2020`, `PrintMethod=0`, 한 쪽씩 인쇄로 각 원본을 직접 출력했다."),
    FORM: ("같은 바이트를 한컴 2020 MCP Print로 출력해 독립 기준을 확보했다.",
           "Print는 engine 2020·Hancom 11.0.0.9136·`pdf_print_method=0`· `hancom2020_pdf_driver_one_up` 경로다."),
    SOFT_HYPHEN: ("원래 soft-hyphen HWPX의 독립 2020 Print도 확보했다.",
                  "실제 한컴 버전은 `11.0.0.9136`, engine 2020, PrintMethod 0, `hancom2020_pdf_driver_one_up`이다.",
                  "직접 Print는 1쪽"),
    TITLE_DESKTOP: ("한글 2024 `13.0.0.711`, 자동화(`HWPFrame.HwpObject`)의 `Print` 액션",
                    "프린터 `Microsoft Print to PDF`, 파일로 인쇄, 전체 범위, 1부, 한 장에 한 쪽 100%.",
                    "각 PDF는 아래 표본 파일 바이트 그대로를 연 출력이다."),
    PAPER_FOOTER: ("`samples/issue1950_hwp3_tab_charoffset.hwp`이며 재저장·내용 변경 없이 한컴 2020 MCP에서 PDF로 인쇄했다.",
                   "`2020` / `11.0.0.9136`", "`pdf_print_method: 0`, `pdf_output_mode: hancom2020_pdf_driver_one_up`",
                   "원본 용지·방향 유지, 한 쪽씩 인쇄(1-up)", "56,022 / 1쪽",
                   "`f0c2dfa2-3620-4cd0-9f1f-ab7f7fa7b0df`"),
}


def note_paths(text, note):
    directory = str(PurePosixPath(note).parent)
    paths = set()
    for link, inline_path in MARKDOWN_PATH.findall(text):
        if link:
            paths.add(posixpath.normpath(posixpath.join(directory, link)))
        else:
            paths.add(posixpath.normpath(posixpath.join(directory, inline_path)))
            if inline_path.startswith(("tests/", "pdf/", "mydocs/", "samples/")):
                paths.add(inline_path)
    return paths


def check_source_and_conditions(doc, raw):
    note = doc["reference_evidence"]
    source = relative(doc["input"], {".hwpx", ".hwp"})
    pdf = relative(doc["pdf"], {".pdf"})
    hashes = {f"`{doc['source_sha256']}`", f"`{doc['pdf_sha256']}`"}
    text = raw.decode()
    lines = text.splitlines()
    if note in SUPPLEMENTAL_NOTES:
        return check_supplemental_note(doc, source, pdf, lines)
    flattened = " ".join(text.split())
    if not all(attest in flattened for attest in NOTE_ATTESTATIONS[note]):
        raise ValueError("Recovered archive does not attest these desktop Print conditions")
    if note == PAPER_FOOTER:
        conditions = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                      doc["input_preprocess"], doc["pages"], doc["compat"], doc["pdf_bytes"])
        if ((source, pdf) != ("samples/issue1950_hwp3_tab_charoffset.hwp",
                              "pdf/issue1950-paper-fixed-footer/issue1950_hwp3_tab_charoffset-2020.pdf")
                or conditions != ("2020", "11.0.0.9136", MODES["2020"][1], 0, "none", 1, "2022", 56022)
                or f"| 원본 SHA-256 | `{doc['source_sha256']}` |" not in lines
                or f"| PDF SHA-256 | `{doc['pdf_sha256']}` |" not in lines):
            raise ValueError("Original HWP3 footer Print evidence differs")
        return
    if not source.endswith(".hwpx") and (note, source) != (CAPTIONS, CAPTION_HWP):
        raise ValueError("Recovered Print is not an admitted original input format")
    if note == TITLE_DESKTOP:
        conditions = (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"],
                      doc["input_preprocess"], doc["pages"], doc["compat"])
        terms = {f"`{source}`", f"`{PurePosixPath(pdf).name}`", *hashes}
        if (conditions != ("2024", "13.0.0.711", MICROSOFT_ONE_UP, "not recorded", "none", 1, "2024")
                or pdf != f"pdf/title_page_start/{PurePosixPath(source).stem}-hwpx-2024.pdf"
                or sum(line.startswith("|") and all(term in line for term in terms) for line in lines) != 1):
            raise ValueError("Recovered desktop title Print conditions or paired digests differ")
        return

    engine, version = ("2024", "13.0.0.3901") if note == PREP else ("2020", "11.0.0.9136")
    if note in {PREP, FORM, ROW_BOUNDARY, SOFT_HYPHEN}:
        start, end = {PREP: (6, 14), FORM: (6, 15), ROW_BOUNDARY: (23, 29), SOFT_HYPHEN: (4468, 4477)}[note]
        evidence = " ".join(lines[start:end])
        paths = note_paths(evidence, note)
        if note == SOFT_HYPHEN and (source, pdf) == (
                "samples/issue7993/soft-hyphen.hwpx", "pdf/issue7993/source-hwpx/soft-hyphen-2020.pdf"):
            paths.add(source)
        if note == ROW_BOUNDARY:
            if (pdf != source.removesuffix(".hwpx") + "-2020.pdf"
                    or not all(any(f"`{PurePosixPath(path).name}`" in line and f"`{sha}`" in line for line in lines[start:end])
                               for path, sha in ((source, doc["source_sha256"]), (pdf, doc["pdf_sha256"])))
                    or not any(line.startswith(f"| `{PurePosixPath(source).stem}` |")
                               and "`11.0.0.9136` | `hancom2020_pdf_driver_one_up`" in line for line in lines[19:22])):
                raise ValueError("Recovered row-boundary source and PDF do not identify the same Print")
        if not {source, pdf} <= paths or not all(sha in evidence for sha in hashes):
            raise ValueError("Recovered note does not bind the source and PDF digests to their paths")
    else:
        if note == NESTED and (source, pdf) != (
                "mydocs/pr/assets/issue_7833_nested_source/inputs/original.hwpx",
                "mydocs/pr/assets/issue_7833_nested_source/pdf/hwpx/original-2020.pdf"):
            raise ValueError("Recovered nested-table note identifies a different source or PDF")
        required_paths = {source} if note == NESTED else {source, pdf}
        matches = [line for line in lines if line.startswith("|") and all(sha in line for sha in hashes)
                   and required_paths <= note_paths(line, note)]
        if len(matches) != 1:
            raise ValueError("Expected one recovered Print table row for this source and PDF")
        if note == NOV3:
            product = re.search(r"\b(2020|2024) \((\d+\.\d+\.\d+\.\d+)\) / ([a-z0-9_]+) method 0 / (\d+)\s*\|$", matches[0])
            if product is None:
                raise ValueError("Recovered Print row is missing its product and mode")
            engine, version, mode, pages = product.groups()
            if (mode, int(pages)) != (MODES[engine][1], doc["pages"]):
                raise ValueError("Recovered Print row mode or page count differs")

    expected_pages = {CAPTIONS: 16, PREP: 140, NESTED: 1, ROW_BOUNDARY: 8, FORM: 1, SOFT_HYPHEN: 1}
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["print_method"], doc["input_preprocess"], doc["compat"])
            != (engine, version, MODES[engine][1], 0, "none", "2024" if engine == "2024" else "2022")
            or (note in expected_pages and doc["pages"] != expected_pages[note])):
        raise ValueError("Recovered Print does not match its reference conditions or layout generation")


def verify_content(data, known_script_hashes=None, *, max_script_bytes=256):
    """Identify non-equation scripts and external binary resources in a held original."""
    try:
        with ZipFile(BytesIO(data)) as package:
            members = set(package.namelist())
            if len(members) != len(package.infolist()):
                raise ValueError("Recovered HWPX has ambiguous package paths")
            for part in package.infolist():
                if "script" in part.filename.lower():
                    if (known_script_hashes and part.filename in known_script_hashes and part.file_size <= max_script_bytes
                            and digest(package.read(part)) == known_script_hashes[part.filename]):
                        continue
                    raise ValueError("Recovered HWPX has a script package part")
                if not part.filename.lower().endswith((".xml", ".hpf")):
                    continue
                if part.file_size > 32 * 1024 * 1024:
                    raise ValueError("Recovered HWPX XML part exceeds the supported size")
                root = ElementTree.fromstring(package.read(part))
                equations = {child for equation in root.iter(HWPX_PARAGRAPH + "equation")
                             for child in equation if child.tag == HWPX_PARAGRAPH + "script"}
                for node in root.iter():
                    tag = node.tag.rsplit("}", 1)[-1].lower()
                    attrs = {key.rsplit("}", 1)[-1].lower(): val for key, val in node.attrib.items()}
                    if "script" in tag and node not in equations and (node.attrib or (node.text or "").strip()):
                        raise ValueError("Recovered HWPX has a populated script element")
                    if tag in {"item", "binaryitem", "bindata", "img", "image"}:
                        targets = {unquote(value) for key, value in attrs.items() if key in {"href", "src", "path", "link"} and value}
                        directory = posixpath.dirname(part.filename)
                        if (any(RESOURCE_SCHEME.search(value) or (value not in members and
                                posixpath.normpath(posixpath.join(directory, value)) not in members) for value in targets)
                                or (targets and tag in {"binaryitem", "bindata"} and attrs.get("isembeded") in {"0", "false"})):
                            raise ValueError("Recovered HWPX has an external binary resource")
    except (BadZipFile, ElementTree.ParseError) as error:
        raise ValueError("Invalid recovered HWPX") from error


def verify_recovered_print(doc, raw, read):
    import pypdfium2

    check_source_and_conditions(doc, raw)
    revision = doc["reference_revision"]
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    if doc["input"].endswith(".hwpx"):
        verify_content(source)
    if doc["reference_evidence"] == PAPER_FOOTER and not source.startswith(b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05"):
        raise ValueError("Expected the original HWP3 footer document")
    data = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    with pypdfium2.PdfDocument(data) as pdf:
        metadata = pdf.get_metadata_dict()
        creator = metadata.get("Creator", "")
        producer = "Hancom PDF 1.3.0.550"
        if doc["reference_evidence"] == TITLE_DESKTOP:
            producer = "Microsoft: Print To PDF"
            valid_creator = not creator
        elif doc["hancom"] == "2020":
            valid_creator = re.fullmatch(r"Hwp 2020 \d+\.\d+\.\d+\.\d+", creator)
        else:
            valid_creator = creator == producer
        if (len(data) != doc["pdf_bytes"] or len(pdf) != doc["pages"] or not valid_creator
                or metadata.get("Producer") != producer):
            raise ValueError("Recovered independent PDF product, bytes or page count differs")
