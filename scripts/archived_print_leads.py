"""Find job records tied to held source and PDF bytes for the acquisition queue."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import PurePosixPath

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
            rows = archive_rows(json.loads(raw))
        except (ValueError, UnicodeError):
            continue
        folder = PurePosixPath(archive).parent
        jobs = [(row, job[0], job[1]) for row in rows if (job := print_job(row))]
        counts = Counter(job for _, job, _ in jobs)
        evidence = hashlib.sha256(raw).hexdigest()
        for row, job, result in jobs:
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
