"""Verify an archived Print job against the experiment's preserved-input index."""
import csv
import io
import json
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID


def verify_original_print_jobs(doc, rows, read):
    """Check the pinned source-preservation statement for legacy rows missing a preprocess field."""
    from indexed_print import JOB, checked_asset, relative

    source = relative(doc["input"], {".hwp"})
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc["print_job"]
    whole_archive = isinstance(rows, dict) and set(rows) == {"records"}
    if whole_archive:
        records = rows["records"]
        flat_fields = {"key", "input", "input_sha256", "pdf", "pdf_sha256", "engine", "hancom_version",
                       "pdf_print_method", "pdf_output_mode", "pdf_page_count", "job_id", "completed_at"}
        if not isinstance(records, list) or not all(isinstance(r, dict) and set(r) == flat_fields for r in records):
            raise ValueError("Unexpected original Print record format")
        rows = [{**{k: r[k] for k in ("input", "input_sha256", "pdf", "pdf_sha256", "job_id")},
                 "pages": r["pdf_page_count"],
                 "print": {k: r[k] for k in ("engine", "hancom_version", "pdf_print_method", "pdf_output_mode")}}
                for r in records]
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected a list of original Print jobs")
    matches = [r for r in rows if r.get("input") == source]
    if (len(matches) != 1 or not isinstance(job, str) or not JOB.fullmatch(job)
            or sum(r.get("job_id") == job for r in rows) != 1):
        raise ValueError("Expected a unique original and Print job")
    row = matches[0]
    expected = {"input": source, "input_sha256": doc["source_sha256"], "pdf": pdf,
                "pdf_sha256": doc["pdf_sha256"], "pages": doc["pages"], "job_id": job}
    expected_print = {"engine": "2020", "hancom_version": "11.0.0.9136",
                      "pdf_print_method": 0, "pdf_output_mode": "hancom2020_pdf_driver_one_up"}
    if (set(row) != set(expected) | {"print"} or any(row[k] != v for k, v in expected.items())
            or not isinstance(row["print"], dict) or row["print"] != expected_print
            or type(row["print"]["pdf_print_method"]) is not int or type(row["pages"]) is not int
            or type(doc["pages"]) is not int or doc["pages"] < 1
            or doc["hancom"] != "2020" or doc["compat"] != "2022"):
        raise ValueError("Archived pair, page count or one-up Print conditions differ")
    folder = PurePosixPath(doc["reference_evidence"]).parent
    note = relative(doc["print_note"], {".md"})
    if PurePosixPath(note) != folder / "README.md" or PurePosixPath(pdf).parent != folder:
        raise ValueError("Print record, output and explanation must belong to the same archive")
    text = checked_asset(read, doc["reference_revision"], note, doc["print_note_sha256"]).decode()
    if whole_archive:
        whole_note = " ".join(text.split())
        attestation = ("원본 입력을 변경하지 않고 공식 MCP의 한컴 2020 엔진 11.0.0.9136에서 "
                       "Print method 0(1-up)으로 전체 출력했다.")
        link = f"[provenance.json]({PurePosixPath(doc['reference_evidence']).name})"
        if attestation not in whole_note or link not in text:
            raise ValueError("Missing whole-archive original Print attestation")
        return
    named_inputs = [line for line in text.splitlines() if line.startswith("- 원본: ")]
    if (len(named_inputs) != 1 or f"`{source}`" not in named_inputs[0]
            or "원본 HWP를 변경하지 않고 MCP의 start → status → download로 출력했다." not in text
            or "한컴 2020 11.0.0.9136, `pdf_print_method: 0`, `hancom2020_pdf_driver_one_up`" not in text):
        raise ValueError("Missing explicit unchanged-input Print evidence for this source")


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

    source = relative(doc["input"], {".hwp"})
    pdf = relative(doc["pdf"], {".pdf"})
    rev = doc["reference_revision"]
    data = checked_asset(read, rev, source, doc["source_sha256"])
    if not data.startswith(b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05"):
        raise ValueError("Expected the original HWP3 file signature")
    if doc.get("reference_evidence", "").endswith(".md"):
        from linked_print import verify_path_print_table

        verify_path_print_table(doc, raw)
        body = raw.decode("utf-8").splitlines()
        if (doc["hancom"] != "2020" or "compat" in doc
                or "- 원본은 저장소의 기존 `samples/` 입력이다. RHWP 재저장 파일을 원본으로 바꾸지 않았다." not in body
                or not any("기본 원본 용지·방향, 한 쪽씩 Print 출력을 사용했다." in line for line in body)):
            raise ValueError("Expected original HWP3 with documented one-up Print conditions")
        return

    receipt = json.loads(raw)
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


def verify_fixture_print_note(doc, raw):
    """Check a single original-input Print attestation next to its source fixture."""
    import posixpath
    from indexed_print import JOB, relative

    note = PurePosixPath(relative(doc["reference_evidence"], {".md"}))
    source = PurePosixPath(relative(doc["input"], {".hwpx", ".hwp"}))
    pdf = relative(doc["pdf"], {".pdf"})
    job = doc["print_job"]
    if (source.parent != note.parent or doc["hancom"] != "2020" or doc["compat"] != "2022"
            or not isinstance(job, str) or not JOB.fullmatch(job)
            or type(doc["pages"]) is not int or doc["pages"] < 1):
        raise ValueError("Unexpected fixture Print path, engine, compatibility or job")
    body = raw.decode("utf-8")
    pdf_link = posixpath.relpath(pdf, str(note.parent))
    evidence = (
        f'- 입력 SHA-256: `{doc["source_sha256"]}`.\n'
        f'- [독립 Print PDF]({pdf_link}):\n  SHA-256 `{doc["pdf_sha256"]}`.\n'
        f'- MCP job: `{job}`.\n'
        '- 저장 메타데이터 11.x에 맞는 실제 한컴 2020 `11.0.0.9136`, PrintMethod 0,\n'
        f'  `hancom2020_pdf_driver_one_up`, 입력 전처리 없음, {doc["pages"]}쪽.'
    )
    if (f'\n`{source.name}`는 ' not in body or body.count('\n- MCP job:') != 1
            or '\n' + evidence + '\n' not in body):
        raise ValueError("Expected one matching source, Print job and linked PDF in fixture note")


def verify_grouped_hwpx_print(doc, raw, read):
    """Bind a preserved HWPX to its exact one-up Print job and layout lane."""
    from indexed_print import layout_source, relative

    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = relative(str(PurePosixPath(doc["input"]).relative_to(folder)), {".hwpx"}, ("inputs",))
    pdf = relative(str(PurePosixPath(doc["pdf"]).relative_to(folder)), {".pdf"}, ("pdf",))
    cases = json.loads(raw)["cases"].values()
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
            or printed["hancom_version"] != "11.0.0.9136"
            or type(printed["pdf_print_method"]) is not int or printed["pdf_print_method"] != 0
            or printed["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
            or printed["input_preprocess"] != "none"):
        raise ValueError("Preserved HWPX bytes or original-input Print job differ")
    backends = case["backends"]
    if (set(backends) != {"native", "wasm"} or type(doc["pages"]) is not int or doc["pages"] < 1
            or any(type(row["whole_pages"]) is not int or row["whole_pages"] != doc["pages"]
                   for row in backends.values())):
        raise ValueError("Preserved HWPX Print page scope differs")
    content = read(doc["reference_revision"], doc["input"])
    if sha256(content).hexdigest() != doc["source_sha256"] or layout_source(content, doc) != doc["compat"]:
        raise ValueError("Preserved HWPX layout differs from the measurement input")
