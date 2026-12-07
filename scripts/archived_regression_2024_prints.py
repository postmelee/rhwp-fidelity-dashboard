"""Validate the 2024 one-up Prints of the original regression input packages."""

from contextlib import closing
import re

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source


BASE = "pdf/issue7642-failed-regression-print"
REPORT = f"{BASE}/README.md"
UNKNOWN = "not recorded"
PDF_PRODUCT = "Hancom PDF 1.3.0.550"
ROW = re.compile(
    r"^\| \[[^\]]+\]\(\.\./\.\./([^)]+)\) \| \[[^\]]+\]\(([^)]+)\) \| (2020|2024) "
    r"\| ([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}) \| `([a-f0-9]{64})` \| `([a-f0-9]{64})` \|$",
    re.MULTILINE,
)


def archive_rows(raw):
    note = raw.decode()
    if ("기존 입력 파일은 수정하지 않았다." not in note
            or "한컴 2020/2024 인쇄(PrintMethod 0, one-up)" not in note):
        raise ValueError("The archive does not attest separate one-up Prints of the original packages")
    entries = ROW.findall(note)
    rows = {source: (f"{BASE}/{pdf}", engine, job, source_sha, pdf_sha)
            for source, pdf, engine, job, source_sha, pdf_sha in entries}
    if len(rows) != 11 or len(rows) != len(entries):
        raise ValueError("The original regression Print inventory differs")
    return rows


def matches(report, source):
    return report == REPORT and re.fullmatch(r"samples/3-11월_실전_통합_[^/]+\.hwpx", source) is not None


def print_engine(source):
    return "2024"


def print_conditions(source):
    if not matches(REPORT, source):
        raise ValueError("Unknown original regression HWPX")
    return UNKNOWN, "one-up", 0


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The exact archive for the original HWPX differs")
    pdf_path, engine, job, source_sha, pdf_sha = archive_rows(raw)[source]
    version, mode, method = print_conditions(source)
    fields = ("pdf", "hancom", "job_id", "source_sha256", "pdf_sha256", "hancom_version", "print_mode",
              "print_method", "input_preprocess")
    if (engine != print_engine(source)
            or tuple(doc[key] for key in fields) != (pdf_path, engine, job, source_sha, pdf_sha, version, mode, method, UNKNOWN)
            or type(doc["print_method"]) is not int):
        raise ValueError("The PDF, job, exact input or documented Print conditions differ")

    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf_path, pdf_sha)
    if len(printed) != doc["pdf_bytes"] or layout_source(original, doc) != doc["compat"]:
        raise ValueError("The archived bytes or saved layout generation differ")
    verify_hwpx(original)
    expected, = original_geometry(original)
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (21, PDF_PRODUCT, PDF_PRODUCT) or doc["pages"] != 21:
            raise ValueError("The archived regression Print product or physical page count differs")
        for index in range(len(pdf)):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 2 for actual, saved in zip(page.get_size(), expected, strict=True))):
                    raise ValueError("The original Print is cropped or uses different physical sheets")
