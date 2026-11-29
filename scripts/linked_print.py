"""Verify linked upstream Print job tables whose file identities are recorded separately."""
import csv
import io
import json
import re
from pathlib import PurePosixPath

from core import digest


def rows(raw):
    return csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter="\t")


def verify_control_print(doc, raw):
    """Bind the archived control's Print job and capture conditions to the held files."""
    from indexed_print import print_fields

    records = json.loads(raw)["records"]
    matches = [row for row in records if row["independent_print"]["job_id"] == doc["print_job"]]
    if len(matches) != 1:
        raise ValueError("Expected one archived control for the Print job")
    row = matches[0]
    receipt = row["independent_print"]
    engine, pages, _ = print_fields(
        {**receipt, "pages": receipt.get("pdf_page_count"), "bytes": row.get("pdf_bytes")},
        "mcp-print-references-v1",
    )
    if (row["key"] != doc["id"]
            or (row["input"], row["pdf"]) != (doc["input"], doc["pdf"])
            or (row["input_sha256"], row["pdf_sha256"]) != (doc["source_sha256"], doc["pdf_sha256"])
            or (receipt["input_sha256"], receipt["pdf_sha256"]) != (doc["source_sha256"], doc["pdf_sha256"])
            or type(row["input_bytes"]) is not int or row["input_bytes"] < 1
            or (engine, pages) != (doc["hancom"], doc["pages"])
            or engine != "2020" or receipt["hancom_version"] != "11.0.0.9136"
            or receipt["input_format"] != "hwpx" or receipt["format"] != "pdf"
            or receipt.get("preprocess") is not None or doc["compat"] != "2022"):
        raise ValueError("Archived control Print job differs from the held input or PDF")

    captures = row["captures"]
    if len(captures) != 2 or {capture["backend"] for capture in captures} != {"native", "wasm"}:
        raise ValueError("Expected Native and WASM archived captures")
    basename = PurePosixPath(doc["input"]).name
    for capture in captures:
        command = capture["command"]
        if not isinstance(command, list) or any(not isinstance(arg, str) for arg in command):
            raise ValueError("Invalid archived capture command")
        for option, expected in (("--compat", doc["compat"]), ("--dpi", "96")):
            values = [value for name, value in zip(command, command[1:]) if name == option]
            if command.count(option) != 1 or values != [expected]:
                raise ValueError("Archived capture layout or DPI differs")
        if command.count("--file-target") != 1:
            raise ValueError("Expected one archived capture target")
        targets = command[command.index("--file-target") + 1:][:3]
        if (len(targets) != 3 or PurePosixPath(targets[1]).name != basename
                or PurePosixPath(targets[2]).suffix != ".pdf" or capture["page_counts"]["pdf"] != pages):
            raise ValueError("Archived capture source basename or PDF scope differs")


def verify_linked_print(doc, raw, read):
    table = PurePosixPath(doc["reference_evidence"])
    source, pdf = (PurePosixPath(doc[k]) for k in ("input", "pdf"))
    job = doc["print_job"]
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", job):
        raise ValueError("Invalid Print job identity")
    entries = [r for r in rows(raw) if r["job_id"] == job]
    if len(entries) != 1:
        raise ValueError("Expected one archived row for the Print job")
    row = entries[0]
    note = read(doc["reference_revision"], doc["print_note"])
    if digest(note) != doc["print_note_sha256"] or row["pages"] != str(doc["pages"]):
        raise ValueError("Print note or page count differs")
    lines = note.decode("utf-8").splitlines()
    if doc["reference_archive"] == "linked-print-files-v1":
        file_table = read(doc["reference_revision"], str(table.parent / "files.tsv"))
        if digest(file_table) != doc["file_table_sha256"]:
            raise ValueError("Print file table digest differs")
        if (source.parent != table.parent or pdf.parent != table.parent
                or doc["print_note"] != str(table.parent / "README.md")):
            raise ValueError("The file table and note must belong to the printed files")
        for name, sha in ((source.name, doc["source_sha256"]), (pdf.name, doc["pdf_sha256"]),
                          (table.name, digest(raw)), ("README.md", digest(note))):
            if [r["sha256"] for r in rows(file_table) if r["file"] == name] != [sha]:
                raise ValueError("Print file table differs from the linked file")
        ext = source.suffix[1:]
        prefix = f"| [{ext.upper()}]({source.name}) | [한컴2024 PDF]({pdf.name}) |"
        if (sum(line.startswith(prefix) for line in lines) != 1
                or row["input_format"] != ext or row["engine"] != doc["hancom"] or doc["hancom"] != "2024"
                or row["hancom_version"] != "13.0.0.3901" or row["input_preprocess"] != "none"
                or row["pdf_print_method"] != "0" or row["pdf_output_mode"] != "frame_print_to_pdf_ex_one_up"):
            raise ValueError("Print format, job conditions or linked input/PDF differ")
    elif doc["reference_archive"] == "linked-print-review-v1":
        if (row["input"] != str(source) or table.parent / row["pdf"] != pdf
                or row["input_sha256"] != doc["source_sha256"] or row["pdf_sha256"] != doc["pdf_sha256"]
                or row["input_integrity"] != "matched" or row["job_status"] != "succeeded"
                or row["engine"] != doc["hancom"] or doc["hancom"] != "2020" or row["print_method"] != "0"):
            raise ValueError("Archived Print job and file identities differ")
        facts = (f"actual job `{job}`", f"runtime11.0.0.9136/PrintMethod0/1-up/전{doc['pages']}쪽/input preprocess없음",
                 f"원본 SHA `{doc['source_sha256']}`", f"PDF SHA `{doc['pdf_sha256']}`")
        if sum(all(fact in line for fact in facts) for line in lines) != 1:
            raise ValueError("Missing the per-job attestation for both files and the Print conditions")
    else:
        raise ValueError("Unknown linked Print record format")
