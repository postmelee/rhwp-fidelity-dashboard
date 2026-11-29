"""Verify an archived Print job against the experiment's preserved-input index."""
import csv
import io
import json
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID


def verify_preserved_print(doc, raw, read):
    archive = json.loads(raw)
    if archive.get("schema") != "rhwp-independent-print-evidence-v1":
        raise ValueError("Unknown independent Print archive")
    folder = PurePosixPath(doc["reference_evidence"]).parent
    matched = [job for job in archive["records"] if
               (job["input_sha256"], job["pdf_sha256"]) == (doc["source_sha256"], doc["pdf_sha256"])]
    if len(matched) != 1:
        raise ValueError("Expected a unique archived Print job for both digests")
    job = matched[0]
    if (job["pdf"] not in {doc["pdf"], str(PurePosixPath(doc["pdf"]).relative_to(folder))}
            or str(UUID(job["job_id"])) != job["job_id"] or type(job["pdf_print_method"]) is not int
            or job["pdf_print_method"] != 0 or job["input_preprocess"] != "none"
            or job["engine"] != doc["hancom"] or doc["hancom"] != "2020"
            or job["hancom_version"] != "11.0.0.9136" or job["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
            or type(job["pdf_page_count"]) is not int or not 0 < job["pdf_page_count"] == doc["pages"]):
        raise ValueError("Archived job differs from the original-input Print contract")
    table = read(doc["reference_revision"], str(folder / "api-condition-index.tsv"))
    if sha256(table).hexdigest() != doc["condition_index_sha256"]:
        raise ValueError("Preserved-input index digest differs")
    rows = [row for row in csv.DictReader(io.StringIO(table.decode()), delimiter="\t")
            if row["scope_index"] == str(job["scope_index"]) and row["key"] == job["key"]]
    if len(rows) != 2 or {row["backend"] for row in rows} != {"native", "wasm"}:
        raise ValueError("Expected both producer rows for one archived condition")
    for row in rows:
        name = PurePosixPath(row["input_at_execution"]).name
        if (str(folder / row["preserved_input"]) != doc["input"]
                or row["input_sha256"] != doc["source_sha256"] or row["pdf"] != doc["pdf"]
                or row["pdf_sha256"] != doc["pdf_sha256"] or row["candidate_pages"] != str(doc["pages"])
                or name != doc["render_basename"] or not name.endswith(".hwpx")
                or PurePosixPath(doc["input"]).suffix != ".hwpx"):
            raise ValueError("Preserved-input path, execution name or PDF differs")


def verify_grouped_hwpx_print(doc, raw, read):
    """Bind a preserved HWPX to its exact one-up Print job and layout lane."""
    from indexed_print import layout_source, relative

    mapped = doc["reference_archive"] == "grouped-hwpx-print-v1"
    archived = json.loads(raw)["cases"]
    if mapped and isinstance(archived, dict):
        cases = archived.values()
    elif doc["reference_archive"] == "archived-hwpx-print-cases-v1" and isinstance(archived, list):
        cases = archived
    else:
        raise ValueError("Unsupported archived HWPX Print case shape")

    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = relative(str(PurePosixPath(doc["input"]).relative_to(folder)), {".hwpx"},
                      ("inputs",) if mapped else ())
    pdf = relative(str(PurePosixPath(doc["pdf"]).relative_to(folder)), {".pdf"},
                   ("pdf",) if mapped else ())
    matches = [case for case in cases if case["input"] == source]
    if len(matches) != 1:
        raise ValueError("Expected one preserved HWPX Print record for the input path")
    case = matches[0]
    job_id = case["job_id"]
    printed = case["print"]
    if (case["input_sha256"] != doc["source_sha256"] or case["pdf"] != pdf
            or case["pdf_sha256"] != doc["pdf_sha256"] or job_id != doc["job_id"]
            or str(UUID(job_id)) != job_id or sum(row["job_id"] == job_id for row in cases) != 1
            or doc["hancom"] != "2020" or printed["engine"] != "2020"
            or printed.get("engine_profile", "2020") != "2020"
            or printed.get("backend", "hwp-managed-direct-dll-host") != "hwp-managed-direct-dll-host"
            or printed["hancom_version"] != "11.0.0.9136"
            or type(printed["pdf_print_method"]) is not int or printed["pdf_print_method"] != 0
            or printed["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
            or printed["input_preprocess"] != "none"):
        raise ValueError("Preserved HWPX bytes or original-input Print job differ")
    counts = [case["pages"]] if "pages" in case else []
    if "pdf_page_count" in printed:
        counts.append(printed["pdf_page_count"])
    if mapped:
        backends = case["backends"]
        if set(backends) != {"native", "wasm"}:
            raise ValueError("Preserved HWPX Print requires both page-scope rows")
        counts.extend(row["whole_pages"] for row in backends.values())
    elif "measurements" in case:
        measurements = case["measurements"]
        if len(measurements) != 2 or {row["backend"] for row in measurements} != {"native", "wasm"}:
            raise ValueError("Preserved HWPX Print requires both page-scope rows")
        counts.extend(row["pages"] for row in measurements)
    if (not counts or type(doc["pages"]) is not int or doc["pages"] < 1
            or any(type(count) is not int or count != doc["pages"] for count in counts)):
        raise ValueError("Preserved HWPX Print page scope differs")
    content = read(doc["reference_revision"], doc["input"])
    if sha256(content).hexdigest() != doc["source_sha256"] or layout_source(content, doc) != doc["compat"]:
        raise ValueError("Preserved HWPX layout differs from the measurement input")
