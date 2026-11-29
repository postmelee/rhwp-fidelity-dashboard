"""Verify an archived Print job against the experiment's preserved-input index."""
import csv
import io
import json
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID


def verify_refreshed_frame_print(doc, raw, read):
    """Link an archived HWPX Print job to the successful server download."""
    from indexed_print import layout_source, relative

    source = PurePosixPath(relative(doc["input"], {".hwpx"}))
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    job = doc["print_job"]
    if str(UUID(job)) != job or doc["hancom"] != "2024" or doc["compat"] != "2024":
        raise ValueError("Invalid archived HWPX Print job or layout lane")

    archive = json.loads(raw)
    listed = [row for row in archive["pdfs"] if row["input"] == str(source)]
    downloads = [row for row in archive["download_receipts"] if row["job_id"] == job]
    if len(listed) != 1 or len(downloads) != 1:
        raise ValueError("Expected one archived HWPX Print and one download")
    row, download = listed[0], downloads[0]
    server = download["server"]
    conditions = {"engine": "2024", "hancom_version": "13.0.0.3901",
                  "pdf_output_mode": "frame_print_to_pdf_ex_one_up", "pdf_print_method": 0}
    if (row["job_id"] != job or server["job_id"] != job or row["pdf"] != str(pdf)
            or row["input_sha256"] != doc["source_sha256"]
            or len({row["sha256"], download["sha256"], server["sha256"], doc["pdf_sha256"]}) != 1
            or any(holder.get(key) != value for holder in (row, server) for key, value in conditions.items())
            or any(type(holder["pdf_print_method"]) is not int for holder in (row, server))
            or server["input_preprocess"] != "none" or server["engine_profile"] != "2024"
            or server["backend"] != "hwp-managed-direct-dll-host" or server["target"] != "pdf"
            or download["status"] != "success" or server["status"] != "success"
            or server["input_filename"] != source.name or server["output_filename"] != pdf.name
            or download["output_filename"] != pdf.name):
        raise ValueError("Archived Print and download identify different inputs or conditions")
    sizes = (row["bytes"], download["size"], server["size"])
    pages = (row["pages"], server["pdf_page_count"], doc["pages"])
    if (any(type(count) is not int or count < 1 for count in (*sizes, *pages))
            or len(set(sizes)) != 1 or len(set(pages)) != 1):
        raise ValueError("Archived Print and download have different sizes or page scopes")

    input_data = read(doc["reference_revision"], str(source))
    pdf_data = read(doc["reference_revision"], str(pdf))
    if (sha256(input_data).hexdigest() != doc["source_sha256"] or layout_source(input_data, doc) != doc["compat"]
            or len(pdf_data) != sizes[0] or sha256(pdf_data).hexdigest() != doc["pdf_sha256"]):
        raise ValueError("Held HWPX or PDF differs from the archived Print")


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


def verify_archived_hwp3(doc, raw, read):
    """Verify a legacy HWP3 source and the explicit layout used for this Print pair."""
    from indexed_print import JOB, checked_asset, relative

    receipt = json.loads(raw)
    source = relative(doc["input"], {".hwp"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = receipt.get("job_id")
    if (receipt.get("input") != source or receipt.get("pdf") != pdf
            or receipt.get("input_sha256") != doc["source_sha256"] or receipt.get("pdf_sha256") != doc["pdf_sha256"]
            or not isinstance(job, str) or not JOB.fullmatch(job) or job != doc["print_job"]):
        raise ValueError("HWP3 Print job or file identities differ")
    if (receipt.get("engine") != doc["hancom"] or doc["hancom"] != "2020"
            or receipt.get("hancom_version") != "11.0.0.9136" or type(receipt.get("pdf_print_method")) is not int
            or receipt["pdf_print_method"] != 0 or receipt.get("pdf_output_mode") != "hancom2020_pdf_driver_one_up"
            or receipt.get("input_preprocess", "none") != "none" or receipt.get("preprocess") is not None
            or receipt.get("scope") != "원본 무변경, 원본 용지·방향, 전쪽 한 쪽씩 Print"
            or type(receipt.get("pdf_page_count")) is not int or type(doc["pages"]) is not int
            or receipt["pdf_page_count"] != doc["pages"] or doc["pages"] < 1):
        raise ValueError("Expected unchanged whole-document one-up Hancom Print")
    rev = doc["reference_revision"]
    data = checked_asset(read, rev, source, doc["source_sha256"])
    if not data.startswith(b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05"):
        raise ValueError("Expected the original HWP3 file signature")
    table = checked_asset(read, rev, relative(doc["layout_evidence"], {".tsv"}), doc["layout_evidence_sha256"])
    rows = [row for row in csv.DictReader(io.StringIO(table.decode("utf-8-sig")), delimiter="\t")
            if row["input"] == source and row["pdf"] == pdf]
    if len(rows) != 1:
        raise ValueError("Expected one recorded execution for this source and Print PDF")
    row = rows[0]
    if (row["executed_input"] != source or row["executed_pdf"] != pdf
            or row["input_sha256"] != doc["source_sha256"] or row["pdf_sha256"] != doc["pdf_sha256"]
            or row["pages"] != str(doc["pages"]) or row["compat"] != doc["compat"]
            or doc["compat"] not in {"2022", "2024"}):
        raise ValueError("HWP3 execution paths, layout lane or extent differ")
