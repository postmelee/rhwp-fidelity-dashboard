"""Admit immutable indexed Hancom Print pairs against the held corpus."""
from collections import Counter, defaultdict
from functools import lru_cache
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
from struct import error as StructError
from urllib.error import HTTPError
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from core import HASH, SHA, canonical, digest, exact, integer, match, read_json
from corpus_inventory import ROOTS
from pdf_export_provenance import pdf_export_origin
from registered_print_queue import fetch
from stable_preflight import tree_entries

INDEX = "tools/oracle_public/print_receipt_index.json"
EXECUTION_LIST = "mcp-print-execution-list-v1"
TERMINAL_PAIRS = "mcp-print-terminal-pairs-v1"
FORMATS = {"cases-v1": "cases", "mcp-print-references-v1": "records", EXECUTION_LIST: None, TERMINAL_PAIRS: None}
MODES = {"2020": ("11", "hancom2020_pdf_driver_one_up"),
         "2024": ("13", "frame_print_to_pdf_ex_one_up")}
DRIVER_2024 = "hancom2024_pdf_driver_one_up"
JOB = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
BUILD = re.compile(r"[0-9]+(?:\.[0-9]+){3}")
SUPPORTED_LAYOUT = {"8": "2022", "10": "2022", "11": "2022", "12": "2022", "13": "2024"}
DRIVER_FIELDS = ("job_id", "engine", "hancom_version", "pdf_output_mode", "pdf_print_method",
                 "input_preprocess", "pdf_page_count", "comment")


def relative(value, extensions, roots=()):
    if not isinstance(value, str) or not value or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("invalid_path")
    path = PurePosixPath(value)
    if (path.is_absolute() or ".." in path.parts or path.as_posix() != value
            or path.suffix.lower() not in extensions or (roots and not any(value.startswith(root + "/") for root in roots))):
        raise ValueError("invalid_path")
    return value


def index_entries(raw):
    index = exact(json.loads(raw), "schema_version receipts")
    if type(index["schema_version"]) is not int or index["schema_version"] != 1 or not isinstance(index["receipts"], list):
        raise ValueError("unsupported_index")
    seen = set()
    for entry in index["receipts"]:
        exact(entry, "path sha256 format")
        path = relative(entry["path"], {".json"})
        match(HASH, entry["sha256"])
        if entry["format"] not in FORMATS or path in seen:
            raise ValueError("invalid_index_receipt")
        seen.add(path)
    return sorted(index["receipts"], key=lambda entry: entry["path"])


def checked_asset(read, revision, path, sha):
    raw = read(revision, path)
    if digest(raw) != match(HASH, sha):
        raise ValueError("asset_hash_mismatch")
    return raw


def print_fields(row, format):
    if format == TERMINAL_PAIRS:
        result = row["terminal"]
        if (not isinstance(result, dict) or result.get("status") != "success" or result.get("format") != "pdf"
                or row["outer_job"] != result.get("job_id")
                or row.get("status", "succeeded") not in ("succeeded", "downloaded", "success")
                or row.get("download_sha256", row["pdf_sha256"]) != row["pdf_sha256"]
                or row.get("engine", result.get("engine")) != result.get("engine")):
            raise ValueError("unverified_print_conditions")
        for key in ("bytes", "pdf_bytes", "page_count"):
            expected = result.get("pdf_page_count" if key == "page_count" else "bytes")
            if key in row and (type(row[key]) is not int or row[key] != expected):
                raise ValueError("unverified_print_conditions")
        return print_fields(dict(result, input=row["input"]), EXECUTION_LIST)
    if format in ("mcp-print-references-v1", EXECUTION_LIST):
        if row.get("backend") != "hwp-managed-direct-dll-host" or row.get("input_preprocess") != "none":
            raise ValueError("unverified_print_conditions")
        result, engine, job = row, row.get("engine"), row.get("job_id")
        pages = row.get("pdf_page_count" if format == EXECUTION_LIST else "pages")
        size = row.get("bytes")
        if format == EXECUTION_LIST and (row.get("engine_profile") != engine
                or row.get("input_format") != PurePosixPath(row["input"]).suffix.lower()[1:]
                or ("preprocess" in row and row["preprocess"] is not None)):
            raise ValueError("unverified_print_conditions")
    else:
        origin = row["origin"]
        if origin.get("kind") != "MCP Print":
            raise ValueError("unverified_print_conditions")
        result, engine, job = origin["print_result"], origin.get("engine"), origin.get("job_id")
        pages = result.get("pdf_page_count")
        mode = result.get("pdf_output_mode")
        # Hancom 2020 kept its output mode name when the service changed its receipt.
        current_result = "input_preprocess" in result and ("job_id" in result or "bytes" in result)
        current_2020 = mode == MODES["2020"][1] and (
            "preprocess" not in result or current_result)
        has_driver_record = "request_options" in origin or "download_result" in origin
        if mode == DRIVER_2024 or current_2020 or has_driver_record:
            options, download = origin.get("request_options"), origin.get("download_result")
            size = result.get("bytes")
            expected_mode = {"2020": MODES["2020"][1], "2024": DRIVER_2024}.get(engine)
            if (expected_mode is None or mode != expected_mode or result.get("job_id") != job
                    or result.get("input_preprocess") != "none"
                    or "preprocess" in result or not isinstance(options, dict) or not isinstance(download, dict)
                    or options.keys() - {"timeout_seconds", "clear_distribution", "table_patch_last_row_count"}
                    or any(options.get(k, False) is not False for k in ("clear_distribution", "table_patch_last_row_count"))
                    or "preprocess" in download or type(download.get("size")) is not int or download["size"] != size
                    or download.get("sha256") != row["pdf_sha256"]
                    or any((k in result) != (k in download)
                           or type(result.get(k)) is not type(download.get(k)) or result.get(k) != download.get(k)
                           for k in DRIVER_FIELDS)):
                raise ValueError("unverified_print_conditions")
        else:
            # Older job receipts recorded the original-input decision as explicit null.
            size = origin.get("bytes")
            unchanged = ("preprocess" in result and result["preprocess"] is None
                         and result.get("input_preprocess", "none") == "none")
            if not unchanged:
                raise ValueError("unverified_print_conditions")
    if engine not in MODES or result.get("engine") != engine:
        raise ValueError("unverified_print_conditions")
    major, mode = MODES[engine]
    actual_mode = result.get("pdf_output_mode")
    version = result.get("hancom_version")
    if (not isinstance(job, str) or not JOB.fullmatch(job) or not isinstance(version, str)
            or not BUILD.fullmatch(version) or version.split(".", 1)[0] != major
            or type(result.get("pdf_print_method")) is not int or result["pdf_print_method"] != 0
            or (actual_mode != mode and not (format == "cases-v1" and engine == "2024" and actual_mode == DRIVER_2024))
            or type(pages) is not int or pages < 1 or type(size) is not int or size < 1):
        raise ValueError("unverified_print_conditions")
    return engine, pages, size


def source_version(data, suffix):
    if suffix == ".hwpx":
        with ZipFile(BytesIO(data)) as z:
            if z.namelist().count("version.xml") != 1 or z.getinfo("version.xml").file_size > 32768:
                raise ValueError("unsupported_layout_metadata")
            root = ElementTree.fromstring(z.read("version.xml"))
        if root.tag.rsplit("}", 1)[-1] not in {"HCFVersion", "version"}:
            raise ValueError("unsupported_layout_metadata")
        return root.attrib.get("appVersion", "")
    import olefile
    with olefile.OleFileIO(BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT) as ole:
        summary = next((name for name in ("\x05HwpSummaryInformation", "HwpSummaryInformation")
                        if ole.exists(name)), None)
        if not summary or ole.get_size(summary) > 32768:
            raise ValueError("unsupported_layout_metadata")
        raw = ole.getproperties(summary).get(9, "")
    return raw.decode("ascii") if isinstance(raw, bytes) else raw


def save_version_metadata(data, suffix):
    """Read the recorded application version and its four-part major version."""
    try:
        version = source_version(data, suffix)
        release = re.match(r"([0-9]+)(?:\s*[,\.]\s*[0-9]+){3}(?=\s|$)",
                           version.strip("\0 ") if isinstance(version, str) else "")
    except (OSError, BadZipFile, RuntimeError, ElementTree.ParseError, UnicodeError, TypeError, StructError) as error:
        raise ValueError("unsupported_layout_metadata") from error
    return version, release[1] if release else None


def layout_source(data, row):
    """Derive the lane from the held document's save metadata, independently of Print."""
    version, major = save_version_metadata(data, PurePosixPath(row["input"]).suffix.lower())
    recorded = (row.get("hwpx_version") or {}).get("appVersion")
    if major not in SUPPORTED_LAYOUT or (recorded and recorded != version):
        raise ValueError("unsupported_layout_metadata")
    return SUPPORTED_LAYOUT[major]


def pinned_blob_lookup(api, corpus):
    root = api("git/commits/" + match(SHA, corpus))
    if root["sha"] != corpus:
        raise ValueError("incorrect_inventory_commit")

    @lru_cache(maxsize=None)
    def children(sha):
        return tree_entries(api, sha)

    def lookup(path):
        parts = PurePosixPath(path).parts
        sha = root["tree"]["sha"]
        for part in parts[:-1]:
            row = children(sha).get(part)
            if row is None or row["type"] != "tree":
                return None
            sha = row["sha"]
        row = children(sha).get(parts[-1])
        return row["sha"] if row and row["mode"] in {"100644", "100755"} else None

    return lookup


def terminal_rows(archive):
    if not isinstance(archive, dict):
        raise ValueError("invalid_receipt_rows")
    collections = [key for key in ("records", "outputs") if key in archive]
    if len(collections) > 1 or (collections and ("print_result" in archive or "result" in archive)):
        raise ValueError("invalid_receipt_rows")
    rows = archive[collections[0]] if collections else [archive]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("invalid_receipt_rows")
    normalized = []
    for row in rows:
        direct = "input" in row or "pdf" in row
        path_fields = ("input", "pdf") if direct else ("input_path", "pdf_path")
        results = [key for key in ("result", "print_result") if key in row]
        jobs = [key for key in ("job_id", "print_job_id") if key in row]
        if ((direct and ("input_path" in row or "pdf_path" in row))
                or not all(key in row for key in path_fields) or len(results) != 1 or len(jobs) != 1):
            raise ValueError("invalid_receipt_rows")
        normalized.append(dict(row, input=row[path_fields[0]], pdf=row[path_fields[1]],
                               terminal=row[results[0]], outer_job=row[jobs[0]]))
    return normalized


def archive_rows(raw, entry):
    archive = json.loads(raw)
    field = FORMATS[entry["format"]]
    if entry["format"] == TERMINAL_PAIRS:
        rows = terminal_rows(archive)
    elif field is None:
        rows = archive
    elif isinstance(archive, dict):
        rows = archive.get(field)
    else:
        raise ValueError("invalid_receipt_rows")
    if (not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows)
            or (entry["format"] == "mcp-print-references-v1"
                and (type(archive.get("count")) is not int or archive["count"] != len(rows)))):
        raise ValueError("invalid_receipt_rows")
    pairs = set()
    for row in rows:
        pair = legal_pair(row)
        if pair in pairs:
            raise ValueError("duplicate_indexed_receipt")
        pairs.add(pair)
    return rows


def legal_pair(row):
    name = relative(row["input"], {".hwp", ".hwpx"})
    pdf = relative(row["pdf"], {".pdf"})
    return name, pdf


def to_doc(row, entry, revision, index_sha, compat):
    name, pdf = legal_pair(row)
    hancom, pages, _ = print_fields(row, entry["format"])
    return {"id": "indexed-" + digest(name.encode())[:24], "input": name, "pdf": pdf,
            "source_sha256": match(HASH, row["input_sha256"]), "pdf_sha256": match(HASH, row["pdf_sha256"]),
            "pages": pages, "hancom": hancom, "compat": compat, "reference_revision": revision,
            "reference_evidence": entry["path"], "reference_evidence_sha256": entry["sha256"],
            "reference_archive": "indexed-" + entry["format"], "reference_index_sha256": index_sha}


def receipt_identity(doc):
    return tuple(doc.get(k, "2022" if k == "compat" else None)
                 for k in ("source_sha256", "pdf_sha256", "pages", "hancom", "compat"))


def count_pdf_pages(data):
    import pypdfium2
    try:
        with pypdfium2.PdfDocument(data) as pdf:
            return len(pdf)
    except pypdfium2.PdfiumError as error:
        raise ValueError("unsupported_receipt_or_asset") from error


def admit(config, revision, read, lookup, pdf_pages=count_pdf_pages, *, allow_missing_index=False):
    """Return new cases only. Ambiguous supported recipes stay out of the snapshot."""
    known = {doc["input"] for doc in config["documents"]}
    try:
        raw = read(revision, INDEX)
    except HTTPError as error:
        if allow_missing_index and error.code == 404:
            return [], Counter(index_not_found=1)
        raise
    index_sha = digest(raw)
    candidates = defaultdict(list)
    statuses = Counter()
    for entry in index_entries(raw):
        rows = archive_rows(checked_asset(read, revision, entry["path"], entry["sha256"]), entry)
        for row in rows:
            try:
                name, pdf = legal_pair(row)
                if name in known:
                    statuses["already_tracked"] += 1
                    continue
                if not any(name.startswith(root + "/") for root in ROOTS) or not lookup(name):
                    statuses["outside_pinned_inventory"] += 1
                    continue
                _, pages, size = print_fields(row, entry["format"])
                if pdf_export_origin(digest(name.encode()), row["input_sha256"], row["pdf_sha256"]):
                    statuses["pdf_save_as_export"] += 1
                    continue
                source = checked_asset(read, config["corpus_sha"], name, row["input_sha256"])
                compat = layout_source(source, row)
                reference = checked_asset(read, revision, pdf, row["pdf_sha256"])
                if len(reference) != size or pdf_pages(reference) != pages:
                    raise ValueError("pdf_size_or_pages_mismatch")
                doc = to_doc(row, entry, revision, index_sha, compat)
            except HTTPError as error:
                if error.code != 404:
                    raise
                statuses["asset_not_found"] += 1
                continue
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                reason = str(error)
                allowed = {"invalid_path", "unverified_print_conditions", "unsupported_layout_metadata",
                           "asset_hash_mismatch", "pdf_size_or_pages_mismatch"}
                statuses[reason if reason in allowed else "unsupported_receipt_or_asset"] += 1
                continue
            candidates[name].append(doc)
    new = []
    for name, docs in sorted(candidates.items()):
        if len({receipt_identity(doc) for doc in docs}) != 1:
            statuses["conflicting_print_recipes"] += 1
            continue
        new.append(min(docs, key=canonical))
    statuses["admitted"] = len(new)
    return new, statuses


def verify_indexed(doc, read):
    revision = doc["reference_revision"]
    index_sha = doc["reference_index_sha256"]
    entries = index_entries(checked_asset(read, revision, INDEX, index_sha))
    entry = next((item for item in entries if item["path"] == doc["reference_evidence"]
                  and item["sha256"] == doc["reference_evidence_sha256"]), None)
    if entry is None:
        raise ValueError("Indexed Print evidence is not pinned by the upstream index")
    raw = checked_asset(read, revision, entry["path"], entry["sha256"])
    matches = [row for row in archive_rows(raw, entry)
               if row.get("input") == doc["input"] and row.get("pdf") == doc["pdf"]]
    if len(matches) != 1 or to_doc(matches[0], entry, revision, index_sha, doc["compat"]) != doc:
        raise ValueError("Indexed Print evidence differs from the measurement scope")


def snapshot(corpus, docs):
    return {"schema_version": 1, "corpus_sha": match(SHA, corpus), "documents": sorted(docs, key=lambda row: row["input"])}


def snapshot_sha(value):
    return digest(canonical(value))


def validate_snapshot(value, corpus):
    exact(value, "schema_version corpus_sha documents")
    if (type(value["schema_version"]) is not int or value["schema_version"] != 1
            or value["corpus_sha"] != corpus or not isinstance(value["documents"], list)):
        raise ValueError("Invalid indexed receipt snapshot")
    for row in value["documents"]:
        exact(row, "id input pdf source_sha256 pdf_sha256 pages hancom compat reference_revision "
                   "reference_evidence reference_evidence_sha256 reference_archive reference_index_sha256")
        relative(row["input"], {".hwp", ".hwpx"}, ROOTS)
        relative(row["pdf"], {".pdf"})
        relative(row["reference_evidence"], {".json"})
        match(SHA, row["reference_revision"])
        for key in ("source_sha256", "pdf_sha256", "reference_evidence_sha256", "reference_index_sha256"):
            match(HASH, row[key])
        if (row["id"] != "indexed-" + digest(row["input"].encode())[:24]
                or not integer(row["pages"]) or row["hancom"] not in MODES or row["compat"] not in SUPPORTED_LAYOUT.values()
                or row["reference_archive"] not in {"indexed-" + format for format in FORMATS}):
            raise ValueError("Invalid indexed receipt row")
    if snapshot(corpus, value["documents"]) != value or len({r["input"] for r in value["documents"]}) != len(value["documents"]):
        raise ValueError("Indexed receipt rows must be ordered and unique")
    return value


def read_snapshots(folder, corpus):
    known = {}
    for path in sorted(folder.glob("*.json")):
        value = read_json(path)
        if snapshot_sha(value) != path.stem:
            raise ValueError("Indexed receipt snapshot digest changed")
        if value["corpus_sha"] != corpus:
            continue
        for row in validate_snapshot(value, corpus)["documents"]:
            old = known.setdefault(row["input"], row)
            if receipt_identity(old) != receipt_identity(row):
                raise ValueError("Conflicting durable indexed receipt admission")
            known[row["input"]] = min(old, row, key=canonical)
    return snapshot(corpus, known.values())
