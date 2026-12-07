"""Verify exact Hancom Prints of two split-table and one WMF layout control."""

from contextlib import closing
import csv
from io import BytesIO, StringIO
from pathlib import PurePosixPath
import re
from struct import unpack_from
from zipfile import ZipFile

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source

ASSET_ROOT = "mydocs/pr/assets/issue7642/independent_controls_20261019"
ASSET_LIST = f"{ASSET_ROOT}/README.md"
SWEEP = "mydocs/pr/assets/issue7642/final_sweep_20261019/summary.tsv"
SPLIT_NOTE = "mydocs/working/task_m100_7642_stage3527.md"
WMF_NOTE = "mydocs/working/task_m100_7642_stage2162.md"
WMF_SOURCE = "pdf/issue7642-metafile-palette-visibility-20261017/metafile-aspect-explicit-pen.hwpx"
WMF_PDF = WMF_SOURCE.removesuffix(".hwpx") + "-2024.pdf"
SPLIT_CONTROLS = {f"{ASSET_ROOT}/{key}.hwpx": key for key in ("all-two-row-no-split", "target-no-split")}
UNKNOWN = "not recorded"
PDF_PRODUCT = "Hancom PDF 1.3.0.550"


def matches(report, source):
    return (report == SPLIT_NOTE and source in SPLIT_CONTROLS) or (report, source) == (WMF_NOTE, WMF_SOURCE)


def print_engine(source):
    if source == WMF_SOURCE:
        return "2024"
    if source in SPLIT_CONTROLS:
        return "2020"
    raise ValueError("Unknown independent layout control")


def print_conditions(source):
    if print_engine(source) == "2024":
        return "13.0.0.3901", "frame_print_to_pdf_ex_one_up", 0
    return UNKNOWN, UNKNOWN, 0


def asset_entry(archive, name):
    marker = re.escape(name)
    matches = re.findall(
        rf"(?m)^\| \[{marker}\]\({marker}\) \| (\d+) \| `([0-9a-f]{{64}})` \| `([^`]+)` \|$",
        archive,
    )
    match, = matches
    return int(match[0]), match[1], match[2]


def archive_record(source, note, read, revision):
    note = note.decode()
    rows = csv.DictReader(StringIO(read(revision, SWEEP).decode()), delimiter="\t")
    row, = [row for row in rows if row["input"] == source]
    if source == WMF_SOURCE:
        if (WMF_SOURCE not in note or WMF_PDF not in note
                or "MCP `engine=2024`, PDF PrintMethod=0" not in note
                or "`frame_print_to_pdf_ex_one_up`, 실제 빌드 13.0.0.3901" not in note):
            raise ValueError("The WMF Print and installed build are not attested")
        source_sha, pdf_sha = re.findall(r"(?m)^(?:입력 SHA-256은|PDF는) `([a-f0-9]{64})`", note)
        job, = re.findall(r"(?m)^job `([a-f0-9-]{36})`는 성공했다\.", note)
        if (row["key"], row["executed_input"], row["executed_pdf"], row["compat"]) != (
            "wmf-aspect-control", source, WMF_PDF, "2024"
        ):
            raise ValueError("The retained sweep used different WMF Print evidence")
        expected = WMF_PDF, source_sha, pdf_sha, 1, job
    else:
        for fragment in ("각 HWPX의 CRC와 변경 XML·SHA를 확인했다.",
                         "MCP engine2020의 `target=pdf`, Print method0으로 각각 출력했고",
                         "두 대조군 모두 원본과10쪽 전체 텍스트·글자 좌표가 동일했다.",
                         "stage3524-small-inline-controls-print"):
            if fragment not in note:
                raise ValueError("The original split controls and separate Print runs are not attested")
        key = SPLIT_CONTROLS[source]
        pdf = f"{ASSET_ROOT}/{key}-2020.pdf"
        archive = read(revision, ASSET_LIST).decode()
        if "임시 경로에서 실행한 파일을 바이트 변경 없이 보존" not in archive or "task_m100_7642_stage3905.md" not in archive:
            raise ValueError("The retained support files do not bind the original executed bytes")
        for asset, field, stage in (
            (source, "executed_input", "stage3523-small-inline-table-controls"),
            (pdf, "executed_pdf", "stage3524-small-inline-controls-print"),
        ):
            name = PurePosixPath(asset).name
            size, digest, archived_path = asset_entry(archive, name)
            if (not row[field].endswith("/" + archived_path) or not archived_path.endswith(f"/{stage}/{name}")
                    or len(checked_asset(read, revision, asset, digest)) != size):
                raise ValueError("The retained split control differs from the executed original")
        if (row["key"], row["compat"]) != (key, "2022"):
            raise ValueError("The retained sweep used different split-table conditions")
        _, source_sha, _ = asset_entry(archive, f"{key}.hwpx")
        _, pdf_sha, _ = asset_entry(archive, f"{key}-2020.pdf")
        expected = pdf, source_sha, pdf_sha, 10, None
    if expected[:4] != (row["pdf"], row["input_sha256"], row["pdf_sha256"], int(row["pages"])):
        raise ValueError("The operator note and final sweep identify different layout control evidence")
    return expected


def verify_embedded_wmf(original):
    with ZipFile(BytesIO(original)) as package:
        embedded = [name for name in package.namelist() if name.startswith("BinData/")]
        if embedded != ["BinData/image1.wmf", "BinData/image2.wmf"]:
            raise ValueError("The control must have the two embedded WMF placements")
        first, second = [package.read(name) for name in embedded]
    if first != second or len(first) < 46 or first[:4] != bytes.fromhex("d7cdc69a"):
        raise ValueError("The two embedded placeable WMF resources differ")
    _, header_size, _, file_size, *_ = unpack_from("<HHHIHIH", first, 22)
    if header_size != 9 or 22 + 2 * file_size != len(first):
        raise ValueError("The embedded WMF record sizes differ")
    drawing = {0x0103, 0x020B, 0x020C, 0x02FA, 0x012D, 0x02FC, 0x041B, 0x01F0}
    offset = 40
    while offset + 6 <= len(first):
        words, function = unpack_from("<IH", first, offset)
        end = offset + 2 * words
        if function == 0 and words == 3 and end == len(first):
            return
        if words < 3 or end > len(first) or function not in drawing:
            break
        offset = end
    raise ValueError("The WMF includes incomplete or unreviewed external-capable records")


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown original layout diagnostic Print")
    revision = doc["reference_revision"]
    pdf_path, source_sha, pdf_sha, pages, job = archive_record(source, raw, read, revision)
    version, mode, method = print_conditions(source)
    fields = ("pdf", "source_sha256", "pdf_sha256", "pages", "job_id", "compat", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess")
    expected = (pdf_path, source_sha, pdf_sha, pages, job, "2022", print_engine(source), version, mode, method, UNKNOWN)
    if tuple(doc.get(field) for field in fields) != expected or type(doc["print_method"]) is not int:
        raise ValueError("The exact original layout diagnostic or Print conditions differ")
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf_path, pdf_sha)
    if layout_source(original, doc) != doc["compat"] or len(printed) != doc["pdf_bytes"]:
        raise ValueError("The archived layout control bytes or saved compatibility differ")
    verify_hwpx(original)
    if source == WMF_SOURCE:
        verify_embedded_wmf(original)
    original_geometry_value, = original_geometry(original)
    creator = PDF_PRODUCT if source == WMF_SOURCE else "Hwp 2020 0.0.0.0"
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            pages, creator, PDF_PRODUCT
        ):
            raise ValueError("The archived diagnostic PDF product or page count differs")
        for index in range(pages):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 1 for actual, saved in
                               zip(page.get_size(), original_geometry_value, strict=True))):
                    raise ValueError("The archived diagnostic PDF changes the original physical sheet")
