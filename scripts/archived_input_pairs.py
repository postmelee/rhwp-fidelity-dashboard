"""Find held reference PDFs in published visual qualification input tables."""
from collections import defaultdict
import csv
from functools import lru_cache
import hashlib
from typing import NamedTuple


class File(NamedTuple):
    path: str
    sha256: str
    size: str | None = None


class Pair(NamedTuple):
    source: File
    pdf: File
    pages: str | None = None


# Only these reviewed column contracts have exact paths and both SHA-256 digests.
ROW_SCHEMAS = (
    ("input", "inputSha256", "pdf", "pdfSha256", "pages", None, None),
    ("input", "inputSha256", "reference", "referenceSha256", "pages", None, None),
    ("input_repository_path", "input_sha256", "reference_repository_path", "reference_sha256", None, None, None),
    ("input", "input_sha256", "reference_pdf", "reference_pdf_sha256", "reference_pages",
     "input_bytes", "reference_pdf_bytes"),
)


def table_pairs(reader):
    """Collapse repeated backend rows only if their file identities agree."""
    fields = set(reader.fieldnames or [])
    for source, sha, pdf, pdf_sha, pages, size, pdf_size in ROW_SCHEMAS:
        required = {source, sha, pdf, pdf_sha, pages, size, pdf_size, "key"} - {None}
        if required <= fields:
            groups = defaultdict(set)
            for row in reader:
                if row["key"]:
                    groups[row["key"]].add(Pair(File(row[source], row[sha], row.get(size)),
                                                File(row[pdf], row[pdf_sha], row.get(pdf_size)), row.get(pages)))
            for identities in groups.values():
                # One key can recur for several backends. Retain competing PDF
                # identities for a held source so another table cannot hide them.
                if len({pair.source.path for pair in identities}) == 1:
                    yield from identities
            return

    if {"key", "role", "repository_path", "sha256", "bytes"} <= fields:
        key, role, path, sha, size = "key", "role", "repository_path", "sha256", "bytes"
    elif {"문서", "종류", "경로", "실측_SHA256", "바이트", "커밋_포함"} <= fields:
        key, role, path, sha, size = "문서", "종류", "경로", "실측_SHA256", "바이트"
    else:
        return
    groups = defaultdict(list)
    for row in reader:
        if row[key]:
            held_role = row[role] if row.get("커밋_포함", "커밋과 일치") == "커밋과 일치" else None
            groups[row[key]].append((held_role, File(row[path], row[sha], row[size])))
    for group in groups.values():
        roles = dict(group)
        if len(group) == 2 and set(roles) == {"input", "pdf"}:
            yield Pair(roles["input"], roles["pdf"])


def add_input_pairs(repo, report, tables, sources, pdfs):
    """Attach unambiguous file evidence without granting Print provenance."""
    tasks = {task["path"]: task for task in report["tasks"]}

    @lru_cache(maxsize=None)
    def identity(path):
        with (repo / path).open("rb") as stream:
            return str((repo / path).stat().st_size), hashlib.file_digest(stream, "sha256").hexdigest()

    def matches(file):
        size, sha = identity(file.path)
        return sha == file.sha256 and (file.size is None or file.size == size)

    candidates = defaultdict(lambda: defaultdict(set))
    for table in sorted(tables):
        path = repo / table
        if path.stat().st_size > 4_000_000:
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for source, pdf, pages in table_pairs(csv.DictReader(stream, delimiter="\t")):
                if (source.path not in sources or source.path not in tasks or pdf.path not in pdfs
                        or tasks[source.path]["source_sha256"] != source.sha256 or not matches(source)
                        or not matches(pdf)):
                    continue
                if pages is not None and not (pages.isascii() and pages.isdecimal() and int(pages) > 0):
                    continue
                candidates[source.path][(pdf.path, pdf.sha256)].add((table, int(pages) if pages else None))

    for source, pdfs_by_path in candidates.items():
        if len(pdfs_by_path) != 1:
            continue
        (pdf, sha), evidence = next(iter(pdfs_by_path.items()))
        task = tasks[source]
        previous = [lead for field in ("paired_file_leads", "reproduction_leads", "print_table_leads")
                    for lead in task.get(field, []) if lead.get("exact_path", True)]
        if any(lead["pdf_sha256"] != sha for lead in previous):
            continue
        pages = {count for _, count in evidence if count is not None}
        if len(pages) > 1:
            continue
        lead = {"pdf": pdf, "pdf_sha256": sha, "tables": sorted({table for table, _ in evidence})}
        if pages:
            lead["recorded_pages"] = pages.pop()
        task["archived_input_leads"] = [lead]
