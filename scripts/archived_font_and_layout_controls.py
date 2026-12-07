"""Verify the exact archived HFT, alignment and nested-layout reference Prints."""

from contextlib import closing
import json
from pathlib import PurePosixPath
import re

from archived_october19_prints import saved_page_sizes
from indexed_print import checked_asset, layout_source


HFT_NOTE = "samples/issue8697/README.md"
ALIGN = "mydocs/pr/assets/pr8319_evidence_alignment_20261027"
ALIGN_RECEIPTS = f"{ALIGN}/new-print-receipts.json"
ALIGN_DIAGNOSTIC = f"{ALIGN}/baseline_diagnostic/pr8033/diagnostic.json"
NESTED_NOTE = "mydocs/working/task_m100_7419_stage1.md"
UNKNOWN = "not recorded"
HFT = {
    f"samples/issue8697/hft-{name}-probe.hwpx":
        (HFT_NOTE, f"pdf/issue8697/hft-{name}-probe-2020.pdf", 4)
    for name in ("hanyang_junggothic", "sinmyeong_junggothic")
}
PICTURE = {
    f"{ALIGN}/baseline_diagnostic/pr8033/pr8033-fit.hwpx":
        (ALIGN_RECEIPTS, "pdf/pr8319_evidence_alignment_20261027/pr8033-fit-2020.pdf", 1),
    **{f"{ALIGN}/inputs/{name}.hwpx": (ALIGN_RECEIPTS, f"pdf/pr8319_evidence_alignment_20261027/{name}-2020.pdf", 1)
       for name in ("pr8037-body-picture-on-host", "pr8094-caption-number-sudal")},
}
NESTED = {
    f"tests/fixtures/issue7419-boundaries/nested-{name}.hwpx":
        (NESTED_NOTE, f"pdf/issue7419/nested-{name}-print-2024.pdf", 1)
    for name in ("same-line", "width-wrap")
}
ARCHIVE = {**HFT, **PICTURE, **NESTED}


def matches(report, source):
    return source in ARCHIVE and ARCHIVE[source][0] == report


def print_engine(source):
    return "2024" if source in NESTED else "2020"


def print_conditions(source):
    if source in NESTED:
        return "13.0.0.3901", "frame_print_to_pdf_ex_one_up", 0
    return "11.0.0.9136", UNKNOWN if source in HFT else "hancom2020_pdf_driver_one_up", 0


def original_digest_pair(evidence, source, pdf, raw, read, revision):
    if evidence == HFT_NOTE:
        note = raw.decode()
        if "한컴 2020(11.0.0.9136) Print method 0, 각 4쪽." not in note:
            raise ValueError("The original four-page HFT Print conditions are missing")
        start = f"| {PurePosixPath(source).name} | "
        line, = [line for line in note.splitlines() if line.startswith(start) and f"| ../../{pdf} |" in line]
        return exact_two_digests(line)
    if evidence == NESTED_NOTE:
        note = raw.decode()
        if ("모든9개 입력을 한컴2024 `13.0.0.3901`, `PrintMethod=0`, `frame_print_to_pdf_ex_one_up`으로 새로 출력했다." not in note
                or "기준은 `pdf/issue7419/*-print-2024.pdf`다." not in note):
            raise ValueError("The historic exact #7419 Print conditions differ")
        start = f"| `{PurePosixPath(source).name}` | "
        line, = [line for line in note.splitlines() if line.startswith(start)]
        return exact_two_digests(line)

    key = PurePosixPath(source).stem
    report, = [item for item in json.loads(raw) if item["key"] == key]
    version, mode, method = print_conditions(source)
    if (report["engine"], report["hancom_version"], report["pdf_output_mode"], report["pdf_print_method"]) != (
            "2020", version, mode, method) or type(report["pdf_print_method"]) is not int:
        raise ValueError("The original alignment Print job conditions differ")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", report["job_id"]):
        raise ValueError("The alignment Print job identifier is invalid")
    if key == "pr8033-fit":
        case = json.loads(read(revision, ALIGN_DIAGNOSTIC))
        if case["kind"] != "base_diagnostic_only" or case["independent_hancom_print_pages"] != 1:
            raise ValueError("The diagnostic Print must be scoped to the diagnostic fixture")
    else:
        index = json.loads(read(revision, f"{ALIGN}/alignment.json"))
        case, = [item for item in index["records"] if (item.get("input"), item.get("pdf")) == (source, pdf)]
    if (case["input"], case["pdf"], case["input_sha256"]) != (source, pdf, report["input_sha256"]):
        raise ValueError("The alignment receipt does not match the pinned original and PDF")
    return case["input_sha256"], case["pdf_sha256"]


def exact_two_digests(line):
    input_hash, pdf_hash = re.findall(r"`([a-f0-9]{64})`", line)
    return input_hash, pdf_hash


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The recovered reference does not identify a reviewed control")
    report, pdf_path, pages = ARCHIVE[source]
    version, mode, method = print_conditions(source)
    engine = print_engine(source)
    compat = "2024" if engine == "2024" else "2022"
    conditions = ("pdf", "pages", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if (tuple(doc[field] for field in conditions) != (pdf_path, pages, compat, engine, version, mode, method, UNKNOWN)
            or type(doc["print_method"]) is not int):
        raise ValueError("The reviewed control Print configuration differs")

    revision = doc["reference_revision"]
    source_sha, pdf_sha = original_digest_pair(report, source, pdf_path, raw, read, revision)
    if (source_sha, pdf_sha) != (doc["source_sha256"], doc["pdf_sha256"]):
        raise ValueError("The reviewed control input and independent Print digests differ")
    original = checked_asset(read, revision, source, source_sha)
    pdf = checked_asset(read, revision, pdf_path, pdf_sha)
    if layout_source(original, doc) != compat or len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The reviewed control's saved layout or PDF bytes differ")
    verify_hwpx(original)
    expected_width, expected_height = saved_page_sizes(original)
    producer = "Hancom PDF 1.3.0.550"
    with pypdfium2.PdfDocument(pdf) as printed:
        creator = printed.get_metadata_value("Creator")
        creator_matches = (creator == producer if engine == "2024"
                           else re.fullmatch(r"Hwp 2020 (?:\d+\.){3}\d+", creator) is not None)
        if (len(printed) != pages or not creator_matches
                or printed.get_metadata_value("Producer") != producer):
            raise ValueError("The reviewed control does not have the expected physical Print product and page count")
        for index in range(len(printed)):
            with closing(printed[index]) as page:
                width, height = page.get_size()
                if (abs(width - expected_width) > 2 or abs(height - expected_height) > 2
                        or page.get_rotation() or page.get_cropbox() != page.get_mediabox()):
                    raise ValueError("The Print does not cover the original physical sheet")
