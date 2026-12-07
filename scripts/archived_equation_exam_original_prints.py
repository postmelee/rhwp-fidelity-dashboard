"""Verify the exact archived independent Prints of three original exam HWPX files."""

from contextlib import closing
import csv
from io import BytesIO, StringIO
import re

from archived_equation_saved_prints import physical_sheet
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source

SEPTEMBER = "samples/3-09월_교육_통합_2023.hwpx"
OCTOBER = "samples/3-10월_교육_통합_2022.hwpx"
SOCIAL = "samples/hwpx/exam_social-p1.hwpx"
NOVEMBER_HWP = "samples/3-11월_실전_통합_2024-구분선위0미주사이20구분선아래2.hwp"
NOVEMBER_HWPX = "samples/3-11월_실전_통합_2024-구분선위20미주사이0구분선아래20.hwpx"
STOCK_LINKS = (bytes(524), bytes(520) + b"\x01" + bytes(3))
SWEEP = "mydocs/pr/assets/issue7642/final_sweep_20261019/summary.tsv"
UNKNOWN = "not recorded"
PRODUCT = "Hancom PDF 1.3.0.550"
BASE = "mydocs/working/task_m100_7642_stage"
RECORDS = {
    SEPTEMBER: (f"{BASE}1351.md", "all-05", "2024", 20, "2024"),
    OCTOBER: (f"{BASE}78.md", "all-13", "2024", 18, "2024"),
    SOCIAL: (f"{BASE}1476.md", "all-51", "2020", 1, "2022"),
    NOVEMBER_HWP: (f"{BASE}89.md", "all-20", "2024", 22, "2024"),
    NOVEMBER_HWPX: (f"{BASE}41.md", "all-27", "2024", 21, "2024"),
}


def matches(report, source):
    return source in RECORDS and RECORDS[source][0] == report


def print_engine(source):
    return RECORDS[source][2]


def print_conditions(source):
    if source not in RECORDS:
        raise ValueError("Unknown printed original exam")
    return UNKNOWN, UNKNOWN, UNKNOWN


def archive_record(source, raw, read, revision):
    _, key, _, pages, compat = RECORDS[source]
    note = raw.decode()
    scope = csv.DictReader(StringIO(read(revision, SWEEP).decode()), delimiter="\t")
    row, = [row for row in scope if row["input"] == source and row["key"] == key]
    pdf = row["pdf"]
    if (row["executed_input"], row["executed_pdf"], row["pages"], row["compat"]) != (source, pdf, str(pages), compat):
        raise ValueError("The full sweep binds a different printed original")
    if source == SEPTEMBER:
        marker = re.compile(rf"(?m)^\| `{re.escape(source)}` \| `([a-f0-9]{{64}})` \| `{re.escape(pdf)}` / `([a-f0-9]{{64}})` \|")
        ((source_sha, print_sha),) = marker.findall(note)
        if "각 원본에 대응하는 독립 PDF" not in note or "각 문서의 14쪽" not in note:
            raise ValueError("The independent September original Print is not attested")
    elif source == OCTOBER:
        if f"대상은 `{source}`의 원본" not in note or f"2024에서 Print한 `{pdf}`" not in note:
            raise ValueError("The independent October original Print is not attested")
        source_sha, = re.findall(r"원본 SHA는 ([a-f0-9]{64})", note)
        print_sha, = re.findall(r"PDF SHA는 ([a-f0-9]{64})", note)
    elif source == NOVEMBER_HWP:
        if (f"`{source}`" not in note or f"Print PDF `{pdf}`" not in note
                or "기준은 원본과 대응하는 독립 한컴 2024" not in note
                or "한컴 저장본·기준 출력으로 사용하지 않으며 원본을 대체하지 않는다." not in note):
            raise ValueError("The independent Print of the exact November HWP is not attested")
        source_sha, print_sha = row["input_sha256"], row["pdf_sha256"]
    elif source == NOVEMBER_HWPX:
        directory, same_name = pdf.rsplit("/", 1)
        expected_pdf = f"equation-26-{source.rsplit('/', 1)[-1].removesuffix('.hwpx')}-hwpx-print-2024.pdf"
        if (same_name != expected_pdf or f"대상 원본은 `{source}`" not in note
                or f"한컴 2024 Print는 `{directory}/`의 같은 이름" not in note
                or "`equation-26-…-hwpx-print-2024.pdf`" not in note):
            raise ValueError("The independent Print of the exact November HWPX is not attested")
        source_sha, print_sha = row["input_sha256"], row["pdf_sha256"]
    else:
        if not all(marker in note for marker in (
            "| 입력 | 독립 Print PDF | 전체 쪽수",
            f"| `{source}` | `{pdf}` | 1 |",
            "기존 입력과 PDF는 모두 추적 중인 파일",
            "입력/PDF의 개별 SHA-256은",
        )):
            raise ValueError("The independent single-page social HWPX Print is not attested")
        source_sha, print_sha = row["input_sha256"], row["pdf_sha256"]
    if (source_sha, print_sha) != (row["input_sha256"], row["pdf_sha256"]):
        raise ValueError("The operator notes and full sweep bind different exact input or Print digests")
    return pdf, source_sha, print_sha, pages, compat


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The independent exam Print note differs")
    revision = doc["reference_revision"]
    pdf_path, source_sha, print_sha, pages, compat = archive_record(source, raw, read, revision)
    engine = print_engine(source)
    fields = ("pdf", "source_sha256", "pdf_sha256", "pages", "compat", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "job_id")
    if tuple(doc.get(field) for field in fields) != (
        pdf_path, source_sha, print_sha, pages, compat, engine, *print_conditions(source), UNKNOWN, None
    ):
        raise ValueError("The exact exam source, Print PDF or documented print conditions differ")
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf_path, print_sha)
    if len(printed) != doc["pdf_bytes"] or layout_source(original, doc) != compat:
        raise ValueError("The exact source layout or PDF length differs")
    if source == NOVEMBER_HWP:
        import olefile

        with olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT) as document:
            link = document.openstream("DocOptions/_LinkDoc").read(525)
        if link not in STOCK_LINKS:
            raise ValueError("The November HWP has a non-stock document link")
        blank = {key: read(revision, f"src/parser/hwpx/blank2010_assets/{name}")
                 for key, name in BLANK_STREAMS.items()}
        blank["DocOptions/_LinkDoc"] = link
        verify_self_contained_hwp(original, blank)
        geometry = physical_sheet(original)
    else:
        verify_hwpx(original)
        geometry, = original_geometry(original)
    creator = PRODUCT if engine == "2024" else "Hwp 2020 0.0.0.0"
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (pages, creator, PRODUCT):
            raise ValueError("The archived original exam Print producer or page count differs")
        for index in range(pages):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 1 for actual, saved in zip(page.get_size(), geometry, strict=True))):
                    raise ValueError("The archived original exam Print changes its physical sheet")
