"""Verify the exact desktop Prints of four generated #7620 HWP fixtures."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
import zlib

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source


SOURCE = "samples/issue7620"
PDF = "pdf/issue7620"
EVIDENCE = f"{SOURCE}/MANIFEST.json"
NOTE = f"{SOURCE}/README.md"
NAMES = ("e-cellbreak-row-moves-next-page", "f-rowbreak-row-splits-at-line")
TAGGED = {f"{SOURCE}/{name}.hwp": f"{PDF}/{name}-tagged-2020.pdf" for name in NAMES}
ORIGINALS = {f"{SOURCE}/legacy-unmarked/{name}.hwp": f"{PDF}/{name}-2020.pdf" for name in NAMES}
ARCHIVE = {**TAGGED, **ORIGINALS}
VERSION = "11.0.0.9136"
MODE = "hancom2020_pdf_driver_one_up"
UNKNOWN = "not recorded"


def matches(report, source):
    return report == EVIDENCE and source in ARCHIVE


def print_conditions(source):
    if source not in ARCHIVE:
        raise ValueError("Unknown #7620 generated cellbreak fixture")
    return VERSION, MODE, 0


def check_tagged(original, legacy):
    import olefile

    def streams(data):
        with olefile.OleFileIO(BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT) as container:
            return {"/".join(path): container.openstream(path).read() for path in container.listdir()}

    current = streams(original)
    before = streams(legacy)
    marker = current.pop("RhwpLineSegTags", b"")
    if current != before or len(marker) != 40 or marker[:8] != b"RHWPLT01":
        raise ValueError("The tagged original differs beyond the expected local LineSeg marker")
    bodies = {sha256(zlib.decompress(raw, -15)).digest()
              for name, raw in before.items() if name.startswith("BodyText/")}
    if marker[8:] not in bodies:
        raise ValueError("The local LineSeg marker names another saved BodyText section")


def verify_print(doc, raw, read):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown #7620 source")
    pdf_path = ARCHIVE[source]
    conditions = tuple(doc[field] for field in ("pdf", "compat", "hancom", "hancom_version",
                                                "print_mode", "print_method", "input_preprocess", "pages"))
    if conditions != (pdf_path, "2022", "2020", VERSION, MODE, 0, UNKNOWN, 2) or type(doc["print_method"]) is not int:
        raise ValueError("The exact #7620 archived desktop Print conditions differ")

    archive = json.loads(raw)
    print_source = archive["cellbreak_reference"]
    if (print_source["product"], print_source["method"], print_source["pdf_producer"],
            print_source["reference_role"]) != (
                "Windows Hancom 2020 11.0.0.9136", "MCP engine 2020; Print method 0; hancom2020_pdf_driver_one_up",
                "Hancom PDF 1.3.0.550", "independent Desktop Print"):
        raise ValueError("The #7620 archived Print product or method differs")
    row, = [item for item in archive["files"] if f"{SOURCE}/{item['path']}" == source]
    if (row["sha256"], row["reference_pdf"], row["reference_pdf_sha256"], row["reference_pdf_pages"]) != (
            doc["source_sha256"], pdf_path, doc["pdf_sha256"], 2):
        raise ValueError("The archive identifies a different generated HWP or two-page Print")
    revision = doc["reference_revision"]
    note = read(revision, NOTE).decode()
    if ("동일 입력을 Windows Hancom 2020 `11.0.0.9136`의 MCP Print(method 0, one-up)로" not in note
            or "구 입력의 Desktop Print 및 메인테이너 보정 증거를 새 입력의 재측정으로 바꾸어 쓰지 않습니다." not in note):
        raise ValueError("The archived desktop Print statement does not preserve both source conditions")
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if layout_source(original, doc) != "2022" or (len(original), len(pdf)) != (row["bytes"], doc["pdf_bytes"]):
        raise ValueError("The #7620 saved layout or stored byte counts differ")
    blank = {path: read(revision, f"src/parser/hwpx/blank2010_assets/{name}") for path, name in BLANK_STREAMS.items()}
    verify_self_contained_hwp(original, blank)
    if source in TAGGED:
        filename = source.removeprefix(f"{SOURCE}/")
        old = checked_asset(read, revision, f"{SOURCE}/legacy-unmarked/{filename}", row["legacy_unmarked_sha256"])
        check_tagged(original, old)
    with pypdfium2.PdfDocument(pdf) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
                2, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The archived #7620 PDF is not the two-page Hancom 2020 Print")
        for index in range(2):
            with closing(printed[index]) as page:
                if (page.get_size() != (595.0, 841.0) or page.get_rotation()
                        or page.get_cropbox() != page.get_mediabox()):
                    raise ValueError("The archive does not preserve each full printed sheet")
