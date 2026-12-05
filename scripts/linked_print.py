"""Verify linked upstream Print job tables whose file identities are recorded separately."""
import csv
import io
import json
import re
from pathlib import PurePosixPath

from core import digest


def rows(raw):
    return csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter="\t")


def verify_counter_print(doc, raw):
    """Check a before/after input against its pinned, separately printed reference."""
    import posixpath
    from indexed_print import JOB, relative

    note = PurePosixPath(doc["reference_evidence"])
    source = PurePosixPath(relative(doc["input"], {".hwp", ".hwpx"}))
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    phase = source.parent.name
    if (source.parent.parent != note.parent or phase not in {"before", "after"}
            or doc["hancom"] != "2020" or doc["compat"] != "2022" or not JOB.fullmatch(doc["job_id"])):
        raise ValueError("Unexpected before/after Print identity")

    section = raw.decode("utf-8").partition("\n## 입력과 독립 Print의 연결\n")[2].split("\n## ", 1)[0]
    header = "| 단계 | 입력 | 입력 SHA256 | 독립 Print | PDF SHA256 | job | 현재 Native |"
    conditions, separator, table = section.partition(header + "\n")
    if (not separator or "한컴2020 runtime11.0.0.9136·PrintMethod0·1-up·input_preprocess none이다." not in conditions
            or "동일 whole-input SHA일 때만 기존 Print를 재사용했다." not in conditions):
        raise ValueError("Missing counter Print conditions")
    records = [[field.strip() for field in line.strip("|").split("|")]
               for line in table.split("\n\n", 1)[0].splitlines()[1:]]
    link = posixpath.relpath(str(pdf), str(note.parent))
    evidence = [f"`{doc['source_sha256']}`", f"[{pdf.name}]({link})", f"`{doc['pdf_sha256']}`", f"`{doc['job_id']}`"]
    name = f"[{source.name}]({phase}/{source.name})"
    selected = [r for r in records if len(r) == 7 and r[1] == name]
    if len(selected) != 1 or selected[0][:6] != [phase, name, *evidence]:
        raise ValueError("No unique Print record for the requested counter path")
    for r in records:
        if len(r) != 7:
            raise ValueError("Malformed counter Print table")
        if r[5] == evidence[-1] and (r[2:6] != evidence or r[0] not in {"before", "after"}
                                     or r[1] != f"[{source.name}]({r[0]}/{source.name})"):
            raise ValueError("Counter Print job reused for different input or PDF")


def verify_output_digests(doc, archive):
    """Match the PDF-producing job in an archive of SaveAs and Print results."""
    from indexed_print import TERMINAL_PAIRS, print_fields

    if not isinstance(archive, list) or any(not isinstance(item, dict) for item in archive):
        raise ValueError("Expected an array of conversion results")
    matches = [item for item in archive if item.get("jobId") == doc["print_job"]]
    if len(matches) != 1:
        raise ValueError("Expected one conversion result for the Print job")
    row = matches[0]
    if (row.get("target") != "pdf" or row.get("inputSha256") != doc["source_sha256"]
            or row.get("outputSha256") != doc["pdf_sha256"]):
        raise ValueError("Print target or input/output digest differs")
    engine, pages, size = print_fields({
        "terminal": row.get("result"), "outer_job": row["jobId"],
        "input": doc["input"], "pdf_sha256": doc["pdf_sha256"],
    }, TERMINAL_PAIRS)
    if (engine, pages, size) != (doc["hancom"], doc["pages"], doc["pdf_bytes"]):
        raise ValueError("Print engine, page count or byte length differs")


def verify_hwpx_job(result, job, engine, build, mode):
    from indexed_print import JOB
    if (not isinstance(job, str) or not JOB.fullmatch(job)
            or result.get("engine") != engine or result.get("hancom_version") != build
            or type(result.get("pdf_print_method")) is not int or result["pdf_print_method"] != 0
            or result.get("pdf_output_mode") != mode or result.get("input_preprocess") != "none"):
        raise ValueError("Archived HWPX Print job conditions differ")


def verify_linked_hwpx(doc, archive):
    """Resolve the source/PDF pair and its own Print job in either archived layout."""
    keyed = doc["reference_archive"] == "linked-print-keyed-hwpx-v1"
    pairs = archive["pairs"] if keyed else archive["prints"]
    matches = [row for row in pairs if row["input"] == doc["input"]]
    if len(matches) != 1:
        raise ValueError("Expected one archived pair for the source path")
    pair = matches[0]
    key = pair["key"]
    if (not key or sum(row["key"] == key for row in pairs) != 1 or not doc["input"].endswith(".hwpx")
            or (pair["input_sha256"], pair["pdf"], pair["pdf_sha256"]) !=
            (doc["source_sha256"], doc["pdf"], doc["pdf_sha256"])):
        raise ValueError("Archived pair key, source or Print PDF differs")
    jobs = archive["hancom_print_contracts"] if keyed else pairs
    matches = [row for row in jobs if row["key"] == key]
    if len(matches) != 1:
        raise ValueError("Expected one archived Print contract for the key")
    job = matches[0]
    if (job["job_id"] != doc["print_job"] or sum(r["job_id"] == job["job_id"] for r in jobs) != 1
            or (job["input_sha256"], job["pdf_sha256"]) != (pair["input_sha256"], pair["pdf_sha256"])):
        raise ValueError("Print job and both file identities must agree")
    result = job["result"] if keyed else job["print"]
    if (doc["hancom"] != "2020" or type(doc["pages"]) is not int or doc["pages"] < 1
            or result.get("preprocess") is not None or result.get("status", "success") != "success"):
        raise ValueError("Expected original-input Windows Hancom 2020 Print")
    verify_hwpx_job(result, job["job_id"], doc["hancom"], "11.0.0.9136", "hancom2020_pdf_driver_one_up")
    if keyed:
        if (result.get("engine_profile") != doc["hancom"] or result.get("input_format") != "hwpx"
                or result.get("format") != "pdf" or result.get("backend") != "hwp-managed-direct-dll-host"
                or type(result.get("pdf_page_count")) is not int or result["pdf_page_count"] != doc["pages"]):
            raise ValueError("Print result profile, format or page count differs")
        runs = [r for r in archive["scores"] if r["key"] == key]
    else:
        runs = [r for r in archive["records"] if r["key"] == key and r["role"] == "candidate"]
        if (archive["compat"] != doc["compat"] or any(
                (r["input"], r["input_sha256"], r["pdf"], r["pdf_sha256"]) !=
                (doc["input"], doc["source_sha256"], doc["pdf"], doc["pdf_sha256"])
                or type(r["reference_pages"]) is not int or r["reference_pages"] != doc["pages"]
                for r in runs)):
            raise ValueError("Archived held files and reference page count differ")
    # Four files were preserved with a longer basename than their original run.
    # Read only the source operand of the historical command. Never execute it.
    expected = doc.get("render_basename", PurePosixPath(doc["input"]).name)
    if len(runs) != 2 or {r["backend"] for r in runs} != {"native", "wasm"}:
        raise ValueError("Expected both runs for the archived input basename")
    for row in runs:
        command = row["command"]
        if command.count("--file-target") != 1:
            raise ValueError("Ambiguous archived sweep command")
        args = command[command.index("--file-target") + 2:]
        if not args or PurePosixPath(args[0]).name != expected:
            raise ValueError("Archived execution basename differs")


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


def verify_row_receipt(doc, raw, read):
    """Verify the Print receipt attached to this exact held source and PDF."""
    from indexed_print import checked_asset, count_pdf_pages, layout_source

    records = json.loads(raw)["rows"]
    job = doc["print_job"]
    matches = [r for r in records if r["input"] == doc["input"]
               or (r.get("print_receipt") or {}).get("job_id") == job]
    if len(matches) != 1:
        raise ValueError("Expected one source and attached Print job")
    row = matches[0]
    receipt = row["print_receipt"]
    if (row["input"] != doc["input"] or row["pdf"] != doc["pdf"]
            or row["input_sha256"] != doc["source_sha256"] or row["pdf_sha256"] != doc["pdf_sha256"]
            or receipt.get("job_id") != job or doc["hancom"] != "2020" or not doc["input"].endswith(".hwpx")
            or receipt.get("backend") != "hwp-managed-direct-dll-host" or receipt.get("preprocess") is not None
            or receipt.get("status", "success") != "success" or type(receipt.get("pdf_page_count")) is not int
            or receipt["pdf_page_count"] != doc["pages"]):
        raise ValueError("Print receipt differs from the selected source, PDF or page count")
    verify_hwpx_job(receipt, job, "2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up")
    revision = doc["reference_revision"]
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    pdf = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    if layout_source(source, doc) != doc["compat"] or len(pdf) != doc["pdf_bytes"] or count_pdf_pages(pdf) != doc["pages"]:
        raise ValueError("Held source layout, PDF size or actual page count differs")


def verify_control_print_rows(doc, raw):
    """Match the chosen Hancom edition to one successful original-input HWPX job."""
    records = json.loads(raw)
    matches = [row for row in records if row["input"] == doc["input"] and row["engine"] == doc["hancom"]]
    if len(matches) != 1:
        raise ValueError("Expected a unique Print for the source and Hancom edition")
    row = matches[0]
    job = doc["print_job"]
    if (doc["hancom"] != "2024" or not doc["input"].endswith(".hwpx")
            or row["job_id"] != job or sum(item["job_id"] == job for item in records) != 1
            or row["status"] != "success" or row["backend"] != "hwp-managed-direct-dll-host"
            or row["input_sha256"] != doc["source_sha256"] or row["pdf"] != doc["pdf"]
            or row["pdf_sha256"] != doc["pdf_sha256"] or type(row["page_count"]) is not int
            or row["page_count"] != doc["pages"] or row.get("preprocess") is not None):
        raise ValueError("Archived control Print differs from the requested pair")
    verify_hwpx_job(row, job, "2024", "13.0.0.3901", "frame_print_to_pdf_ex_one_up")


def reviewed_job_record(doc, note, read):
    """Join a reviewed Print job and the two input digests linked in the same note."""
    from posixpath import relpath
    from indexed_print import checked_asset, legal_pair, relative

    source, pdf = legal_pair(doc)
    revision = doc["reference_revision"]
    paths = [relative(doc[key], {".json"}) for key in ("job_record", "file_record")]
    job_path, file_path = paths
    job = json.loads(checked_asset(read, revision, job_path, doc["job_record_sha256"]))
    files = json.loads(checked_asset(read, revision, file_path, doc["file_record_sha256"]))["input_sha256"]
    if files != {source: doc["source_sha256"], pdf: doc["pdf_sha256"]}:
        raise ValueError("Expected exactly the reviewed source and PDF digests")

    directory = PurePosixPath(doc["reference_evidence"]).parent
    links = [f"]({relpath(path, directory)})" for path in (pdf, job_path, file_path)]
    fields = [*links, f"job `{doc['print_job']}`", f"PDF SHA-256 `{files[pdf]}`"]
    lines = note.decode("utf-8").splitlines()
    bindings = [i for i, line in enumerate(lines) if all(field in line for field in fields)]
    if len(bindings) != 1 or not bindings[0] or f"`{source}`" not in lines[bindings[0] - 1]:
        raise ValueError("No unique review linking this input, PDF, digest record and Print job")

    return dict(input=source, pdf=pdf, input_sha256=files[source], pdf_sha256=files[pdf],
                job_id=doc["print_job"], status=job)


def verify_linked_terminal_pairs(doc, raw, read):
    """Check pinned held files against the terminal result on their archive row."""
    from indexed_print import TERMINAL_PAIRS, archive_rows, checked_asset, layout_source, print_fields

    if doc["reference_archive"] == "linked-print-committed-inputs-v1":
        archive = json.loads(raw)
        if not isinstance(archive, list) or any(not isinstance(row, dict) for row in archive):
            raise ValueError("Expected committed-input Print records")
        entries = [dict(row, terminal=row["actual_print_result"], outer_job=row["job_id"])
                   for row in archive]
    elif doc["reference_archive"] == "linked-print-coordinate-controls-v1":
        archive = json.loads(raw)
        inputs = [item for item in archive["inputs"] if item["input"] == doc["input"]
                  or item["sha256"] == doc["source_sha256"]]
        if (len(inputs) != 1 or inputs[0]["input"] != doc["input"] or inputs[0]["sha256"] != doc["source_sha256"]
                or sum(row["job_id"] == doc["print_job"] for row in archive["prints"]) != 1):
            raise ValueError("Expected one held coordinate control and one Print job")
        entries = [dict(row, input=inputs[0]["input"], terminal=row["result"], outer_job=row["job_id"])
                   for row in archive["prints"] if row["input_sha256"] == inputs[0]["sha256"]
                   and row["result"].get("engine") == doc["hancom"]]
    elif doc["reference_archive"] in {"linked-print-job-status-v1", "linked-print-reviewed-job-v1"}:
        if doc["reference_archive"] == "linked-print-reviewed-job-v1":
            record = reviewed_job_record(doc, raw, read)
        else:
            record = json.loads(raw)
        job = record["status"]
        if (job["job_id"] != record["job_id"] or job["terminal"] is not True
                or job["phase"] != "completed" or job["status"] != "succeeded"
                or job["error"] is not None or job["target"] != "pdf"):
            raise ValueError("Expected a completed PDF job for the archived source")
        entries = [dict(record, outer_job=job["job_id"], terminal=job["result"], status=job["status"],
                        engine=job["engine"], bytes=job["output_bytes"])]
    elif doc["reference_archive"] == "linked-print-conversion-v1":
        record = json.loads(raw)
        entries = [dict(record, input=record["source"], input_sha256=record["source_sha256"],
                        outer_job=record["job_id"], terminal=record["conversion"], page_count=record["pages"])]
    else:
        entries = archive_rows(raw, {"format": TERMINAL_PAIRS})
    matches = [row for row in entries
               if row["input"] == doc["input"] or row["outer_job"] == doc["print_job"]]
    if len(matches) != 1:
        raise ValueError("Expected one archived path and Print job")
    row = matches[0]
    if doc["reference_archive"] == "linked-print-committed-inputs-v1":
        if (row.get("input_matches_committed_blob") is not True or type(row.get("pageCount")) is not int
                or row["pageCount"] != doc["pages"] or row.get("output_filename") != PurePosixPath(doc["pdf"]).name):
            raise ValueError("Archived committed input, output filename or page count differs")
    fields = ("input", "pdf", "pdf_sha256")
    if (any(row[k] != doc[k] for k in fields) or row["input_sha256"] != doc["source_sha256"]
            or row["outer_job"] != doc["print_job"]):
        raise ValueError("Archived terminal Print pair differs from held inputs")
    engine, pages, size = print_fields(row, TERMINAL_PAIRS)
    if (engine, pages, size) != (doc["hancom"], doc["pages"], doc["pdf_bytes"]):
        raise ValueError("Archived terminal Print lane, pages or bytes differ")

    revision = doc["reference_revision"]
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    pdf = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    if layout_source(source, doc) != doc["compat"] or len(pdf) != size:
        raise ValueError("Held file layout or PDF byte count differs from the Print record")

    if doc["reference_archive"] == "linked-print-reviewed-job-v1":
        from indexed_print import count_pdf_pages
        if count_pdf_pages(pdf) != pages:
            raise ValueError("Reviewed Print PDF and terminal page count differ")


def verify_measured_case(doc, case, archive):
    """Recover the original render basename from both archived capture commands."""
    result = case["print"]
    pages = result.get("pdf_page_count")
    if (type(pages) is not int or pages != doc["pages"] or archive.get("compat") != doc["compat"]
            or ("engine_profile" in result and result["engine_profile"] != "2020")
            or ("backend" in result and result["backend"] != "hwp-managed-direct-dll-host")):
        raise ValueError("Archived Print page count or profile differs")
    runs = case["measurements"]
    if len(runs) != 2 or {r["backend"] for r in runs} != {"native", "wasm"}:
        raise ValueError("Expected one Native and one WASM capture")
    for run in runs:
        args = run["executed_command"]
        if (not isinstance(args, list) or any(not isinstance(arg, str) for arg in args)
                or args.count("--file-target") != 1 or args.count("--compat") != 1
                or type(run["pages"]) is not int or run["pages"] != pages):
            raise ValueError("Invalid archived capture scope")
        target = args[args.index("--file-target") + 1:][:3]
        compat = args[args.index("--compat") + 1:][:1]
        if (len(target) != 3 or target[0] != case["label"]
                or PurePosixPath(target[1]).name != doc["render_basename"]
                or not doc["render_basename"].endswith(".hwpx") or compat != [doc["compat"]]):
            raise ValueError("Archived capture identifies a different input or layout")


def verify_relative_cases(doc, archive):
    """Resolve bundle-relative Print records for unchanged Windows HWPX inputs."""
    from indexed_print import relative

    root = PurePosixPath(doc["reference_evidence"]).parent
    source = PurePosixPath(relative(doc["input"], {".hwpx"})).relative_to(root)
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"})).relative_to(root)
    cases = archive["cases"]
    matches = [row for row in cases if row["input"] == str(source) or row["job_id"] == doc["print_job"]]
    if len(matches) != 1:
        raise ValueError("Expected one archived source path and Print job")
    case = matches[0]
    if (case["input"] != str(source) or case["pdf"] != str(pdf) or case["job_id"] != doc["print_job"]
            or case["input_sha256"] != doc["source_sha256"] or case["pdf_sha256"] != doc["pdf_sha256"]
            or type(doc["pages"]) is not int or doc["pages"] < 1):
        raise ValueError("Archived Print files or job differ")
    result = case["print"]
    if (doc["hancom"] != "2020" or doc["compat"] != "2022" or result.get("preprocess") is not None
            or result.get("status", "success") != "success"):
        raise ValueError("Expected original-input Windows Hancom 2020 Print")
    verify_hwpx_job(result, case["job_id"], doc["hancom"], "11.0.0.9136", "hancom2020_pdf_driver_one_up")
    if doc.get("reference_archive") == "linked-print-measured-cases-v1":
        verify_measured_case(doc, case, archive)
    elif (type(case["pages"]) is not int or case["pages"] != doc["pages"]
          or result.get("engine_profile") != "2020" or result.get("backend") != "hwp-managed-direct-dll-host"):
        raise ValueError("Archived Print page count or driver differs")


def verify_exam_print_section(doc, raw):
    """Tie both linked files to the same original-input Print job and page count."""
    import posixpath
    from indexed_print import JOB, relative

    text = raw.decode("utf-8")
    table, separator, notes = text.partition("## 개별 입력과 Print 출처\n")
    attestation = "사용자가 지정한 HWP 11개·HWPX 5개를 변경하지 않고 개별 MCP Print로 출력했다."
    key, job, pages = doc["id"], doc["print_job"], doc["pages"]
    if (not separator or attestation not in table.splitlines()
            or not re.fullmatch(r"exam-\d{2}", key) or not JOB.fullmatch(job)
            or doc["hancom"] != "2020" or doc["compat"] != "2022" or type(pages) is not int or pages < 1):
        raise ValueError("Invalid original-input exam Print conditions")

    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = PurePosixPath(relative(doc["input"], {".hwp", ".hwpx"}, ("samples",)))
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    source_link = posixpath.relpath(source, folder)
    prefix = f"| {key} | [`{source.name}`]({source_link}) | [{pdf.name}]({pdf.name}) | {pages} |"
    links = [line for line in table.splitlines() if line.startswith(f"| {key} |")]
    if pdf.parent != folder or len(links) != 1 or not links[0].startswith(prefix):
        raise ValueError("Print file links or page count differ")

    sections = [block for block in notes.split("### ") if block.startswith(key + " — ")]
    job_prefix = f"- MCP job: `{job}`"
    expected = [
        f"{key} — {source.name}",
        f"- 원본: `{source}`; SHA-256 `{doc['source_sha256']}`.",
        f"- Print PDF SHA-256: `{doc['pdf_sha256']}`.",
        f"{job_prefix}; engine `2020`, 한컴 `11.0.0.9136`.",
        f"- `pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`, {pages}쪽.",
    ]
    if len(sections) != 1 or notes.count(job_prefix) != 1:
        raise ValueError("Expected a unique exam Print section and job")
    lines = [line for line in sections[0].splitlines() if line]
    if len(lines) != 6 or lines[:5] != expected:
        raise ValueError("Print hashes or job conditions differ")
    metadata = re.fullmatch(
        r"- 원본 저장 메타데이터: `hancom-office-(2010|2020|2022)` / `(\d+)\.\d+\.\d+\.\d+`\.", lines[5]
    )
    build_major = {"2010": "8", "2020": "11", "2022": "12"}
    if not metadata or metadata[2] != build_major[metadata[1]]:
        raise ValueError("File hashes, Print result or source metadata differ")


def verify_attested_conversion(doc, raw, read):
    """Match legacy conversion metadata to the archive author's original-input Print note."""
    from indexed_print import JOB, checked_asset, relative

    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = relative(doc["input"], {".hwp"})
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    if (pdf.parent != folder or doc["print_note"] != str(folder / "README.md")
            or doc["hancom"] != "2020" or not JOB.fullmatch(doc["print_job"])):
        raise ValueError("Invalid archived Print paths or engine")
    archive = json.loads(raw)
    matches = [row for row in archive if row["input"] == source or row["conversion"]["job_id"] == doc["print_job"]]
    if len(matches) != 1:
        raise ValueError("Expected one archived Print for the source and job")
    row = matches[0]
    if ((row["input"], row["input_sha256"], row["pdf"], row["pdf_sha256"])
            != (source, doc["source_sha256"], pdf.name, doc["pdf_sha256"])):
        raise ValueError("Print file identities differ")
    pages = doc["pages"]
    job = row["conversion"]
    # This older producer records input handling in the accompanying note.
    expected = dict(job_id=doc["print_job"], status="success", engine="2020", engine_profile="2020",
                    hancom_version="11.0.0.9136", backend="hwp-managed-direct-dll-host", input_format="hwp",
                    pdf_page_count=pages, logical_page_count=None, pdf_print_method=0,
                    pdf_output_mode="hancom2020_pdf_driver_one_up")
    if (type(pages) is not int or pages < 1 or type(job.get("pdf_page_count")) is not int
            or type(job.get("pdf_print_method")) is not int or job != expected):
        raise ValueError("Unexpected archived Print contract")
    rev = doc["reference_revision"]
    if type(row["bytes"]) is not int or row["bytes"] != len(checked_asset(read, rev, str(pdf), doc["pdf_sha256"])):
        raise ValueError("Archived Print size differs from held PDF")
    note = checked_asset(read, rev, doc["print_note"], doc["print_note_sha256"]).decode()
    required = ("현재 원본을 바꾸지 않고 MCP client0.9.0의 실제 한컴2020 engine에서 출력했다.",
                "두 job의 succeeded와 다운로드 exit0을 확인했다.", "[출처 원장](provenance.json)",
                f"]({pdf.name}): 입력은\n  `{source}`")
    if PurePosixPath(doc["reference_evidence"]).name != "provenance.json" or any(note.count(f) != 1 for f in required):
        raise ValueError("Missing original-input Print attestation for this pair")


def verify_caption_print(doc, raw):
    """Read the per-input Print and preprocessing tables for the authored caption fixtures."""
    import posixpath
    from indexed_print import JOB, relative

    source = PurePosixPath(relative(doc["input"], {".hwpx"}))
    folder = PurePosixPath(doc["reference_evidence"]).parent
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    job = doc["print_job"]
    note = raw.decode()
    contract = ("독립 기준은 Hancom2020 11.0.0.9136 / managed direct DLL host / 32bit,\n"
                "Print method0 / hancom2020_pdf_driver_one_up이다. 입력 전처리는\n"
                "HWPX는none, HWP는scripts_disabled이며")
    table, heading, modes = note.partition("\n## 실제 전처리 모드\n")
    if (source.parent != folder or contract not in table or not heading
            or doc["hancom"] != "2020" or type(doc["pages"]) is not int or doc["pages"] != 1
            or "모두1쪽이다." not in table or not JOB.fullmatch(job)):
        raise ValueError("Missing caption Print contract for the held HWPX")
    key = f"- `{source.stem}-hwpx`: "
    if [line for line in modes.splitlines() if line.startswith(key)] != [key + "`none`"]:
        raise ValueError("Caption Print must attest unchanged input for this HWPX")
    name = f"`{source.name}`"
    link = f"[{pdf.name}]({posixpath.relpath(str(pdf), str(folder))})"
    expected = [name, f"`{doc['source_sha256']}`", link, f"`{doc['pdf_sha256']}`", f"`{job}`"]
    rows = [[v.strip() for v in line.strip("|").split("|")] for line in table.splitlines()
            if line.startswith("| `")]
    if [r for r in rows if r[0] == name or r[-1] == expected[-1]] != [expected]:
        raise ValueError("Caption Print row differs from the requested path, hashes or job")


def verify_inline_host_print(doc, raw):
    """Bind the Print job and both file hashes for the Arial inline editing controls."""
    from indexed_print import JOB, relative

    heading = "\n## 편집 입력과 독립 기준\n"
    note = raw.decode()
    if note.count(heading) != 1:
        raise ValueError("Expected the inline edit Print evidence section")
    section = note.split(heading)[1].split("\n## ", 1)[0]
    conditions = ("MCP 성공 결과의 engine/profile은 2020, 한컴 버전은 `11.0.0.9136`, `input_preprocess=none`,\n"
                  "`pdf_print_method=0`, `pdf_output_mode=hancom2020_pdf_driver_one_up`이다. 모두 1쪽이다.")
    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = PurePosixPath(relative(doc["input"], {".hwpx"}))
    pdf = source.with_name(source.stem + "-2020.pdf")
    job = doc["print_job"]
    if (conditions not in section or source.parent != folder / "inline-host-2020" or str(pdf) != doc["pdf"]
            or doc["hancom"] != "2020" or type(doc["pages"]) is not int or doc["pages"] != 1
            or not isinstance(job, str) or not JOB.fullmatch(job)):
        raise ValueError("Unexpected inline edit Print conditions or paths")
    rows = [[cell.strip() for cell in line.strip("|").split("|")]
            for line in section.splitlines() if line.startswith("| ")]
    jobs = [r for r in rows if len(r) == 4 and (r[0] == source.stem or r[3] == job)]
    if len(jobs) != 1 or jobs[0][0] != source.stem or jobs[0][3] != job:
        raise ValueError("Expected the unique Print job for this inline edit case")
    for path, sha in ((source, doc["source_sha256"]), (pdf, doc["pdf_sha256"])):
        name = str(path.relative_to(folder))
        if [r for r in rows if r[0] == name] != [[name, f"`{sha}`"]]:
            raise ValueError("Inline edit file digest differs from the archived table")


def verify_cover_record(doc, raw, read):
    """Join the cover source and PDF hashes to the archived Hancom Print jobs."""
    from indexed_print import checked_asset

    source, pdf = (PurePosixPath(doc[key]) for key in ("input", "pdf"))
    inputs = json.loads(raw)["inputs"]
    if (source.parent != PurePosixPath("tests/fixtures/issue8957")
            or pdf != PurePosixPath("pdf/issue8957") / (source.stem + "-2024.pdf")
            or inputs.get(str(source)) != doc["source_sha256"] or inputs.get(str(pdf)) != doc["pdf_sha256"]
            or doc["hancom"] != "2024"):
        raise ValueError("Cover source and PDF must match the archived pair")

    revision = doc["reference_revision"]
    folder = PurePosixPath(doc["reference_evidence"]).parent
    note = checked_asset(read, revision, str(folder / "README.md"), doc["print_note_sha256"]).decode()
    section = note.partition("\n## 입력과 독립 기준\n")[2].split("\n## ", 1)[0]
    if ("한글 2024 `13.0.0.3901`의 독립 Print" not in note
            or "기준 PDF는 `pdf/issue8957/cover-{linked,regular,mixed-images}-2024.pdf`다." not in section):
        raise ValueError("Missing cover Print reference paths or version")
    job = doc["print_job"]
    if source.stem == "cover-mixed-images":
        conditions = (f"혼재본의 Print job은\n  `{job}`, method 0, "
                      "`frame_print_to_pdf_ex_one_up`, preprocess none이다.")
        if section.count(conditions) != 1:
            raise ValueError("Mixed cover Print job or conditions differ")
        return

    if source.stem not in {"cover-linked", "cover-regular"}:
        raise ValueError("Unknown cover Print input")
    stage = checked_asset(read, revision, doc["print_job_note"], doc["print_job_note_sha256"]).decode()
    recorded = stage.partition("\n### 독립 대조 입력과 Print 출처\n")[2].split("\n### ", 1)[0]
    conditions = ("한컴 제품은 `13.0.0.3901`, 실행은 `pdf_print_method=0`,\n"
                  "`pdf_output_mode=frame_print_to_pdf_ex_one_up`, 전처리 `none`이다. 각각 1쪽이다.")
    fields = [line.split("|") for line in recorded.splitlines() if line.startswith("| ")]
    matches = [(row[2].strip(), row[3].strip()) for row in fields if len(row) == 5
               and (row[2].strip() == f"`{doc['source_sha256']}`" or row[3].strip() == f"`{job}`")]
    if conditions not in recorded or matches != [(f"`{doc['source_sha256']}`", f"`{job}`")]:
        raise ValueError("Expected a unique one-up Print job for the exact cover source")


def verify_text_control(doc, raw, read):
    """Verify a held one-page text control and the archive identifying its Print job."""
    import posixpath
    from indexed_print import JOB, checked_asset, count_pdf_pages, layout_source, relative

    revision = doc["reference_revision"]
    source = PurePosixPath(relative(doc["input"], {".hwpx"}))
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    src_bytes = checked_asset(read, revision, str(source), doc["source_sha256"])
    pdf_bytes = checked_asset(read, revision, str(pdf), doc["pdf_sha256"])
    job = doc["print_job"]
    if (not isinstance(job, str) or not JOB.fullmatch(job) or layout_source(src_bytes, doc) != doc["compat"]
            or type(doc["pages"]) is not int or doc["pages"] != count_pdf_pages(pdf_bytes)
            or doc["pages"] != 1 or len(pdf_bytes) != doc["pdf_bytes"]):
        raise ValueError("Text control file, saved layout or Print page count differs")
    if doc["reference_archive"] == "linked-print-covers-v1":
        return verify_cover_record(doc, raw, read)
    base = PurePosixPath(doc["reference_evidence"]).parent
    if doc["reference_archive"] == "linked-print-tracking-v1":
        record = json.loads(raw)
        note = checked_asset(read, revision, str(base / "README.md"), doc["print_note_sha256"]).decode()
        conditions = {"version": "13.0.0.3901", "job": job, "inputPreprocess": "none",
                      "pdfPrintMethod": 0, "pdfOutputMode": "frame_print_to_pdf_ex_one_up"}
        if (record["hancom"] != conditions or type(record["hancom"]["pdfPrintMethod"]) is not int
                or doc["hancom"] != "2024" or record["inputs"].get(source.name) != doc["source_sha256"]
                or record["inputs"].get(pdf.name) != doc["pdf_sha256"]
                or f"- 입력: `{source}`." not in note.splitlines()
                or f"- 기준: `{pdf}`, 한글 2024 `13.0.0.3901`의 실제 Print 출력." not in note.splitlines()):
            raise ValueError("Tracking control job or held input/PDF differs")
        return

    note = raw.decode()
    def file_record(label, path, data, sha):
        link = posixpath.relpath(str(path), str(base))
        return f"- {label}: [`{path.name}`]({link}), {len(data):,} bytes,\n  SHA-256 `{sha}`."

    first = file_record("입력", source, src_bytes, doc["source_sha256"])
    second = file_record("독립 기준", pdf, pdf_bytes, doc["pdf_sha256"])
    attestation = (f"{second}\n  job `{job}`, Hancom `11.0.0.9136`, 전처리 없음,\n"
                   "  `pdf_print_method=0` / `hancom2020_pdf_driver_one_up`, 전체 1쪽이다.")
    section = note.partition(first)[2].split("\n##", 1)[0].split("\n- 입력:", 1)[0]
    if (doc["hancom"] != "2020" or note.count(first) != 1 or section.count(attestation) != 1 or note.count(job) != 1):
        raise ValueError("Expected the original IME input and its one-up Print job in the same section")


def verify_original_print_note(doc, raw, read):
    """Check the archived original, its Print PDF and the single job attestation together."""
    from indexed_print import JOB, checked_asset, count_pdf_pages, layout_source, relative

    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc["print_job"]
    pages = doc["pages"]
    if (doc["hancom"] != "2020" or not isinstance(job, str) or not JOB.fullmatch(job)
            or type(pages) is not int or pages < 1):
        raise ValueError("Invalid original Print job, engine or page count")
    source_record = f"- 원본: `{source}`, SHA256 `{doc['source_sha256']}`. 고정 upstream base "
    pdf_record = f"- 기준: `{pdf}`, SHA256 `{doc['pdf_sha256']}`,{pages}쪽."
    print_record = (f"- 실제 출력: Hancom2020 `11.0.0.9136`, managed direct DLL, PrintMethod0, "
                    f"한 쪽씩 인쇄, 원본 용지/방향 유지, 전처리 없음. job `{job}`.")
    lines = [line for line in raw.decode().splitlines() if line.startswith(("- 원본:", "- 기준:", "- 실제 출력:"))]
    if (len(lines) != 3 or not re.fullmatch(re.escape(source_record) + r"`[0-9a-f]{40}`에도 같은 바이트다\.", lines[0])
            or lines[1:] != [pdf_record, print_record]):
        raise ValueError("Original Print note does not identify one matching pair and Print job")
    revision = doc["reference_revision"]
    if (layout_source(checked_asset(read, revision, source, doc["source_sha256"]), doc) != doc["compat"]
            or count_pdf_pages(checked_asset(read, revision, pdf, doc["pdf_sha256"])) != pages):
        raise ValueError("Original layout or independent Print page count differs")


def verify_adjacent_print_note(doc, raw, read):
    """Check a Print operator's single-pair record stored beside the PDF."""
    from indexed_print import JOB, checked_asset, count_pdf_pages, layout_source, relative

    source = relative(doc["input"], {".hwp", ".hwpx"})
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    job = doc["print_job"]
    if (doc["reference_evidence"] != str(pdf.parent / "README.md")
            or doc["hancom"] != "2020" or not isinstance(job, str) or not JOB.fullmatch(job)):
        raise ValueError("Unexpected Print record location, product or job")
    revision = doc["reference_revision"]
    source_bytes = checked_asset(read, revision, source, doc["source_sha256"])
    pdf_bytes = checked_asset(read, revision, str(pdf), doc["pdf_sha256"])
    pages = count_pdf_pages(pdf_bytes)
    if (type(doc["pages"]) is not int or pages < 1 or pages != doc["pages"]
            or layout_source(source_bytes, doc) != doc["compat"]):
        raise ValueError("Print note page count or source layout mismatch")

    fields = [
        f"- 입력: `{source}`",
        f"- 입력 SHA-256: `{doc['source_sha256']}`",
        f"- 기준: `{pdf.name}`",
        f"- PDF SHA-256: `{doc['pdf_sha256']}`",
        f"- 크기·쪽수: {len(pdf_bytes):,}바이트, {pages}쪽",
        r"- 출력: \d{4}-\d{2}-\d{2}, Hancom 2020 `11\.0\.0\.9136`, MCP `engine=2020`,",
        "  `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`",
        f"- 작업 ID: `{job}`",
    ]
    note = raw.decode().splitlines()
    record = [line for line in note if line.startswith(("- ", "  "))]
    if (len(record) != len(fields) or record[:5] != fields[:5] or not re.fullmatch(fields[5], record[5])
            or record[6:] != fields[6:]
            or "원본 내용을 수정하지 않고 Print로 출력했다. HWPX로 변환한 저장본의 출력이 아니다." not in note):
        raise ValueError("Missing matching unchanged-original Print attestation")


def verify_single_print_result(doc, raw, read):
    """Read a saved job result whose paths, digests, engine and job ID are in its parent record."""
    from indexed_print import checked_asset, count_pdf_pages, layout_source, legal_pair, print_fields

    record = json.loads(raw)
    source, pdf = legal_pair(record)
    result = record["result"]
    if (source != doc["input"] or pdf != doc["pdf"] or record["input_sha256"] != doc["source_sha256"]
            or record["pdf_sha256"] != doc["pdf_sha256"] or record["job_id"] != doc["print_job"]
            or record["engine"] != doc["hancom"] or result.get("format") != "pdf"
            or result.get("input_format") != PurePosixPath(source).suffix[1:]
            or set(result) != {"format", "input_format", "bytes", "pdf_page_count", "backend", "hancom_version",
                               "input_preprocess", "pdf_print_method", "pdf_output_mode"}
            or record.get("status", "succeeded") not in {"succeeded", "downloaded", "success"}
            or "transport_alias" in record or record.get("input_preprocess", "none") != "none"):
        raise ValueError("Single Print result differs from the original pair or job")
    product, pages, size = print_fields(dict(result, engine=record["engine"], job_id=record["job_id"],
                                              pages=result["pdf_page_count"]), "mcp-print-references-v1")
    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, record["input_sha256"])
    reference = checked_asset(read, revision, pdf, record["pdf_sha256"])
    if (product != doc["hancom"] or layout_source(original, doc) != doc["compat"] or size != len(reference)
            or type(doc["pages"]) is not int or pages != doc["pages"] or count_pdf_pages(reference) != pages):
        raise ValueError("Source layout, downloaded PDF size or page scope differs from the Print result")


def verify_source_contract(doc, archive):
    """Join the preserved source/PDF row to its independent Print record."""
    path = doc["input"]
    records = archive["records"]
    matches = [row for row in records if row["input"] == path]
    if len(matches) != 1:
        raise ValueError("Expected one archived source path")
    pair = matches[0]
    key = pair["key"]
    if (not key or sum(row["key"] == key for row in records) != 1
            or not path.endswith(".hwpx")
            or (pair["input_sha256"], pair["pdf"], pair["pdf_sha256"]) !=
            (doc["source_sha256"], doc["pdf"], doc["pdf_sha256"])):
        raise ValueError("Archived source contract identifies different input files")
    job_id = doc["print_job"]
    jobs = [row for row in archive["source_contract_print_provenance"]
            if row["key"] == key or row["job_id"] == job_id]
    if len(jobs) != 1:
        raise ValueError("Expected one independent Print job for the source contract")
    job = jobs[0]
    if (job["job_id"], job["key"], job["input_sha256"], job["pdf_sha256"]) != (
            job_id, key, pair["input_sha256"], pair["pdf_sha256"]):
        raise ValueError("Archived Print job or file hashes differ")
    result = job["print"]
    pages = doc["pages"]
    if (doc["hancom"] != "2020" or result.get("engine_profile") != "2020"
            or result.get("format") != "pdf" or result.get("input_format") != "hwpx"
            or result.get("backend") != "hwp-managed-direct-dll-host"
            or result.get("preprocess") is not None or result.get("status", "success") != "success"
            or type(pages) is not int or pages < 1 or type(result.get("pdf_page_count")) is not int
            or type(pair["whole_pages"]) is not int or result["pdf_page_count"] != pages
            or pair["whole_pages"] != pages):
        raise ValueError("Archived Print profile, format or page count differs")
    verify_hwpx_job(result, job_id, "2020", "11.0.0.9136", "hancom2020_pdf_driver_one_up")

    # The saved fixture can have a different basename from the historical captures.
    captures = pair["captures"]
    name = doc["render_basename"]
    if len(captures) != 2 or {capture["backend"] for capture in captures} != {"native", "wasm"}:
        raise ValueError("Expected both historical capture identities")
    for capture in captures:
        evidence = capture["provenance"]
        if (PurePosixPath(evidence["hwp"]["path"]).name != name
                or evidence["hwp"]["sha256"] != pair["input_sha256"]
                or evidence["pdf"]["sha256"] != pair["pdf_sha256"]
                or evidence["comparison_profile"] != "print"
                or evidence["layout_generation"] != doc["compat"]):
            raise ValueError("Historical Print capture does not identify the saved input and PDF")


def verify_reviewed_pair(doc, raw, read):
    """Bind a review's explicit Print attestation, held files and independent corroboration."""
    import posixpath
    import pypdfium2
    from indexed_print import checked_asset, layout_source, relative

    source = relative(doc["input"], {".hwpx"})
    reference = relative(doc["pdf"], {".pdf"})
    note_dir = str(PurePosixPath(doc["reference_evidence"]).parent)
    pdf_link = posixpath.relpath(reference, note_dir)
    pages, build = doc["pages"], doc["hancom_version"]
    expected = [
        f"- 입력: `{source}`",
        f"- 입력 SHA-256: `{doc['source_sha256']}`",
        f"- 기준: [한컴 2020 Print PDF]({pdf_link}), {pages}쪽",
        f"- PDF SHA-256: `{doc['pdf_sha256']}`",
        f"- 실제 제품: {build}, PrintMethod 0, `{doc['print_mode']}`",
    ]
    indicators = ("- 입력:", "- 입력 SHA-256:", "- 기준:", "- PDF SHA-256:", "- 실제 제품:")
    attestation = [line for line in raw.decode().splitlines() if line.startswith(indicators)]
    if (doc["hancom"] != "2020" or doc["print_mode"] != "hancom2020_pdf_driver_one_up"
            or doc["input_preprocess"] != "not recorded" or "job_id" in doc or "print_job" in doc
            or type(pages) is not int or pages < 1 or attestation != expected):
        raise ValueError("Review does not identify the original input and independent one-up Print")

    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf_data = checked_asset(read, revision, reference, doc["pdf_sha256"])
    if layout_source(original, doc) != doc["compat"]:
        raise ValueError("Held document layout generation differs")
    with pypdfium2.PdfDocument(pdf_data) as pdf:
        if (len(pdf) != pages or pdf.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or pdf.get_metadata_value("Creator") not in {"Hwp 2020 0.0.0.0", f"Hwp 2020 {build}"}):
            raise ValueError("Held PDF product or page count differs")

    evidence = json.loads(checked_asset(read, revision, doc["measurement_evidence"],
                                        doc["measurement_evidence_sha256"]))
    # Corroborate the held pair and page count without importing the historical scores.
    captures = [r for r in evidence["runs"] if r["phase"] == "candidate"
                and r["input"]["path"].endswith("/" + source)
                and r["pdf"]["path"].endswith("/" + reference)]
    if (len(captures) != 2 or {r["backend"] for r in captures} != {"native", "wasm"}
            or any((r["input"]["sha256"], r["pdf"]["sha256"], r["layout_generation"], r["counts"],
                    r["run_state"], r["missing_pages"]) !=
                   (doc["source_sha256"], doc["pdf_sha256"], doc["compat"],
                    {"rhwp": pages, "pdf": pages}, "complete", []) for r in captures)):
        raise ValueError("Independent review does not corroborate this original and Print PDF")


def verify_indexed_review_print(doc, raw, read):
    """Match an archived Print job table with the operator's reviewed original and Print copies."""
    import pypdfium2
    from indexed_print import JOB, checked_asset, layout_source, relative

    source = relative(doc["input"], {".hwp", ".hwpx"})
    pdf_path = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    index = PurePosixPath(doc["reference_evidence"])
    job, pages = doc["print_job"], doc["pages"]
    mode = "hancom2020_pdf_driver_one_up"
    if (pdf_path.parent != index.parent or not JOB.fullmatch(job) or type(pages) is not int or pages < 1
            or doc["hancom"] != "2020" or doc["print_mode"] != mode
            or doc["input_preprocess"] != "not recorded"):
        raise ValueError("Unexpected archived Print identity or output conditions")

    entries = [row for row in rows(raw) if source == row["input"] or job == row["job_id"]]
    expected = {"input": source, "input_sha256": doc["source_sha256"], "input_integrity": "matched",
                "pdf": pdf_path.name, "pdf_sha256": doc["pdf_sha256"], "pages": str(pages),
                "bytes": str(doc["pdf_bytes"]), "engine": doc["hancom"], "job_id": job,
                "job_status": "succeeded", "print_method": "0"}
    if len(entries) != 1 or any(entries[0].get(key) != value for key, value in expected.items()):
        raise ValueError("The archived Print table does not uniquely identify this original and output")
    entry = entries[0]
    rev = doc["reference_revision"]
    note = PurePosixPath(relative(doc["print_note"], {".md"}))
    attestation = checked_asset(read, rev, str(note), doc["print_note_sha256"]).decode()
    recipe = (f"같은 원본에서 실제 한컴2020 runtime{doc['hancom_version']}/PrintMethod0/{mode}, "
              f"job `{job}` success로 생성한{pages}쪽 PDF다.")
    if attestation.count(recipe) != 1:
        raise ValueError("The review does not corroborate the exact Hancom build and Print job")
    copies = re.findall(
        r"^\| \[([^/\]\n]+)\]\(\1\) \| `([^`]+)` \| `([a-f0-9]{64})` \|$",
        attestation, re.MULTILINE,
    )
    assets = ((source, doc["source_sha256"]), (str(pdf_path), doc["pdf_sha256"]))
    for path, checksum in assets:
        filenames = [filename for filename, original, digest in copies if original == path and digest == checksum]
        if len(filenames) != 1:
            raise ValueError("The review does not link a unique preserved copy to the original path")
        checked_asset(read, rev, str(note.parent / filenames[0]), checksum)

    original = checked_asset(read, rev, source, doc["source_sha256"])
    reference = checked_asset(read, rev, str(pdf_path), doc["pdf_sha256"])
    if layout_source(original, doc) != doc["compat"] or len(reference) != doc["pdf_bytes"]:
        raise ValueError("Archived source generation or PDF size differs")
    with pypdfium2.PdfDocument(reference) as pdf:
        if (len(pdf) != pages or pdf.get_metadata_value("Creator") != entry["creator"]
                or pdf.get_metadata_value("Producer") != entry["producer"]
                or entry["producer"] != "Hancom PDF 1.3.0.550"):
            raise ValueError("Archived PDF page count or product differs")


def verify_case_job_print(doc, archive, read):
    """Verify a paired case from the retained oracle header and its reviewed job table."""
    import pypdfium2
    from indexed_print import JOB, checked_asset, layout_source, relative

    source = PurePosixPath(relative(doc["input"], {".hwpx"}))
    reference = relative(doc["pdf"], {".pdf"})
    job = doc["print_job"]
    pages = doc["pages"]
    oracle = archive["oracle"]
    conditions = {"engine": "2020", "hancom_version": "11.0.0.9136",
                  "input_preprocessing": "none", "output_mode": "hancom2020_pdf_driver_one_up"}
    recorded = {"engine": doc["hancom"], "hancom_version": doc["hancom_version"],
                "input_preprocessing": doc["input_preprocess"], "output_mode": doc["print_mode"]}
    if (recorded != conditions or any(oracle.get(k) != v for k, v in conditions.items())
            or oracle.get("input_and_pdf_server_client_local_hashes_verified") is not True
            or not JOB.fullmatch(job) or type(pages) is not int or pages < 1):
        raise ValueError("The archived oracle does not identify the original one-up Print conditions")
    cases = [r for r in archive["cases"] if r["input"] == str(source) or r["mcp_job"] == job]
    if len(cases) != 1:
        raise ValueError("Expected one archived original and Print job")
    case = cases[0]
    expected = {"input": str(source), "pdf": reference, "mcp_job": job, "input_sha256": doc["source_sha256"],
                "pdf_sha256": doc["pdf_sha256"]}
    validation = case["semantic_validation"]
    if (any(case[k] != v for k, v in expected.items()) or validation["input"] != source.name
            or type(validation["hancom_pdf_pages"]) is not int or validation["hancom_pdf_pages"] != pages):
        raise ValueError("Archived source, Print job, or page count differs")

    revision = doc["reference_revision"]
    note = PurePosixPath(relative(doc["print_note"], {".md"}))
    readme = checked_asset(read, revision, str(note), doc["print_note_sha256"]).decode()
    job_rows = [line for line in readme.splitlines() if line.startswith("| ") and f"`{job}`" in line]
    expected_start = f"| [{source.name}]({source.name}) | "
    if note.parent != source.parent or len(job_rows) != 1 or not job_rows[0].startswith(expected_start):
        raise ValueError("The review does not tie this Print job to the held original")

    original = checked_asset(read, revision, str(source), doc["source_sha256"])
    pdf_bytes = checked_asset(read, revision, reference, doc["pdf_sha256"])
    if (case["input_bytes"] != len(original) or case["pdf_bytes"] != len(pdf_bytes)
            or layout_source(original, doc) != doc["compat"]):
        raise ValueError("Archived input, layout generation, or Print byte length differs")
    with pypdfium2.PdfDocument(pdf_bytes) as pdf:
        if (len(pdf) != pages or pdf.get_metadata_value("Creator") != doc["pdf_creator"]
                or pdf.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"):
            raise ValueError("Archived PDF page count or product metadata differs")


def verify_roundtrip_print(doc, raw, read):
    """Verify an archived HWPX save against its separately printed reference."""
    import pypdfium2
    from indexed_print import checked_asset, layout_source, relative

    revision = doc["reference_revision"]
    source_path = relative(doc["input"], {".hwpx"})
    pdf_path = relative(doc["pdf"], {".pdf"})
    evidence_path = PurePosixPath(relative(doc["reference_evidence"], {".json"}))
    index_path = str(evidence_path.with_name("roundtrip-inputs.json"))
    pair_index = json.loads(checked_asset(read, revision, index_path, doc["roundtrip_inputs_sha256"]))
    job = doc["print_job"]
    pairs = [entry for entry in pair_index["inputs"] if entry["input"] == source_path or entry.get("jobId") == job]
    expected_pair = {"input": source_path, "inputSha256": doc["source_sha256"], "pdf": pdf_path,
                     "pdfSha256": doc["pdf_sha256"], "engine": "2020", "jobId": job}
    if len(pairs) != 1 or any(pairs[0].get(k) != v for k, v in expected_pair.items()):
        raise ValueError("Roundtrip input index does not identify this original and Print job")

    pages = doc["pages"]
    mode = "hancom2020_pdf_driver_one_up"
    build = "11.0.0.9136"
    if ((doc["hancom"], doc["hancom_version"], doc["print_mode"], doc["input_preprocess"])
            != ("2020", build, mode, "none") or type(pages) is not int or pages < 1):
        raise ValueError("Unexpected archived roundtrip Print conditions")
    source = checked_asset(read, revision, source_path, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("Roundtrip source layout differs")

    runs = [row for row in json.loads(raw)["runs"]
            if row["inputSha256"] == doc["source_sha256"] or row.get("jobId") == job]
    if len(runs) != 2 or {row["backend"] for row in runs} != {"native", "wasm"}:
        raise ValueError("Expected both archived backend records for the roundtrip Print")
    expected_run = {"jobId": job, "inputSha256": doc["source_sha256"], "pdfSha256": doc["pdf_sha256"],
                    "extension": "hwpx", "exit": 0, "pages": pages}
    expected_job = {"job_id": job, "input_format": "hwpx", "format": "pdf", "pdf_page_count": pages,
                    "bytes": len(pdf), "status": "success", "backend": "hwp-managed-direct-dll-host"}
    for row in runs:
        job_record = row["hancom"]
        verify_hwpx_job(job_record, job, "2020", build, mode)
        if any(row.get(k) != v for k, v in expected_run.items()) or any(job_record.get(k) != v for k, v in expected_job.items()):
            raise ValueError("Roundtrip receipt identifies different input bytes, PDF bytes or pages")
    with pypdfium2.PdfDocument(pdf) as document:
        if len(document) != pages or document.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550":
            raise ValueError("Roundtrip Print PDF page count or producer differs")


def verify_linked_print(doc, raw, read):
    if doc["reference_archive"] == "linked-print-roundtrip-saves-v1":
        return verify_roundtrip_print(doc, raw, read)
    if doc["reference_archive"] == "linked-print-case-job-v1":
        return verify_case_job_print(doc, json.loads(raw), read)
    if doc["reference_archive"] == "linked-print-index-review-v1":
        return verify_indexed_review_print(doc, raw, read)
    if doc["reference_archive"] == "linked-print-reviewed-pair-v1":
        return verify_reviewed_pair(doc, raw, read)
    if doc["reference_archive"] == "linked-print-source-contract-v1":
        return verify_source_contract(doc, json.loads(raw))
    if doc["reference_archive"] == "linked-print-single-result-v1":
        return verify_single_print_result(doc, raw, read)
    if doc["reference_archive"] == "linked-print-adjacent-note-v1":
        return verify_adjacent_print_note(doc, raw, read)
    if doc["reference_archive"] == "linked-print-original-note-v1":
        return verify_original_print_note(doc, raw, read)
    if doc["reference_archive"] in {"linked-print-tracking-v1", "linked-print-ime-note-v1", "linked-print-covers-v1"}:
        return verify_text_control(doc, raw, read)
    if doc["reference_archive"] == "linked-print-inline-host-v1":
        return verify_inline_host_print(doc, raw)
    if doc["reference_archive"] == "linked-print-caption-table-v1":
        return verify_caption_print(doc, raw)
    if doc["reference_archive"] == "linked-print-attested-conversion-v1":
        return verify_attested_conversion(doc, raw, read)
    if doc["reference_archive"] == "linked-print-exam-sections-v1":
        return verify_exam_print_section(doc, raw)
    if doc["reference_archive"] in {"linked-print-relative-cases-v1", "linked-print-measured-cases-v1"}:
        return verify_relative_cases(doc, json.loads(raw))
    if doc["reference_archive"] == "linked-print-row-receipts-v1":
        return verify_row_receipt(doc, raw, read)
    if doc["reference_archive"] == "linked-print-control-prints-v1":
        return verify_control_print_rows(doc, raw)
    if doc["reference_archive"] in {"linked-print-terminal-pairs-v1", "linked-print-committed-inputs-v1",
                                    "linked-print-conversion-v1", "linked-print-coordinate-controls-v1",
                                    "linked-print-job-status-v1", "linked-print-reviewed-job-v1"}:
        return verify_linked_terminal_pairs(doc, raw, read)
    if doc["reference_archive"] == "linked-print-control-results-v1":
        return verify_control_print(doc, raw)
    if doc["reference_archive"] in {"linked-print-rows-hwpx-v1", "linked-print-keyed-hwpx-v1"}:
        return verify_linked_hwpx(doc, json.loads(raw))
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


def verify_terminal_case(doc, raw):
    """Match a source and its PDF to the same successful Print job in a case archive."""
    import json
    from indexed_print import JOB

    cases = json.loads(raw)["cases"]
    matches = [case for case in cases if case.get("input") == doc["input"]]
    if len(matches) != 1:
        raise ValueError("Expected one Print case for the source path")
    case = matches[0]
    job = case.get("print_source") or {}
    job_id = doc["job_id"]
    if (not JOB.fullmatch(job_id) or job.get("job_id") != job_id
            or sum((row.get("print_source") or {}).get("job_id") == job_id for row in cases) != 1):
        raise ValueError("Missing or ambiguous Print job")
    if (case.get("input_sha256") != doc["source_sha256"] or case.get("pdf") != doc["pdf"]
            or case.get("pdf_sha256") != doc["pdf_sha256"] or not doc["input"].endswith(".hwpx")):
        raise ValueError("Print case input or reference PDF differs")
    if (job.get("kind") != "MCP Hancom Print" or job.get("terminal_status") != "succeeded"
            or job.get("result_status") != "success" or doc["hancom"] != "2020"
            or job.get("engine") != doc["hancom"] or job.get("engine_profile") != doc["hancom"]
            or job.get("hancom_version") != "11.0.0.9136" or job.get("input_preprocess") != "none"
            or job.get("pdf_output_mode") != "hancom2020_pdf_driver_one_up"
            or type(job.get("pdf_print_method")) is not int or job["pdf_print_method"] != 0):
        raise ValueError("Terminal job does not attest unchanged one-up Windows Print")
    for field, case_field in (("bytes", "pdf_bytes"), ("pdf_page_count", "page_count")):
        count = job.get(field)
        if type(count) is not int or count <= 0 or type(case.get(case_field)) is not int or case[case_field] != count:
            raise ValueError("Terminal counts differ from the archived PDF")
    if job["pdf_page_count"] != doc["pages"]:
        raise ValueError("Terminal Print and target page counts differ")


def verify_print_file_objects(doc, archive):
    """Check the two relative file records and the Print job embedded in their case."""
    from indexed_print import EXECUTION_LIST, print_fields

    root = PurePosixPath(doc["reference_evidence"]).parent
    source = PurePosixPath(doc["input"]).relative_to(root)
    pdf = PurePosixPath(doc["pdf"]).relative_to(root)
    cases = archive["cases"]
    matches = [case for case in cases if case["input"]["path"] == str(source)]
    if (len(matches) != 1 or source.suffix != ".hwpx" or pdf.suffix != ".pdf"
            or ".." in source.parts or ".." in pdf.parts):
        raise ValueError("Expected one original HWPX and its Print PDF under the evidence directory")
    case = matches[0]
    source_file, pdf_file, job = case["input"], case["pdf"], case["print"]
    if (source_file["sha256"] != doc["source_sha256"] or pdf_file["path"] != str(pdf)
            or pdf_file["sha256"] != doc["pdf_sha256"] or job["job_id"] != doc["print_job"]
            or sum(row["print"]["job_id"] == doc["print_job"] for row in cases) != 1):
        raise ValueError("Print file identities or job differ")
    if (job.get("format") != "pdf" or job.get("status", "success") != "success"
            or job.get("hancom_version") != "11.0.0.9136" or doc["hancom"] != "2020"
            or type(source_file["bytes"]) is not int or source_file["bytes"] < 1
            or ("bytes" in job and (type(job["bytes"]) is not int or job["bytes"] != pdf_file["bytes"]))):
        raise ValueError("Invalid Windows Hancom 2020 Print record")
    # The archive keeps the output byte count on its PDF file record.
    engine, pages, _ = print_fields(dict(job, input=str(source), bytes=pdf_file["bytes"]), EXECUTION_LIST)
    if (engine != doc["hancom"] or type(case["pages"]) is not int or type(doc["pages"]) is not int
            or pages != case["pages"] or pages != doc["pages"]):
        raise ValueError("Print page count differs from the archived reference")

def verify_path_print_table(doc, raw):
    """Read a path-keyed Markdown job table and its shared original-input Print contract."""
    from indexed_print import JOB, relative

    source = relative(doc["input"], {".hwp", ".hwpx"})
    pdf = PurePosixPath(relative(doc["pdf"], {".pdf"}))
    note = PurePosixPath(doc["reference_evidence"])
    lines = raw.decode("utf-8").splitlines()
    header = "| 원본 | 원본 SHA-256 | PDF | PDF SHA-256 | 쪽수 |"
    headers = [i for i, line in enumerate(lines) if line.startswith(header)]
    if len(headers) != 1 or pdf.parent != note.parent:
        raise ValueError("Expected one table with sibling PDF references")
    idx = headers[0]
    has_build = lines[idx] == header + " 실제 한컴 버전 | MCP job |"
    if not has_build and lines[idx] != header + " MCP job |":
        raise ValueError("Unexpected Print table columns")

    columns = 7 if has_build else 6
    if idx + 1 >= len(lines) or not re.fullmatch(r"\|(?:-+:?\|){" + str(columns) + "}", lines[idx + 1]):
        raise ValueError("Expected a Print table separator")
    preamble = "\n".join(lines[:idx])
    if has_build:
        conditions = (
            "실제 backend: `hwp-managed-direct-dll-host`, `pdf_print_method: 0`, `input_preprocess: none`.",
            "2020 출력 경로: `hancom2020_pdf_driver_one_up`; 2024: `frame_print_to_pdf_ex_one_up`.",
        )
    else:
        conditions = ("실제 출력: 한컴 `11.0.0.9136`, Windows `hwp-managed-direct-dll-host`, "
                      "`pdf_print_method: 0`, `pdf_output_mode: hancom2020_pdf_driver_one_up`, "
                      "`input_preprocess: none`.",)
    if not all(field in preamble for field in conditions):
        raise ValueError("Missing original-input Print conditions")
    versions = {"2020": "11.0.0.9136", "2024": "13.0.0.3901"}
    job = doc["print_job"]
    if (doc["hancom"] not in versions or not has_build and doc["hancom"] != "2020"
            or not isinstance(job, str) or not JOB.fullmatch(job) or type(doc["pages"]) is not int or doc["pages"] < 1):
        raise ValueError("Unexpected Print job, engine or page count")
    expected = [source, doc["source_sha256"], pdf.name, doc["pdf_sha256"], str(doc["pages"])]
    if has_build:
        expected.append(versions[doc["hancom"]])
    expected.append(job)
    rows = []
    for line in lines[idx + 2:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip().strip("`") for cell in line.strip("|").split("|")])
    if ([r for r in rows if r[0] == source] != [expected]
            or sum(r[-1] == job for r in rows) != 1):
        raise ValueError("Source, PDF and unique Print job must match the same table row")


def verify_reviewed_one_up(doc, raw, read):
    """Verify a retained 2020 one-up PDF from an independent reprint or maintainer's record."""
    import posixpath
    import pypdfium2
    from indexed_print import JOB, checked_asset, layout_source

    revision = doc["reference_revision"]
    archive = json.loads(raw)
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    reference = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    if doc["hancom"] != "2020" or layout_source(source, doc) != doc["compat"]:
        raise ValueError("Print product or source generation differs")

    mode = "hancom2020_pdf_driver_one_up"
    if doc["reference_archive"] == "reviewed-independent-reprint-v1":
        matches = [row for row in archive.values() if row["sample"] == doc["input"]]
        if len(matches) != 1:
            raise ValueError("Expected exactly one reprint for this input")
        row = matches[0]
        job = row["independent_reprint"]
        if (row["sample_sha256"] != doc["source_sha256"] or row["pdf"] != doc["pdf"]
                or row["engine"] != doc["hancom"] or row["pdf_sha256"] != doc["pdf_sha256"]
                or job["sha256"] != doc["pdf_sha256"] or job["engine"] != doc["hancom"]
                or job["output_mode"] != mode or type(job["print_method"]) is not int
                or job["print_method"] != 0 or job["version"] != doc["hancom_version"]
                or job["job"] != doc["job_id"] or not JOB.fullmatch(doc["job_id"])
                or sum(r["independent_reprint"]["job"] == doc["job_id"] for r in archive.values()) != 1):
            raise ValueError("Retained PDF does not match its independent one-up job")
    else:
        note = checked_asset(read, revision, doc["print_note"], doc["print_note_sha256"]).decode()
        root = str(PurePosixPath(doc["print_note"]).parent)
        required = [f"({posixpath.relpath(path, root)})" for path in
                    (doc["input"], doc["pdf"], doc["reference_evidence"])]
        if (not all(link in note for link in required)
                or archive["input"]["filename"] != PurePosixPath(doc["input"]).name
                or archive["input"]["sha256"] != doc["source_sha256"] or archive["input"]["bytes"] != len(source)
                or archive["reference_print_pdf"]["sha256"] != doc["pdf_sha256"]
                or archive["reference_print_pdf"]["bytes"] != len(reference)
                or archive["pages"] != doc["pages"] or archive["mode"] != mode
                or archive["engine"] != doc["hancom"] or archive["hancom_version"] != doc["hancom_version"]):
            raise ValueError("Maintainer's one-up record does not match the linked originals")

    with pypdfium2.PdfDocument(reference) as pdf:
        if (len(pdf) != doc["pages"] or pdf.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or pdf.get_metadata_value("Creator") not in {"Hwp 2020 0.0.0.0", "Hwp 2020 " + doc["hancom_version"]}):
            raise ValueError("Retained Print page count or PDF product metadata differs")


def verify_original_desktop_print(doc, raw, read):
    """Verify retained Desktop Print bytes for a generated control or stored-guide review."""
    import pypdfium2
    from indexed_print import JOB, checked_asset, layout_source

    revision = doc["reference_revision"]
    source = checked_asset(read, revision, doc["input"], doc["source_sha256"])
    pdf_bytes = checked_asset(read, revision, doc["pdf"], doc["pdf_sha256"])
    archive = json.loads(raw)
    expected_source = {"path": doc["input"], "sha256": doc["source_sha256"]}
    expected_pdf = {"path": doc["pdf"], "sha256": doc["pdf_sha256"]}
    if doc["hancom"] != "2020" or layout_source(source, doc) != doc["compat"] or not JOB.fullmatch(doc["job_id"]):
        raise ValueError("Unsupported Print product, source layout or job identity")

    if doc["reference_archive"] == "original-desktop-control-pairs-v1":
        rows = [r for r in archive if r["job_id"] == doc["job_id"]]
        if len(rows) != 1:
            raise ValueError("Expected a unique retained control job")
        row = rows[0]
        if ((row["hwp"], row["input_sha256"], row["pdf"], row["pdf_sha256"]) !=
                (doc["input"], doc["source_sha256"], doc["pdf"], doc["pdf_sha256"])
                or row["result"] != "succeeded" or row["engine"] != 2020):
            raise ValueError("Retained control input or Print PDF differs")
        pages, size, method = row["pages"], row["pdf_bytes"], row["print_method"]
        job = row
    elif doc["reference_archive"] == "original-desktop-profile-files-v1":
        files = archive["files"]
        source_path = PurePosixPath(doc["input"])
        rows = [item for item in archive["mcp"] if item["engine"] == doc["hancom"]]
        if (len(rows) != 1 or rows[0]["job_id"] != doc["job_id"]
                or sum(item["job_id"] == doc["job_id"] for item in archive["mcp"]) != 1
                or source_path.suffix != ".hwpx"
                or [entry["path"] for entry in files if entry["path"].lower().endswith((".hwp", ".hwpx"))]
                != [doc["input"]]
                or doc["pdf"] != str(source_path.with_name(source_path.stem + "-2020.pdf"))):
            raise ValueError("Expected a unique Print job for the archived profile")
        for expected, data in ((expected_source, source), (expected_pdf, pdf_bytes)):
            entries = [entry for entry in files if entry["path"] == expected["path"]]
            if entries != [{**expected, "bytes": len(data)}]:
                raise ValueError("Archived profile file differs from the retained bytes")
        job = rows[0]
        if (job["status"] != "success" or job["engine_profile"] != "2020" or job["format"] != "pdf"
                or job["input_format"] != "hwpx" or job.get("preprocess") is not None
                or job["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
                or sum(entry["bytes"] == len(pdf_bytes) for entry in files if entry["path"].endswith(".pdf")) != 1):
            raise ValueError("Archived profile job differs from the selected PDF")
        pages, size, method = job["pdf_page_count"], job["bytes"], job["pdf_print_method"]
    else:
        record = archive["hancomEogu"]
        job = record["result"]
        runs = [r for r in archive["reviewRuns"] if r["input"] == "eogu"]
        if (record["jobId"] != doc["job_id"] or job["job_id"] != doc["job_id"]
                or job["status"] != "success" or job["engine"] != doc["hancom"]
                or job["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
                or record["pdfMetadata"]["oneUp"] is not True or not runs
                or any(r["provenance"]["hwp"] != expected_source or r["provenance"]["pdf"] != expected_pdf
                       for r in runs)):
            raise ValueError("Stored-guide Print job or its reviewed file identities differ")
        pages, size, method = job["pdf_page_count"], job["bytes"], job["pdf_print_method"]

    if (job["backend"] != "hwp-managed-direct-dll-host" or job["hancom_version"] != doc["hancom_version"]
            or job["input_preprocess"] != "none" or type(method) is not int or method != 0
            or type(pages) is not int or pages != doc["pages"] or size != len(pdf_bytes)):
        raise ValueError("Desktop Print conditions, bytes or pages differ")
    with pypdfium2.PdfDocument(pdf_bytes) as pdf:
        if (len(pdf) != pages or pdf.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or pdf.get_metadata_value("Creator") not in {"Hwp 2020 0.0.0.0", "Hwp 2020 " + doc["hancom_version"]}):
            raise ValueError("Retained desktop PDF metadata differs")


def verify_same_input_review(doc, raw, read):
    """Bind the review's own input to its Print, including the separately attested manual job."""
    import posixpath
    import pypdfium2
    from indexed_print import JOB, checked_asset, layout_source

    rev = doc["reference_revision"]
    source = checked_asset(read, rev, doc["input"], doc["source_sha256"])
    data = checked_asset(read, rev, doc["pdf"], doc["pdf_sha256"])
    note = checked_asset(read, rev, doc["print_note"], doc["print_note_sha256"]).decode()
    rows = json.loads(raw)["records"]
    matches = [row for row in rows if row["input"] == doc["input"]]
    if len(matches) != 1 or layout_source(source, doc) != doc["compat"]:
        raise ValueError("The review must identify one original with the selected layout generation")
    row = matches[0]
    if ((row["input_sha256"], row["pdf"], row["pdf_sha256"], row["engine"]) !=
            (doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["hancom"])
            or row["print_contract_verified"] is not True or row["used_as_visual_sweep_baseline"] is not True):
        raise ValueError("Original input or accepted Print differs from the reviewed pair")
    root = str(PurePosixPath(doc["print_note"]).parent)
    links = [f"]({posixpath.relpath(doc[k], root)})" for k in ("input", "pdf")]
    lines = [line for line in note.splitlines() if line.startswith("|") and all(link in line for link in links)]
    manual = "manual_print_receipt" in row
    role = f"같은 입력의 한컴 {doc['hancom']} 수동 Print PDF" if manual else f"같은 입력의 MCP {doc['hancom']} Print PDF"
    if row["pdf_role"] != role or len(lines) != 1 or role not in lines[0]:
        raise ValueError("Expected a reviewer link identifying the Print from that same input")

    if manual:
        receipt = row["manual_print_receipt"]
        if ("job_id" in doc or doc["hancom"] != "2020" or doc["hancom_version"] != "11.0.0.9136"
                or receipt["method"] != "한컴 2020 파일 → 인쇄 → PDF 수동 출력 요청에 대한 사용자 완료 응답"
                or receipt["input_sha256"] != doc["source_sha256"] or receipt["sha256"] != doc["pdf_sha256"]
                or receipt["pages"] != doc["pages"] or receipt["bytes"] != len(data)):
            raise ValueError("The manual Print receipt does not certify these original bytes")
    else:
        receipt = row["print_result"]
        builds = {"2020": ("11.0.0.9136", "hancom2020_pdf_driver_one_up"),
                  "2024": ("13.0.0.3901", "frame_print_to_pdf_ex_one_up")}
        if (not JOB.fullmatch(doc["job_id"]) or doc["job_id"] != row["job_id"]
                or sum(r.get("job_id") == doc["job_id"] for r in rows) != 1
                or receipt["engine"] != doc["hancom"] or receipt["hancom_version"] != doc["hancom_version"]
                or builds.get(doc["hancom"]) != (receipt["hancom_version"], receipt["pdf_output_mode"])
                or type(receipt["pdf_print_method"]) is not int or receipt["pdf_print_method"] != 0
                or receipt.get("input_preprocess") not in (None, "none") or row.get("page_count", doc["pages"]) != doc["pages"]):
            raise ValueError("Review records a different Print job or input treatment")

    with pypdfium2.PdfDocument(data) as pdf:
        creator = pdf.get_metadata_value("Creator")
        producer = pdf.get_metadata_value("Producer")
        creators = ({"Hwp 2020 0.0.0.0", "Hwp 2020 " + doc["hancom_version"]} if doc["hancom"] == "2020"
                    else {"Hancom PDF 1.3.0.550", "Hwp 2024 " + doc["hancom_version"]})
        if (len(pdf) != doc["pages"] or producer != "Hancom PDF 1.3.0.550" or creator not in creators
                or manual and (receipt["metadata"]["Creator"], receipt["metadata"]["Producer"]) != (creator, producer)):
            raise ValueError("PDF metadata differs from the certified product or page count")
