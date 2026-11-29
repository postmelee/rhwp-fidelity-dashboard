"""Verify Public API fixtures preserved with their Hancom Print outputs."""
from datetime import datetime
import json
from pathlib import PurePosixPath


def verify_copied_api_print(doc, raw, read):
    """Bind a preserved public API fixture to its original no-preprocessing Print."""
    from indexed_print import JOB, checked_asset, layout_source, relative

    source = relative(doc["input"], {".hwpx"})
    reference = relative(doc["pdf"], {".pdf"})
    job = doc["print_job"]
    if not JOB.fullmatch(job) or (doc["hancom"], doc["compat"]) != ("2020", "2022"):
        raise ValueError("Public API fixture requires an original Hancom 2020 Print")

    archive = json.loads(raw)
    if (archive.get("byte_copies_only") is not True
            or type(archive.get("new_document_generation")) is not int
            or archive["new_document_generation"] != 0):
        raise ValueError("Public API archive does not establish byte-preserved inputs")

    matches = [row for row in archive["records"]
               if row["input"]["path"] == source or row["print"]["job_id"] == job]
    if len(matches) != 1:
        raise ValueError("Expected one public API fixture record for the path and job")
    row = matches[0]
    input_record, pdf_record, receipt = row["input"], row["pdf"], row["print"]
    if ((input_record["path"], input_record["sha256"], pdf_record["path"], pdf_record["sha256"])
            != (source, doc["source_sha256"], reference, doc["pdf_sha256"])):
        raise ValueError("Public API archive identifies another original or PDF")

    required = {"job_id": job, "engine": "2020", "hancom_version": "11.0.0.9136",
                "backend": "hwp-managed-direct-dll-host", "input_preprocess": "none",
                "pdf_print_method": 0, "pdf_output_mode": "hancom2020_pdf_driver_one_up",
                "pdf_page_count": doc["pages"]}
    timestamp = receipt.get("completed_at")
    if (not isinstance(timestamp, str) or not timestamp.endswith("Z")
            or datetime.fromisoformat(timestamp).tzinfo is None
            or any(receipt.get(key) != value for key, value in required.items())
            or any(type(receipt[key]) is not int for key in ("pdf_print_method", "pdf_page_count"))
            or doc["pages"] < 1):
        raise ValueError("Public API Print job has different completion, settings or page count")

    originals = [input_record["original_path"], pdf_record["original_path"]]
    if (any(not PurePosixPath(path).is_absolute() for path in originals)
            or PurePosixPath(originals[0]).name != PurePosixPath(source).name
            or PurePosixPath(originals[1]).suffix != ".pdf"):
        raise ValueError("Public API fixture changed its original execution filename")

    candidates = row["candidate"]
    if len(candidates) != 2 or {entry["backend"] for entry in candidates} != {"native", "wasm"}:
        raise ValueError("Expected Native and WASM provenance of the preserved public API fixture")
    for entry in candidates:
        command = entry["command"]
        if (type(entry["pages"]) is not int or entry["pages"] != doc["pages"]
                or not isinstance(command, list) or not all(isinstance(token, str) for token in command)
                or command.count("--file-target") != 1):
            raise ValueError("Public API sweep does not link the original input and page count")
        position = command.index("--file-target")
        if (command[position + 2:position + 4] != originals
                or any(command.count(flag) != 1 or command[command.index(flag) + 1:command.index(flag) + 2] != [value]
                       for flag, value in (("--compat", "2022"), ("--dpi", "96")))
                or "--page" in command or "--pages" in command
                or command.count("--wasm-pkg") != (1 if entry["backend"] == "wasm" else 0)):
            raise ValueError("Public API sweep used different originals or execution conditions")

    for record, path in ((input_record, source), (pdf_record, reference)):
        data = checked_asset(read, doc["reference_revision"], path, record["sha256"])
        if type(record["bytes"]) is not int or record["bytes"] != len(data):
            raise ValueError("Public API Print byte count differs")
        if path == source and layout_source(data, doc) != doc["compat"]:
            raise ValueError("Public API fixture save metadata differs from the declared layout")
