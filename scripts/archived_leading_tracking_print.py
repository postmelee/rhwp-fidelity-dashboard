"""Verify the archived six-page Print of the exact synthetic spacing control."""

from contextlib import closing
import re

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source

SOURCE = "tests/fixtures/justified_edge_spaces/leading-tracking-contract.hwpx"
REPORT = "tests/fixtures/justified_edge_spaces/README.md"
PDF = "pdf/issue7642-leading-tracking-contract/leading-tracking-contract-2020.pdf"
PAGES = 6
UNKNOWN = "not recorded"


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_engine(source):
    if source != SOURCE:
        raise ValueError("Unknown independent spacing Print")
    return "2020"


def print_conditions(source):
    print_engine(source)
    return (UNKNOWN, UNKNOWN, UNKNOWN)


def archive_record(raw):
    note = raw.decode()
    if not all(marker in note for marker in (
        "수동 합성 입력이다.",
        f"[원문 그대로 한컴 Print로 출력한 6쪽](../../../{PDF})",
        "HWP/HWPX 재저장을 기준으로 사용하지 않았다.",
    )):
        raise ValueError("The independent Print note does not attest the unchanged input")
    source_sha, = re.findall(r"(?m)^- 입력 SHA-256: `([a-f0-9]{64})`$", note)
    pdf_sha, = re.findall(r"(?m)^- PDF SHA-256: `([a-f0-9]{64})`$", note)
    job, = re.findall(
        r"(?m)^- 한컴 MCP engine: `2020`, job `([a-f0-9-]{36})`, target `pdf`\.", note
    )
    return source_sha, pdf_sha, job


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The independent spacing Print note or input differs")
    fields = ("source_sha256", "pdf_sha256", "job_id", "pdf", "pages", "compat", "hancom",
              "hancom_version", "print_mode", "print_method", "input_preprocess")
    expected = (*archive_record(raw), PDF, PAGES, "2022", print_engine(source),
                *print_conditions(source), "none")
    if tuple(doc[field] for field in fields) != expected:
        raise ValueError("The independent spacing Print identity or conditions differ")
    revision = doc["reference_revision"]
    source_bytes = checked_asset(read, revision, source, doc["source_sha256"])
    pdf_bytes = checked_asset(read, revision, PDF, doc["pdf_sha256"])
    if layout_source(source_bytes, doc) != doc["compat"] or len(pdf_bytes) != doc["pdf_bytes"]:
        raise ValueError("The archived spacing control layout or PDF length differs")
    verify_hwpx(source_bytes)
    expected_geometry, = original_geometry(source_bytes)
    with pypdfium2.PdfDocument(pdf_bytes) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
            PAGES, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The archived spacing PDF producer or page count differs")
        for index in range(PAGES):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - original) > 1 for actual, original in
                               zip(page.get_size(), expected_geometry, strict=True))):
                    raise ValueError("The spacing Print crop or physical page size differs")
