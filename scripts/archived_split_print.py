"""Bind retained original-input records to separate terminal Print receipts."""
import json
from pathlib import PurePosixPath

from core import digest
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import JOB, MODES, checked_asset
from recovered_print_tables import verify_content

TAB = "mydocs/pr/assets/issues7727_7732_20261114"
DECREE = "mydocs/pr/assets/issues7733_7738_20261117"
DECREES = {
    f"{DECREE}/decree-script-print-contract/script-size-2020-controls.hwpx",
    f"{DECREE}/decree-script-space/script-space-2020-controls.hwpx",
}
CONTROLS = {
    "tests/fixtures/issue7729/gradient-band-color-probe.hwpx":
        (f"{TAB}/gradient-channel/gradient-band-color-print-download.json", "gradient-band-color-probe-input.json", "none"),
    "tests/fixtures/issue7730/relative-size-half-space-probe.hwpx":
        (f"{TAB}/half-space-origin/print-download.json", "cause.json", "scripts_disabled"),
    "tests/fixtures/issue7730/underline-position-probe.hwpx":
        (f"{TAB}/underline-baseline/print-download.json", "cause.json", "scripts_disabled"),
    "tests/fixtures/issue7727/stored-right-tab-outside-frame-probe.hwpx":
        (f"{TAB}/stored-tab-control/outside-print-download.json", "outside-frame-control.json", "scripts_disabled"),
    "tests/fixtures/issue7727/stored-right-tab-independent-probe.hwpx":
        (f"{TAB}/stored-tab-control/stored-tab-independent-download.json", "cause.json", "scripts_disabled"),
    "tests/fixtures/issue7727/stored-right-tab-with-lines-probe.hwp":
        (f"{TAB}/stored-tab-control/stored-tab-lines-download.json", "cause.json", "scripts_disabled"),
    **{path: (str(PurePosixPath(path).with_name("download.json")), "generation.json", "none") for path in DECREES},
}

# The archived Hancom boilerplate declares the document and contains an empty New event handler.
INERT_HWPX_SCRIPTS = {
    "Scripts/headerScripts.js": "f23abe459e32a899af2081e05752afe193fb00489405be94799b3658b7d5688f",
    "Scripts/sourceScripts.js": "5d7a68005602c589c8d272d040c6bf7a1054d394b871f9cb0e515b60fc690e99",
}
CREATOR_VARIANTS = {
    "underline-position-probe.hwpx": "Hwp 2020 0.500.0.1000",
    "script-size-2020-controls.hwpx": "Hwp 2020 528.0.0.0",
}


def split_print_preprocess(report, path):
    registration = CONTROLS.get(path)
    return registration[2] if registration and report == registration[0] else None


def verify_input_record(doc, raw, read):
    path = doc["input"]
    receipt, record_name, _ = CONTROLS[path]
    revision = doc["reference_revision"]
    directory = PurePosixPath(receipt).parent
    record = json.loads(read(revision, str(directory / record_name)))
    expected = doc["source_sha256"], doc["pdf_sha256"]
    if path in DECREES:
        checks = json.loads(read(revision, str(directory / "checksums.json")))
        if (checks[PurePosixPath(path).name], checks[record_name], checks["download.json"]) != (
                expected[0], digest(read(revision, str(directory / record_name))), digest(raw)):
            raise ValueError("Archived control generation and receipt checksums differ")
        actual = record["input_sha256"], expected[1]
    elif record_name == "gradient-band-color-probe-input.json":
        actual = record["derived_sha256"], expected[1]
    elif "files" in record:
        source, pdf = (record["files"][file] for file in (path, doc["pdf"]))
        actual = tuple(item["sha256"] if isinstance(item, dict) else item for item in (source, pdf))
        if "independent_probe" in record and record["independent_probe"]["job_id"] != doc["job_id"]:
            raise ValueError("Archived control names a different Print job")
    else:
        if (record.get("input", record.get("source")), record["pdf"]) != (path, doc["pdf"]):
            raise ValueError("Archived control names a different original or PDF")
        if "job_id" in record and record["job_id"] != doc["job_id"]:
            raise ValueError("Archived control names a different Print job")
        actual = record.get("input_sha256", record.get("source_sha256")), record["pdf_sha256"]
    if actual != expected:
        raise ValueError("Archived control input or PDF hash differs")


def verify_split_print(doc, raw, read):
    import pypdfium2
    from indexed_print import layout_source

    path = doc["input"]
    expected = split_print_preprocess(doc["reference_evidence"], path)
    release = "11.0.0.9136"
    mode = MODES["2020"][1]
    if (expected is None or (doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"])
            != ("2020", release, mode, expected) or type(doc["print_method"]) is not int or doc["print_method"] != 0
            or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unrecognized archived control Print conditions")
    packet = json.loads(raw)
    server = packet["server"]
    source_leaf = PurePosixPath(path).name
    required = {"job_id": doc["job_id"], "input_filename": source_leaf, "engine": "2020", "hancom_version": release,
                "pdf_print_method": 0, "pdf_output_mode": mode, "input_preprocess": expected,
                "sha256": doc["pdf_sha256"], "pdf_page_count": doc["pages"], "size": doc["pdf_bytes"], "status": "success"}
    if ((packet["job_id"], packet["sha256"], packet["size"]) != (doc["job_id"], doc["pdf_sha256"], doc["pdf_bytes"])
            or any(server.get(key) != value for key, value in required.items())
            or type(server["pdf_print_method"]) is not int):
        raise ValueError("Terminal control Print receipt differs")
    verify_input_record(doc, raw, read)
    revision = doc["reference_revision"]
    source = checked_asset(read, revision, path, doc["source_sha256"])
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Archived control saved layout generation differs")
    if path.endswith(".hwp"):
        blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
                 for stream, filename in BLANK_STREAMS.items()}
        verify_self_contained_hwp(source, blank)
    else:
        verify_content(source, INERT_HWPX_SCRIPTS if expected == "scripts_disabled" else None)
    pdf = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    with pypdfium2.PdfDocument(pdf) as opened:
        metadata = opened.get_metadata_dict()
        if (len(pdf), len(opened), metadata.get("Producer"), metadata.get("Creator")) != (
                doc["pdf_bytes"], doc["pages"], "Hancom PDF 1.3.0.550",
                CREATOR_VARIANTS.get(source_leaf, "Hwp 2020 0.0.0.0")):
            raise ValueError("Archived control PDF differs from its Print result")
