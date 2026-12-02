"""Find job records tied to held source and PDF bytes for the acquisition queue."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
import re
from pathlib import PurePosixPath

from core import read_json
from indexed_print import BUILD, DRIVER_2024, JOB, MODES


def archive_rows(value):
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        for key in ("cases", "records", "fixtures", "sources"):
            entries = value.get(key)
            if isinstance(entries, dict):
                entries = list(entries.values())
            if isinstance(entries, list):
                return [row for row in entries if isinstance(row, dict)]
    return []


def held_path(name, folder, paths):
    if not isinstance(name, str) or not name:
        return None
    relative = PurePosixPath(name)
    if relative.is_absolute() or relative.as_posix() != name or ".." in relative.parts:
        return None
    matches = {path for path in (name, str(folder / relative)) if path in paths}
    return matches.pop() if len(matches) == 1 else None


def print_job(row):
    result = row.get("print_source", row.get("print", row))
    if not isinstance(result, dict):
        return None
    job = result.get("job_id", row.get("job_id"))
    if not isinstance(job, str) or not JOB.fullmatch(job) or row.get("job_id", job) != job:
        return None
    return job, result


def mixed_pdf_metadata(row):
    """Read the declared scope shared by mixed Print / SaveAs archives."""
    meta = row.get("metadata")
    if not isinstance(meta, dict) or row.get("target") != "pdf" or meta.get("format") != "pdf":
        return None
    source = row.get("input")
    pages, size = row.get("pages"), row.get("output_bytes")
    if (not isinstance(source, str) or PurePosixPath(source).suffix.lower() not in {".hwp", ".hwpx"}
            or meta.get("input_format") != PurePosixPath(source).suffix.lower()[1:]
            or row.get("engine") != meta.get("engine") or meta.get("preprocess") is not None
            or type(pages) is not int or pages < 1 or type(meta.get("pdf_page_count")) is not int
            or meta["pdf_page_count"] != pages or type(size) is not int or size < 1
            or type(meta.get("bytes")) is not int or meta["bytes"] != size):
        return None
    return meta


def verify_mixed_hwp3_print(doc, rows, read):
    """Bind the legacy source to its untouched 2020 one-up Print (Visual Sweep compat 2022)."""
    from indexed_print import checked_asset, relative

    source = relative(doc["input"], {".hwp"})
    pdf = relative(doc["pdf"], {".pdf"})
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected a mixed job archive")
    matches = [r for r in rows if r.get("input") == source and r.get("target") == "pdf"]
    if len(matches) != 1:
        raise ValueError("Expected a unique PDF Print for the original input")
    row = matches[0]
    job = doc["print_job"]
    meta = mixed_pdf_metadata(row)
    if (not isinstance(job, str) or not JOB.fullmatch(job) or row.get("job_id") != job
            or sum(r.get("job_id") == job for r in rows) != 1 or row.get("output") != pdf
            or row.get("input_sha256") != doc["source_sha256"] or row.get("output_sha256") != doc["pdf_sha256"]
            or type(doc["pages"]) is not int or row.get("pages") != doc["pages"] or meta is None
            or doc["hancom"] != "2020" or doc["compat"] != "2022" or meta.get("engine") != "2020"
            or meta.get("hancom_version") != "11.0.0.9136" or meta.get("input_preprocess") != "none"
            or meta.get("job_id", job) != job or meta.get("pdf_output_mode") != MODES["2020"][1]
            or type(meta.get("pdf_print_method")) is not int
            or meta["pdf_print_method"] != 0 or row.get("status", "success") not in ("success", "succeeded", "downloaded")
            or meta.get("status", "success") not in ("success", "succeeded", "downloaded")
            or meta.get("terminal_status", "succeeded") != "succeeded" or meta.get("result_status", "success") != "success"):
        raise ValueError("Original HWP3, one-up Print job or layout contract differs")
    original = checked_asset(read, doc["reference_revision"], source, doc["source_sha256"])
    output = checked_asset(read, doc["reference_revision"], pdf, doc["pdf_sha256"])
    if (not original.startswith(b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05")
            or not output.startswith(b"%PDF-") or len(output) != row["output_bytes"]):
        raise ValueError("Held HWP3 or PDF bytes differ from the Print archive")


def add_pdf_job_sidecar(repo, archive, data, evidence, tasks, pdf_paths, pdf_digest):
    """Recover the two abbreviated job record shapes stored beside their Print PDFs."""
    pdf = archive.removesuffix(".provenance.json") + ".pdf"
    if pdf not in pdf_paths or not isinstance(data, dict):
        return
    identity = {"input", "input_sha256", "pdf_sha256", "engine", "job_id"}
    settings = {"engine", "hancom_version", "bytes", "pdf_print_method", "pdf_output_mode"}
    if set(data) == identity | settings:
        result, status = data, "unrecorded"
    elif set(data) - {"purpose"} == identity | {"result", "status"}:
        result, status = data["result"], data["status"]
        if not isinstance(result, dict) or set(result) != settings or status != "succeeded":
            return
    else:
        return

    source = held_path(data["input"], PurePosixPath(archive).parent, tasks)
    engine, job = data["engine"], data["job_id"]
    if (source is None or tasks[source]["source_sha256"] != data["input_sha256"]
            or not isinstance(job, str) or not JOB.fullmatch(job)
            or not isinstance(engine, str) or engine not in MODES or result["engine"] != engine):
        return
    major, mode = MODES[engine]
    build = result["hancom_version"]
    if (not isinstance(build, str) or not BUILD.fullmatch(build) or build.split(".")[0] != major
            or result["pdf_output_mode"] != mode or type(result["pdf_print_method"]) is not int
            or result["pdf_print_method"] != 0 or type(result["bytes"]) is not int
            or result["bytes"] <= 0 or (repo / pdf).stat().st_size != result["bytes"]
            or pdf_digest(pdf) != data["pdf_sha256"]):
        return

    lead = {
        "pdf": pdf, "pdf_sha256": data["pdf_sha256"], "guide": archive, "integrity": archive,
        "evidence_sha256": evidence, "job_id": job, "recorded_status": status,
        "engine": engine, "hancom_version": build, "output_mode": mode,
        "input_preprocess": "unrecorded",
    }
    leads = tasks[source].setdefault("reproduction_leads", [])
    if lead not in leads:
        leads.append(lead)


def add_markdown_job_leads(repo, report, guides, pdf_paths):
    """Recover review candidates from archived per-job Markdown tables."""
    from collections import defaultdict
    from core import HASH

    tasks = {row["path"]: row for row in report["tasks"]}
    by_name = defaultdict(list)
    for path, task in tasks.items():
        by_name[PurePosixPath(path).name, task["source_sha256"]].append(path)

    headers = {("입력", "input SHA-256", job, "PDF", "PDF SHA-256", "bytes")
               for job in ("job", "비동기 job")}
    for guide in sorted(guides):
        raw = (repo / guide).read_bytes()
        archive_hash = hashlib.sha256(raw).hexdigest()
        records = []
        in_table = False
        for line in raw.decode("utf-8-sig", errors="replace").splitlines():
            if not (line.startswith("|") and line.endswith("|")):
                in_table = False
                continue
            cells = tuple(cell.strip() for cell in line[1:-1].split("|"))
            if cells in headers:
                in_table = True
            elif in_table and len(cells) == 6:
                records.append(tuple(cell.removeprefix("`").removesuffix("`") for cell in cells))
        jobs = Counter(row[2] for row in records)
        for name, source_hash, job, pdf, pdf_hash, size in records:
            if (not JOB.fullmatch(job) or jobs[job] != 1 or not HASH.fullmatch(source_hash)
                    or not HASH.fullmatch(pdf_hash) or pdf not in pdf_paths or not size.isascii()
                    or not size.isdecimal()):
                continue
            paths = [name] if "/" in name and name in tasks else by_name.get((name, source_hash), [])
            if len(paths) != 1 or tasks[paths[0]]["source_sha256"] != source_hash:
                continue
            path = repo / pdf
            if str(path.stat().st_size) != size:
                continue
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != pdf_hash:
                    continue
            lead = {"pdf": pdf, "pdf_sha256": pdf_hash, "guide": guide, "evidence_sha256": archive_hash,
                    "job_id": job, "evidence_kind": "archived_markdown_print_job"}
            leads = tasks[paths[0]].setdefault("reproduction_leads", [])
            if lead not in leads:
                leads.append(lead)


SWEEP_JOB_HEADER = "| PR | fixture 또는 private original, SHA-256 | engine | 기준 PDF, SHA-256 | MCP job / PDF pages |"
SWEEP_JOB_ROW = re.compile(
    r"\| #[0-9]+ \| `([^`]+\.hwpx?)` `([0-9a-f]{64})` \| (2020|2022|2024) \| "
    r"`([^`]+\.pdf)` `([0-9a-f]{64})` \| `([0-9a-f-]{36})` / ([1-9][0-9]{0,8}) \|"
)


def add_visual_sweep_job_leads(repo, report, guides, pdf_paths):
    """Keep exact originals from review job tables for further Print verification."""
    tasks = {row["path"]: row for row in report["tasks"]}
    for guide in sorted(guides):
        raw = (repo / guide).read_bytes()
        note = raw.decode("utf-8-sig", errors="replace")
        table = note.partition("\n" + SWEEP_JOB_HEADER + "\n")[2].partition("\n\n")[0]
        evidence = hashlib.sha256(raw).hexdigest()
        for line in table.splitlines():
            match = SWEEP_JOB_ROW.fullmatch(line)
            if not match:
                continue
            source, source_hash, engine, pdf, pdf_hash, job, pages = match.groups()
            if (source not in tasks or source_hash != tasks[source]["source_sha256"] or pdf not in pdf_paths
                    or not JOB.fullmatch(job) or table.count(job) != 1):
                continue
            with (repo / pdf).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != pdf_hash:
                    continue
            leads = tasks[source].setdefault("reproduction_leads", [])
            lead = {"pdf": pdf, "pdf_sha256": pdf_hash, "guide": guide, "job_id": job,
                    "evidence_sha256": evidence, "evidence_kind": "archived_visual_sweep_job",
                    "recorded_engine": engine,
                    "recorded_pages": int(pages)}
            if lead not in leads:
                leads.append(lead)


def add_validation_pair(archive, data, evidence, tasks, pdf_paths, pdf_digest):
    """Attach the single source and PDF named in an archived validation hash map."""
    hashes = data.get("sha256") if isinstance(data, dict) else None
    if not isinstance(hashes, dict):
        return
    sources = [name for name in hashes if name.lower().endswith((".hwp", ".hwpx"))]
    pdfs = [name for name in hashes if name.lower().endswith(".pdf")]
    if len(sources) != 1 or len(pdfs) != 1:
        return
    source, pdf = sources[0], pdfs[0]
    if (data.get("input", source) != source or data.get("pdf", pdf) != pdf or data.get("reference_pdf", pdf) != pdf
            or source not in tasks or pdf not in pdf_paths or hashes[source] != tasks[source]["source_sha256"]
            or hashes[pdf] != pdf_digest(pdf)):
        return
    lead = {"pdf": pdf, "pdf_sha256": hashes[pdf], "guide": archive, "integrity": archive,
            "evidence_sha256": evidence, "evidence_kind": "validation_file_hashes"}
    leads = tasks[source].setdefault("reproduction_leads", [])
    if lead not in leads:
        leads.append(lead)


def add_downloaded_pdf_leads(repo, report, evidence_files, pdf_paths):
    """Recover legacy PDF exports from a sweep summary, terminal job and download receipt."""
    tasks = {row["path"]: row for row in report["tasks"]}
    for download in sorted(p for p in evidence_files if p.endswith(("_mcp2020_download.json", "_mcp2024_download.json"))):
        prefix, engine = download.rsplit("_mcp", 1)
        engine = engine.removesuffix("_download.json")
        summary = prefix + "_visual_sweep_summary.json"
        terminal = prefix + "_mcp" + engine + "_status.json"
        if not {summary, terminal} <= evidence_files:
            continue
        runs, status, receipt = (read_json(repo / path) for path in (summary, terminal, download))
        if not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], dict):
            continue
        source, pdf = runs[0].get("hwp"), runs[0].get("pdf")
        if source not in tasks or pdf not in pdf_paths:
            continue
        result, server = status.get("result") or {}, receipt.get("server") or {}
        job = status.get("job_id")
        if (not isinstance(job, str) or not JOB.fullmatch(job)
                or any(row.get("job_id") != job for row in (result, receipt, server))
                or status.get("terminal") is not True or status.get("status") != "succeeded"
                or any(row.get("status") != "success" for row in (result, receipt, server))
                or any(row.get("engine") != engine for row in (status, result, server))
                or status.get("target") != "pdf" or server.get("target") != "pdf" or result.get("format") != "pdf"
                or server.get("input_filename") != PurePosixPath(source).name
                or any(r.get("output_filename") != PurePosixPath(pdf).name for r in (server, receipt))):
            continue
        size = (repo / pdf).stat().st_size
        sha = receipt.get("sha256")
        if (any(type(n) is not int or n != size for n in
                (receipt.get("size"), server.get("size"), result.get("bytes"), status.get("output_bytes")))
                or size == 0 or server.get("sha256") != sha):
            continue
        with (repo / pdf).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                continue
        tasks[source].setdefault("reproduction_leads", []).append({
            "pdf": pdf, "pdf_sha256": sha, "guide": summary, "integrity": download,
            "job_id": job, "terminal_record": terminal, "evidence_kind": "archived_pdf_download",
        })


def add_case_job_leads(data, archive, evidence, tasks, pdf_paths, pdf_digest):
    """Retain held pairs from a shared oracle header and per-case Print job IDs."""
    if not isinstance(data, dict) or not isinstance(data.get("oracle"), dict):
        return
    oracle = data["oracle"]
    if (not isinstance(data.get("cases"), list)
            or oracle.get("input_and_pdf_server_client_local_hashes_verified") is not True):
        return
    rows = [row for row in data["cases"] if isinstance(row, dict) and isinstance(row.get("mcp_job"), str)]
    counts = Counter(row["mcp_job"] for row in rows)
    for row in rows:
        source, pdf, job = row.get("input"), row.get("pdf"), row["mcp_job"]
        if (not isinstance(source, str) or source not in tasks or not isinstance(pdf, str) or pdf not in pdf_paths
                or not JOB.fullmatch(job) or counts[job] != 1
                or tasks[source]["source_sha256"] != row.get("input_sha256") or pdf_digest(pdf) != row.get("pdf_sha256")):
            continue
        validation = row.get("semantic_validation")
        if not isinstance(validation, dict) or validation.get("input") != PurePosixPath(source).name:
            continue
        pages = validation.get("hancom_pdf_pages")
        if type(pages) is not int or pages <= 0:
            continue
        lead = {"pdf": pdf, "pdf_sha256": row["pdf_sha256"], "tables": [archive], "evidence_sha256": evidence,
                "job_id": job, "evidence_kind": "archived_case_job", "recorded_pages": pages}
        for key in ("engine", "hancom_version", "output_mode", "input_preprocessing", "pdf_print_method"):
            value = oracle.get(key)
            if key == "pdf_print_method":
                if type(value) is int:
                    lead[key] = value
            elif isinstance(value, str) and 0 < len(value) <= 128:
                lead[key] = value
        tasks[source].setdefault("paired_file_leads", []).append(lead)


def add_archive_leads(repo, report, archives, pdf_paths):
    tasks = {row["path"]: row for row in report["tasks"]}

    @lru_cache(maxsize=None)
    def pdf_digest(path):
        with (repo / path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    for archive in sorted(archives):
        path = repo / archive
        if path.stat().st_size > 4_000_000:
            continue
        raw = path.read_bytes()
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            continue
        evidence = hashlib.sha256(raw).hexdigest()
        add_case_job_leads(data, archive, evidence, tasks, pdf_paths, pdf_digest)
        if archive.endswith("_validation.json"):
            add_validation_pair(archive, data, evidence, tasks, pdf_paths, pdf_digest)
        rows = archive_rows(data)
        if not rows and archive.endswith(".provenance.json"):
            add_pdf_job_sidecar(repo, archive, data, evidence, tasks, pdf_paths, pdf_digest)
            continue
        folder = PurePosixPath(archive).parent
        jobs = [(row, job[0], job[1]) for row in rows if (job := print_job(row))]
        counts = Counter(job for _, job, _ in jobs)
        for row, job, result in jobs:
            if "target" in row and "output" in row:
                result = mixed_pdf_metadata(row)
                pdf = held_path(row.get("output"), folder, pdf_paths)
                if result is None or pdf is None or (repo / pdf).stat().st_size != row["output_bytes"]:
                    continue
                row = dict(row, pdf=row["output"], pdf_sha256=row.get("output_sha256"))
            engine = result.get("engine")
            build, mode = result.get("hancom_version"), result.get("pdf_output_mode")
            if (counts[job] != 1 or not isinstance(engine, str) or engine not in MODES
                    or not isinstance(build, str) or not BUILD.fullmatch(build)
                    or build.split(".")[0] != MODES[engine][0]
                    or not (mode == MODES[engine][1] or engine == "2024" and mode == DRIVER_2024)
                    or type(result.get("pdf_print_method")) is not int or result["pdf_print_method"] != 0
                    or result.get("input_preprocess") != "none"
                    or result.get("status", "success") not in ("success", "succeeded", "downloaded")
                    or row.get("status", "success") not in ("success", "succeeded", "downloaded")
                    or result.get("terminal_status", "succeeded") != "succeeded"
                    or result.get("result_status", "success") != "success"):
                continue
            source = held_path(row.get("input", row.get("source")), folder, tasks)
            pdf = held_path(row.get("pdf"), folder, pdf_paths)
            if (source is None or pdf is None
                    or row.get("input_sha256", row.get("source_sha256")) != tasks[source]["source_sha256"]
                    or pdf_digest(pdf) != row.get("pdf_sha256")):
                continue
            lead = {"table": archive, "evidence_sha256": evidence, "input": source, "exact_path": True,
                    "pdf": pdf, "pdf_sha256": row["pdf_sha256"], "job_id": job, "engine": engine,
                    "hancom_version": build, "output_mode": mode, "input_preprocess": "none"}
            pages = result.get("pdf_page_count", row.get("page_count", row.get("pages")))
            if type(pages) is int and pages > 0:
                lead["recorded_pages"] = str(pages)
            tasks[source].setdefault("print_table_leads", []).append(lead)


def verify_layout_row(doc, archive):
    """Verify an explicitly registered HWPX against its archived job and page scope."""
    import posixpath
    from indexed_print import relative

    folder = PurePosixPath(doc["reference_evidence"]).parent
    source = relative(doc["input"], {".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    # Match a canonical archive-relative spelling without following that path on disk.
    source_paths = (source, posixpath.relpath(source, folder))
    pdf_paths = (pdf, posixpath.relpath(pdf, folder))
    if not isinstance(archive, dict) or len({"records", "sources", "cases", "fixtures"}.intersection(archive)) != 1:
        raise ValueError("Expected one case collection in the Print archive")
    rows = archive_rows(archive)
    matches = [r for r in rows if r.get("input", r.get("source")) in source_paths]
    if len(matches) != 1:
        raise ValueError("Expected one layout case for the pinned source path")
    row = matches[0]
    job = print_job(row)
    if (job is None or job[0] != doc["print_job"]
            or sum(1 for r in rows if (item := print_job(r)) and item[0] == job[0]) != 1
            or row.get("input_sha256", row.get("source_sha256")) != doc["source_sha256"]
            or row.get("pdf") not in pdf_paths or row.get("pdf_sha256") != doc["pdf_sha256"]):
        raise ValueError("Archived pair or Print job identity differs")
    result = job[1]
    if (row.get("status", "success") not in ("success", "succeeded", "downloaded")
            or doc["hancom"] != "2020" or result.get("engine") != "2020"
            or result.get("hancom_version") != "11.0.0.9136" or result.get("input_preprocess") != "none"
            or result.get("pdf_output_mode") != MODES["2020"][1] or type(result.get("pdf_print_method")) is not int
            or result["pdf_print_method"] != 0 or result.get("preprocess") is not None
            or any(key in result and result[key] != expected for key, expected in (
                ("engine_profile", "2020"), ("input_format", "hwpx"), ("format", "pdf"),
                ("backend", "hwp-managed-direct-dll-host"), ("status", "success"),
                ("terminal_status", "succeeded"), ("result_status", "success")))):
        raise ValueError("Archived layout case requires original-input Windows Hancom 2020 Print")
    pages = doc["pages"]
    counts = [result["pdf_page_count"]] if "pdf_page_count" in result else []
    if "backends" in row:
        if set(row["backends"]) != {"native", "wasm"}:
            raise ValueError("Missing archived page scope")
        for run in row["backends"].values():
            if "whole_pages" in run:
                counts.append(run["whole_pages"])
            else:
                numbers = [item["page"] for item in run["pages"]]
                if numbers != [str(n) for n in range(1, len(numbers) + 1)]:
                    raise ValueError("Archived reference page rows are incomplete")
                counts.append(len(numbers))
            args = run["command"]
            if args.count("--file-target") != 1:
                raise ValueError("Expected one archived input operand")
            operands = args[args.index("--file-target") + 2:]
            if not operands or PurePosixPath(operands[0]).name != PurePosixPath(source).name:
                raise ValueError("Archived rendering used a different source basename")
    if type(pages) is not int or pages < 1 or not counts or any(type(n) is not int or n != pages for n in counts):
        raise ValueError("Archived reference page scope differs")
