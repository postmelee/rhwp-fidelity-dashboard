"""Measure the receipt-backed corpus against one pinned release in two stages."""
import argparse
from pathlib import Path
import os
import re
from urllib.parse import quote
import urllib.request

import adapter
from core import BACKENDS, PROTOCOL, canonical, digest, manifest, read_json, validate_measurement, write_json

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "corpus/receipt-cohort.json"


def render_generation(row, policy):
    if policy is None:
        return row.get("compat", "2022")  # Historical contracts used the input's recorded generation.
    if policy != "reference-print-v1":
        raise ValueError("Unsupported render generation policy")
    product = row["hancom"]
    if product == "desktop Print":
        generation = row.get("print_layout_generation")
        if generation not in {"2022", "2024"}:
            raise ValueError("Expected a verified desktop Print layout generation")
        return generation
    if product in {"2020", "2022", "2022 12.0.0.4426"}:
        return "2022"
    if product == "2024":
        return "2024"
    raise ValueError("Unknown Hancom Print product")


def contract(config=None, *, font_corpus=None):
    if config is None:
        config = read_json(CONFIG)
    base = "https://raw.githubusercontent.com/edwardkim/rhwp/" + config["corpus_sha"] + "/"
    defaults = manifest(font_corpus or ROOT / "corpus", verify=False)["documents"][0]
    docs = []
    for row in config["documents"]:
        reference_base = ("https://raw.githubusercontent.com/edwardkim/rhwp/"
                          + row["reference_revision"] + "/" if "reference_revision" in row else base)
        def asset(path, sha, provenance, origin):
            return {"path": "cache/" + row["id"] + "/" + Path(path).name, "source": origin + quote(path),
                    "sha256": sha, "provenance": provenance}
        print_provenance = "Hancom Print " + row["hancom"]
        if row.get("reference_archive") in {"same-input-review-print-v1", "reviewed-desktop-table-v1",
                                            "reviewed-desktop-download-v1", "reviewed-desktop-saved-table-v1"}:
            method = "reviewed method 0, one-up" if "job_id" in row else "operator-confirmed Windows Print"
            print_provenance += f" {row['hancom_version']} ({method}, preprocessing not recorded)"
        elif row.get("reference_archive") == "archived-original-hwpx-job-v1":
            print_provenance += (f" {row['hancom_version']} (method {row['print_method']}, mode {row['print_mode']}, "
                                 "verified original HWPX package without scripts or external binary resources)")
        elif row.get("reference_archive") in {"archived-desktop-job-table-v1", "linked-print-reviewed-pair-v1"}:
            print_provenance += (f" {row['hancom_version']} (method {row.get('print_method', 0)}, mode {row['print_mode']}, "
                                 f"preprocessing {row['input_preprocess']})")
        elif "reference_archive" in row:
            print_provenance += (" (attested manual Windows Print)" if row["reference_archive"] in {
                "reviewed-manual-print-v1", "operator-confirmed-print-set-v1"}
                                 else " (archived record)")

        if row.get("reference_alias_policy") == "self-contained-hwpx-v1":
            print_provenance += " (verified identical self-contained HWPX source)"
        elif row.get("reference_alias_policy") == "self-contained-hwp-v1":
            print_provenance += " (reused Print for verified identical self-contained HWP source)"
        source = asset(row["input"], row["source_sha256"], "Public upstream verification input", base)
        if (row.get("reference_archive") in {"preserved-input-print-v1", "linked-print-measured-cases-v1",
                                             "linked-print-source-contract-v1"} or
                row.get("reference_archive") == "linked-print-keyed-hwpx-v1" and "render_basename" in row):
            name = row["render_basename"]
            if Path(name).name != name or not name.endswith(".hwpx") or "\\" in name:
                raise ValueError("Invalid preserved HWPX execution basename")
            source["path"] = str(Path(source["path"]).with_name(name))
        docs.append({
            "id": row["id"], "compat": render_generation(row, config.get("render_generation_policy")),
            "pages": row["pages"],
            "document": source,
            "golden": asset(row["pdf"], row["pdf_sha256"], print_provenance, reference_base),
            "publication": {"approved": True, "metadata_approved": True, "raw_files": False,
                            "evidence": reference_base + quote(row.get("reference_evidence", config["receipt"]))},
            "font_environment": defaults["font_environment"], "fonts": defaults["fonts"],
        })
    return config, docs


def verify_receipt(config):
    import json
    url = "https://raw.githubusercontent.com/edwardkim/rhwp/" + config["corpus_sha"] + "/" + config["receipt"]
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(2_000_000)
    if digest(data) != config["receipt_sha256"]:
        raise ValueError("Print receipt digest mismatch")
    rows = {r["key"]: r for r in json.loads(data)["cases"]}
    original = [r for r in config["documents"] if "reference_evidence" not in r]
    if set(rows) != {r["id"] for r in original} or len(rows) != len(original):
        raise ValueError("Receipt cohort membership mismatch")
    for item in original:
        rec = rows[item["id"]]
        if (rec["input"], rec["input_sha256"], rec["pdf"], rec["pdf_sha256"], rec["origin"]["engine"]) != (
                item["input"], item["source_sha256"], item["pdf"], item["pdf_sha256"], item["hancom"]):
            raise ValueError("Receipt and cohort disagree")


def verify_registered(config):
    import json
    def read_input(revision, path):
        from core import read_public_asset
        url = "https://raw.githubusercontent.com/edwardkim/rhwp/" + revision + "/" + quote(path)
        with urllib.request.urlopen(url, timeout=60) as response:
            return read_public_asset(response, path)

    verify_reference_aliases(config, read=read_input)
    docs = [d for d in config["documents"] if "reference_alias_of" not in d]
    verify_later_registered(d for d in docs if "reference_revision" in d)
    extra = [d for d in docs if "reference_evidence" in d and "reference_revision" not in d]
    if not extra:
        return
    base = "https://raw.githubusercontent.com/edwardkim/rhwp/" + config["corpus_sha"] + "/"
    def fetch(path):
        with urllib.request.urlopen(base + quote(path), timeout=60) as response:
            return json.load(response)
    registry = {d["sample"]: d for d in fetch(config["registry"])["references"]}
    sources = {path: fetch(path) for path in {d.get("measurement_evidence", d["reference_evidence"]) for d in extra}}
    for doc in extra:
        ref = registry[doc["input"]]
        keys = ("source_sha256", "pdf_sha256", "pdf", "pages")
        if (any(ref[k] != doc[k] for k in keys) or ref["provenance"] != "desktop_hancom_print"
                or ref["evidence"] != doc["reference_evidence"]):
            raise ValueError("Registered Print reference differs from measured scope")
        print_generation = doc.get("print_layout_generation")
        if "measurement_evidence" in doc:
            measured = [r for r in sources[doc["measurement_evidence"]]["results"]
                        if r["input"] == doc["input"] and r["reference_pdf"] == doc["pdf"]]
            if ({r["backend"] for r in measured} != {"native", "wasm"} or len(measured) != 2
                    or any(print_generation is not None and r.get("compat") != print_generation for r in measured)
                    or any((r["input_sha256"], r["pdf_sha256"], r["pages"], r["profile"]) !=
                           (doc["source_sha256"], doc["pdf_sha256"], doc["pages"], "print") for r in measured)):
                raise ValueError("Historical Print measurement disagrees with registered inputs")
            continue
        audit = [r for r in sources[ref["evidence"]] if r["hwp"] == doc["input"] and r["pdf"] == doc["pdf"]]
        if (len(audit) != 1 or audit[0]["input_sha256"] != doc["source_sha256"]
                or audit[0]["pdf_sha256"] != doc["pdf_sha256"] or audit[0]["input_matches_issue"] is not True
                or audit[0]["pdf_matches_issue"] is not True
                or (print_generation is not None and audit[0].get("compat") != print_generation)):
            raise ValueError("Historical input audit differs from registered Print reference")


def verify_self_contained_hwpx(data):
    """Verify the package used by aliases containing only internal text and shapes."""
    from io import BytesIO
    from xml.etree import ElementTree
    from zipfile import BadZipFile, ZipFile

    metadata = {"mimetype", "version.xml", "Preview/PrvText.txt", "Preview/PrvImage.png",
                "META-INF/container.rdf", "META-INF/container.xml", "META-INF/manifest.xml",
                "META-INF/rhwp-hwp5-origin"}
    required = {"mimetype", "Contents/content.hpf", "Contents/header.xml"}
    link_attributes = {"href", "src", "path", "target", "filepath", "filename", "link", "full-path"}
    dynamic_tags = {"fieldbegin", "fieldend", "hyperlink", "include", "script", "formobject",
                    "ole", "video", "linkedimage", "drawingobject"}
    try:
        with ZipFile(BytesIO(data)) as package:
            entries = package.namelist()
            members = set(entries)
            sections = {name for name in members if re.fullmatch(r"Contents/section[0-9]+[.]xml", name)}
            parts = sections | {"Contents/content.hpf", "Contents/header.xml", "settings.xml",
                                "META-INF/container.xml", "META-INF/manifest.xml"}
            if (len(entries) != len(members) or not required <= members or not sections
                    or members - parts - metadata
                    or package.read("mimetype") != b"application/hwp+zip"):
                raise ValueError("Unsupported HWPX alias package content")
            for path in parts & members:
                if package.getinfo(path).file_size > 2_000_000:
                    raise ValueError("HWPX alias part exceeds the admitted size")
                for node in ElementTree.fromstring(package.read(path)).iter():
                    if node.tag.rsplit("}", 1)[-1].lower() in dynamic_tags:
                        raise ValueError("HWPX alias has a dynamic print dependency")
                    for name, value in node.attrib.items():
                        if name.rsplit("}", 1)[-1].lower() in link_attributes and value and value not in members:
                            raise ValueError("HWPX alias has an external resource")
    except (BadZipFile, ElementTree.ParseError) as error:
        raise ValueError("Malformed HWPX alias package") from error


def verify_reference_aliases(config, *, read=None):
    """Bind an alias to an already verified reference and identical input conditions."""
    from archived_job_tables import SAMPLE16_ALIAS_POLICY, sample16_print_alias
    from indexed_print import checked_asset, relative
    import reviewed_print_aliases

    from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp

    excluded = {"id", "input", "reference_alias_of", "reference_alias_policy"}
    blank_hwp_streams = None
    source_docs = {r["id"]: r for r in config["documents"] if "reference_alias_of" not in r}
    for alias in config["documents"]:
        if "reference_alias_of" not in alias:
            continue
        original = source_docs.get(alias["reference_alias_of"])
        if original is None:
            raise ValueError("Missing independently verified original for the alias")
        if alias["input"] == original["input"]:
            raise ValueError("Alias must name a different pinned path")
        if {k: v for k, v in alias.items() if k not in excluded} != {
                k: v for k, v in original.items() if k not in {"id", "input"}}:
            raise ValueError("Alias changed the original input digest or Print conditions")
        policy = alias.get("reference_alias_policy")
        if policy is None:
            if Path(alias["input"]).name != Path(original["input"]).name:
                raise ValueError("Alias must use the same basename or a verified HWPX package")
            continue
        extensions = {"self-contained-hwpx-v1": ".hwpx", "self-contained-hwp-v1": ".hwp", SAMPLE16_ALIAS_POLICY: ".hwp"}
        if policy == reviewed_print_aliases.POLICY:
            if not reviewed_print_aliases.matches(alias["input"], original["input"],
                                                  alias["source_sha256"], alias["pdf_sha256"]):
                raise ValueError("Archive alias differs from the reviewed frozen pair")
            extensions[policy] = Path(original["input"]).suffix
        if policy not in extensions or read is None:
            raise ValueError("Missing self-contained alias verification")
        pinned = config["corpus_sha"]
        source_path = relative(original["input"], {extensions[policy]})
        alias_path = relative(alias["input"], {extensions[policy]})
        source_bytes = checked_asset(read, pinned, source_path, original["source_sha256"])
        alias_bytes = checked_asset(read, pinned, alias_path, alias["source_sha256"])
        if alias_bytes != source_bytes:
            raise ValueError("Alias bytes differ from the Print input")
        if policy == reviewed_print_aliases.POLICY:
            from archived_job_tables import verify_archived_table_job
            evidence = checked_asset(read, original["reference_revision"], original["reference_evidence"],
                                     original["reference_evidence_sha256"])
            verify_archived_table_job(original, evidence, read)
            continue
        if policy == SAMPLE16_ALIAS_POLICY:
            if not sample16_print_alias(original.get("reference_evidence"), alias_path, source_path, alias["source_sha256"]):
                raise ValueError("This fixed sample16 alias differs from the reviewed HWP source")
            continue
        if policy == "self-contained-hwpx-v1":
            verify_self_contained_hwpx(alias_bytes)
            continue
        if blank_hwp_streams is None:
            blank_hwp_streams = {stream: read(pinned, "src/parser/hwpx/blank2010_assets/" + filename)
                                 for stream, filename in BLANK_STREAMS.items()}
        verify_self_contained_hwp(alias_bytes, blank_hwp_streams)


def verify_archived_print(doc, archive):
    """Validate the paired Print record and content control in the official archive."""
    if doc["reference_archive"] != "official-print-references-v1":
        raise ValueError("Unknown archived Print record format")
    matches = [row for row in archive["references"]
               if (row["input"], row["input_sha256"], row["pdf"], row["pdf_sha256"], row["pages"])
               == (doc["input"], doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["pages"])]
    if len(matches) != 1:
        raise ValueError("Archived Print record differs from the pinned measurement input")
    record = matches[0]
    receipt = record["receipt"]
    job_id, version = receipt.get("job_id"), receipt.get("hancom_version")
    if (not isinstance(job_id, str)
            or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", job_id)
            or not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", version)
            or receipt.get("engine") != doc["hancom"] or doc["hancom"] != "2024"
            or doc.get("compat") != "2024"
            or type(receipt.get("pdf_print_method")) is not int or receipt["pdf_print_method"] != 0
            or receipt.get("pdf_output_mode") != "frame_print_to_pdf_ex_one_up"
            or receipt.get("input_preprocess") != "none"
            or type(receipt.get("pdf_page_count")) is not int
            or receipt["pdf_page_count"] != doc["pages"]):
        raise ValueError("Archived Print job conditions differ")
    controls = [row for row in archive["independent_print_content_control"]
                if row["document"] == record["key"]]
    expected = (doc["pages"], doc["pages"], doc["pages"], [])
    if (len(controls) != 1 or tuple(controls[0].get(key) for key in
            ("prior_pages", "new_pages", "matched_text_pages", "print_text_differences")) != expected):
        raise ValueError("Archived Print content control differs")


def verify_mcp_hwpx_print(doc, archive):
    """Check the original HWPX, independent Print job and layout compatibility."""
    if doc["reference_archive"] == "visual-print-evidence-v1":
        row = archive["print"]
        if (row.get("input") != doc["input"] or archive.get("compat") != doc["compat"]
                or doc["compat"] != "2022" or doc["hancom"] != "2020"):
            raise ValueError("Archived Print source path or compatibility profile differs")
        build, mode = "11.0.0.9136", "hancom2020_pdf_driver_one_up"
    else:
        matches = [row for row in archive["records"] if row.get("input") == doc["input"]]
        if len(matches) != 1:
            raise ValueError("Expected one archived Print job for the source path")
        row = matches[0]
        version = row.get("hwpx_version") or {}
        if (doc["hancom"] != "2024" or doc["compat"] != "2024"
                or not version.get("appVersion", "").startswith("13, ")
                or row.get("backend") != "hwp-managed-direct-dll-host"):
            raise ValueError("Archived HWPX Print build or compatibility profile differs")
        build, mode = "13.0.0.3901", "frame_print_to_pdf_ex_one_up"
    if (not doc["input"].endswith(".hwpx") or row.get("input_sha256") != doc["source_sha256"]
            or row.get("pdf") != doc["pdf"] or row.get("pdf_sha256") != doc["pdf_sha256"]
            or type(row.get("pages")) is not int or row["pages"] != doc["pages"]):
        raise ValueError("Archived HWPX or PDF differs from the pinned measurement input")
    from linked_print import verify_hwpx_job
    verify_hwpx_job(row, row.get("job_id"), doc["hancom"], build, mode)


def verify_manual_print(doc, archive):
    """Match the reviewed Windows Print attestation to its exact input and PDF."""
    matches = [row for row in archive["documents"] if row["input"]["path"] == doc["input"]]
    if len(matches) != 1:
        raise ValueError("Expected one attested manual Print for the input")
    row = matches[0]
    ref = row["reference_print"]
    if ((row["input"]["sha256"], ref["path"], ref["sha256"], row["pages"], row["layout_generation"])
            != (doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["pages"], doc["compat"])):
        raise ValueError("Manual Print differs from the pinned measurement input")
    # The archive also describes a reused 2020 job. Only the explicit desktop
    # attestation below identifies the reviewed manual Print workflow.
    if (ref.get("origin") != "사용자가 win10-ted에서 산출한 한컴 2024 Hancom PDF Print 제공"
            or ref.get("creator") != "Hwp 2024 13.0.0.3901" or ref.get("producer") != "Hancom PDF 1.3.0.550"
            or doc["hancom"] != "2024" or doc["compat"] != "2024"):
        raise ValueError("Manual Print conditions differ")



def verify_operator_print_set(doc, raw, read):
    """Verify the seven retained Windows prints covered by the operator's settings confirmation."""
    import json
    import pypdfium2
    from indexed_print import checked_asset, layout_source, relative

    archive = json.loads(raw)
    confirmation = archive["printSettingsConfirmation"]
    settings = {"horizontalPercent": 100, "verticalPercent": 100, "pagesPerSheet": 1,
                "paper": "original paper", "pageRange": "all pages",
                "evidence": "Explicit print-operator attestation in the user conversation",
                "scope": "All seven files in files, including the preserved table HWP reprint"}
    if (doc["hancom"] != "2020" or archive["product"] != "Hancom Office 2020"
            or archive["version"] != "11.0.0.9166" or archive["producer"] != "Hancom PDF 1.3.0.550"
            or archive["os"] != "Windows" or archive["outputRoute"] != "Print PDF"
            or archive["explicit100PercentScale"] != "confirmed-by-print-operator"
            or any(type(confirmation.get(k)) is not type(v) or confirmation[k] != v for k, v in settings.items())):
        raise ValueError("Manual Print settings differ from the operator's confirmation")

    rows = archive["files"]
    if len(rows) != 7 or any(len({r[k] for r in rows}) != len(rows) for k in ("input", "pdf")):
        raise ValueError("Manual Print list differs from the seven individually identified outputs")
    matches = [r for r in rows if r["input"] == relative(doc["input"], {".hwp", ".hwpx"})]
    if len(matches) != 1:
        raise ValueError("Manual Print list does not identify this source")
    row = matches[0]
    if (row["pdf"] != relative(doc["pdf"], {".pdf"}) or row["inputSha256"] != doc["source_sha256"]
            or row["pdfSha256"] != doc["pdf_sha256"] or doc["pages"] != 1
            or row["inputPageCount"] != 1 or row["pdfPages"] != 1 or not row["printTimestampUtc"]):
        raise ValueError("Manual Print pair differs from the retained output")
    source = checked_asset(read, doc["reference_revision"], doc["input"], doc["source_sha256"])
    reference = checked_asset(read, doc["reference_revision"], doc["pdf"], doc["pdf_sha256"])
    if (len(source) != row["inputBytes"] or len(reference) != row["pdfBytes"]
            or layout_source(source, doc) != doc["compat"]):
        raise ValueError("Manual Print source layout or retained byte count differs")
    with pypdfium2.PdfDocument(reference) as pdf:
        meta = pdf.get_metadata_dict()
        if (len(pdf) != doc["pages"] or list(pdf[0].get_size()) != archive["pageGeometryPoints"]
                or archive["pageGeometryPoints"] != [595, 841]
                or meta.get("Creator") != "Hwp 2020 11.0.0.9166" or meta.get("Producer") != archive["producer"]):
            raise ValueError("Manual Print PDF producer, geometry or page count differs")


def verify_manual_2022(doc, note, read):
    """Verify the manual Print statement, both held files and the product recorded inside the PDF."""
    import csv
    from io import StringIO
    import pypdfium2
    from indexed_print import layout_source

    condition = "한/글 2022(12.0.0.4547) 파일 → 인쇄 → Hancom PDF(한 쪽씩)"
    pairing = f'입력 `{doc["input"]}`; 독립 Print `{doc["pdf"]}`.\n//! 전체 {doc["pages"]}쪽,'
    text = note.decode("utf-8")
    if (condition not in text or text.count(pairing) != 1 or doc["hancom"] != "2022"):
        raise ValueError("Manual Print output does not match the reviewed one-up reference")
    revision = doc["reference_revision"]
    table = read(revision, doc["integrity_table"])
    if digest(table) != doc["integrity_sha256"]:
        raise ValueError("Manual Print integrity table changed")
    rows = list(csv.DictReader(StringIO(table.decode("utf-8")), delimiter="\t"))
    for key, role, sha in (("input", "input", doc["source_sha256"]), ("pdf", "pdf", doc["pdf_sha256"])):
        records = [row for row in rows if row["path"] == doc[key] and role in row["roles"].split(",")
                   and str(doc["upstream_pr"]) in row["prs"].split(",")]
        data = read(revision, doc[key])
        if (len(records) != 1 or records[0]["HEAD_content"] != "일치" or records[0]["sha256"] != sha
                or records[0]["bytes"] != str(len(data)) or digest(data) != sha):
            raise ValueError("Manual Print file differs from the integrity table")
        if key == "input":
            if layout_source(data, doc) != doc["compat"]:
                raise ValueError("Manual Print input layout differs")
        else:
            with pypdfium2.PdfDocument(data) as pdf:
                metadata = pdf.get_metadata_dict()
                if (metadata.get("Creator") != "Hwp 2022 12.0.0.4547" or len(pdf) != doc["pages"]
                        or metadata.get("Producer") != "Hancom PDF 1.3.0.547"):
                    raise ValueError("Manual Print PDF producer or page count differs")


def verify_documented_print_table(doc, table, read):
    """Link the archived Print row to its document-specific attestation and held output."""
    from csv import DictReader
    from io import StringIO
    import posixpath
    from pathlib import PurePosixPath

    note_path = PurePosixPath(doc["print_note"])
    note = read(doc["reference_revision"], doc["print_note"])
    body = note.decode("utf-8")
    conditions = "한컴2020 runtime11.0.0.9136/PrintMethod0/1-up/input_preprocess none"
    if (digest(note) != doc["print_note_sha256"] or conditions not in body
            or doc["hancom"] != "2020" or doc["compat"] != "2022"
            or PurePosixPath(doc["input"]).parent != note_path.parent):
        raise ValueError("Archived Print conditions differ from the reviewed note")

    rows = [row for row in DictReader(StringIO(table.decode("utf-8")), delimiter="\t")
            if row["input"] == doc["input"]]
    if len(rows) != 1:
        raise ValueError("Expected one Print row for this exact input path")
    row = rows[0]
    pdf = PurePosixPath(doc["reference_evidence"]).parent / row["pdf"]
    if (str(pdf) != doc["pdf"] or row["input_sha256"] != doc["source_sha256"]
            or row["pdf_sha256"] != doc["pdf_sha256"] or row["pages"] != str(doc["pages"])
            or row["job_status"] != "succeeded" or row["input_integrity"] != "matched"
            or row["engine"] != doc["hancom"] or row["print_method"] != "0"
            or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", row["job_id"])):
        raise ValueError("Archived Print row differs from the measurement input")
    name = PurePosixPath(doc["input"]).name
    link = posixpath.relpath(doc["pdf"], str(note_path.parent))
    attestation = (f"| [{name}]({name}) | `{row['input_sha256']}` | [{pdf.name}]({link}) "
                   f"| {row['pages']} | `{row['job_id']}` |")
    if body.splitlines().count(attestation) != 1:
        raise ValueError("Missing matching Print job in the reviewed note")


def verify_style_delete_print(doc, raw):
    """Check the six edited originals against their documented one-up Print jobs."""
    import posixpath
    from pathlib import PurePosixPath

    note = PurePosixPath(doc["reference_evidence"])
    source, pdf = PurePosixPath(doc["input"]), PurePosixPath(doc["pdf"])
    text = raw.decode("utf-8")
    conditions = ("6개 입력의 같은 바이트를 실제 한컴2020 runtime11.0.0.9136에서 PrintMethod0/1-up/\n"
                  "`hancom2020_pdf_driver_one_up`/input_preprocess none으로 출력했다.")
    if (conditions not in text or doc["hancom"] != "2020" or source.parent != note.parent
            or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", doc["job_id"])):
        raise ValueError("Edited original does not match the documented Print conditions")
    header = "| 편집 저장본 | 입력 SHA256 | 같은 입력의 독립 Print | PDF SHA256 | job |"
    before, separator, after = text.partition(header + "\n")
    if not separator or conditions not in before:
        raise ValueError("Missing independent Print job table")
    rows = after.split("\n\n", 1)[0].splitlines()[1:]
    link = posixpath.relpath(str(pdf), str(note.parent))
    expected = (f"| [{source.name}]({source.name}) | `{doc['source_sha256']}` | [{pdf.name}]({link}) "
                f"| `{doc['pdf_sha256']}` | `{doc['job_id']}` |")
    source_link = f"| [{source.name}]({source.name}) |"
    job_cell = f"| `{doc['job_id']}` |"
    if (len(rows) != 6 or [r for r in rows if r.startswith(source_link)] != [expected]
            or sum(r.endswith(job_cell) for r in rows) != 1):
        raise ValueError("No unique matching source, PDF and job in the Print table")


def verify_later_registered(documents):
    import json
    from functools import lru_cache

    items = list(documents)
    if not items:
        return
    from registered_print_queue import REGISTRY, explicit_print, fetch, reviewed_print_note

    @lru_cache(maxsize=None)
    def registry(revision):
        return {r["sample"]: r for r in json.loads(fetch(revision, REGISTRY))["references"]}

    evidence = lru_cache(maxsize=None)(fetch)
    for doc in items:
        revision = doc["reference_revision"]
        if doc.get("reference_archive", "").startswith("indexed-"):
            from indexed_print import verify_indexed
            verify_indexed(doc, evidence)
            continue
        if "reference_archive" in doc:
            raw = evidence(revision, doc["reference_evidence"])
            if digest(raw) != doc["reference_evidence_sha256"]:
                raise ValueError("Archived Print evidence differs from the pinned evidence")
            if doc["reference_archive"] == "linked-print-layout-rows-v1":
                from archived_print_leads import verify_layout_row
                verify_layout_row(doc, json.loads(raw))
                continue
            if doc["reference_archive"] == "grouped-hwpx-print-v1":
                from preserved_print import verify_grouped_hwpx_print
                verify_grouped_hwpx_print(doc, raw, evidence)
            elif doc["reference_archive"] == "preserved-input-print-v1":
                from preserved_print import verify_preserved_print
                verify_preserved_print(doc, raw, evidence)
            elif doc["reference_archive"] == "original-hwp3-mixed-jobs-v1":
                from archived_print_leads import verify_mixed_hwp3_print
                verify_mixed_hwp3_print(doc, json.loads(raw), evidence)
            elif doc["reference_archive"] == "pr7657-style-delete-print-v1":
                verify_style_delete_print(doc, raw)
            elif doc["reference_archive"] == "attested-original-print-jobs-v1":
                from preserved_print import verify_original_print_jobs
                verify_original_print_jobs(doc, json.loads(raw), evidence)
            elif doc["reference_archive"] == "archived-desktop-job-table-v1":
                from archived_job_tables import verify_archived_table_job
                verify_archived_table_job(doc, raw, evidence)
            elif doc["reference_archive"] == "archived-original-hwpx-job-v1":
                from archived_hwpx_job import verify_archived_hwpx_job
                verify_archived_hwpx_job(doc, raw, evidence)
            elif doc["reference_archive"] == "documented-print-table-v1":
                verify_documented_print_table(doc, raw, evidence)
            elif doc["reference_archive"] in {"reviewed-desktop-table-v1", "reviewed-desktop-download-v1", "reviewed-desktop-saved-table-v1"}:
                from reviewed_print_jobs import verify_reviewed_job
                verify_reviewed_job(doc, raw, evidence)
            elif doc["reference_archive"] == "same-input-review-print-v1":
                from linked_print import verify_same_input_review
                verify_same_input_review(doc, raw, evidence)
            elif doc["reference_archive"] in {"original-desktop-control-pairs-v1", "original-desktop-stored-guide-v1",
                                              "original-desktop-profile-files-v1"}:
                from linked_print import verify_original_desktop_print
                verify_original_desktop_print(doc, raw, evidence)
            elif doc["reference_archive"] in {"reviewed-independent-reprint-v1", "reviewed-one-up-record-v1"}:
                from linked_print import verify_reviewed_one_up
                verify_reviewed_one_up(doc, raw, evidence)
            elif doc["reference_archive"] == "linked-print-case-result-v1":
                from linked_print import verify_terminal_case
                verify_terminal_case(doc, raw)
            elif doc["reference_archive"] == "linked-print-file-objects-v1":
                from linked_print import verify_print_file_objects
                verify_print_file_objects(doc, json.loads(raw))
            elif doc["reference_archive"] == "linked-print-path-table-v1":
                from linked_print import verify_path_print_table
                verify_path_print_table(doc, raw)
            elif doc["reference_archive"] == "documented-hwp3-print-v1":
                from preserved_print import verify_archived_hwp3
                verify_archived_hwp3(doc, raw, evidence)
            elif doc["reference_archive"] == "linked-print-fixture-note-v1":
                from preserved_print import verify_fixture_print_note
                verify_fixture_print_note(doc, raw)
            elif doc["reference_archive"] == "operator-confirmed-print-set-v1":
                verify_operator_print_set(doc, raw, evidence)
            elif doc["reference_archive"] == "documented-manual-2022-v1":
                verify_manual_2022(doc, raw, evidence)
            elif doc["reference_archive"] == "linked-print-fixture-copy-v1":
                from copied_api_print import verify_fixture_copy
                verify_fixture_copy(doc, raw, evidence)
            elif doc["reference_archive"] == "copied-api-print-v1":
                from copied_api_print import verify_copied_api_print
                verify_copied_api_print(doc, raw, evidence)
            elif doc["reference_archive"] == "refreshed-frame-print-v1":
                from preserved_print import verify_refreshed_frame_print
                verify_refreshed_frame_print(doc, raw, evidence)
            elif doc["reference_archive"] == "reviewed-manual-print-v1":
                verify_manual_print(doc, json.loads(raw))
            elif doc["reference_archive"] in ("mcp-print-references-v1", "visual-print-evidence-v1"):
                verify_mcp_hwpx_print(doc, json.loads(raw))
            elif doc["reference_archive"] == "linked-print-counter-table-v1":
                from linked_print import verify_counter_print
                verify_counter_print(doc, raw)
            elif doc["reference_archive"] == "linked-print-output-digests-v1":
                from linked_print import verify_output_digests
                verify_output_digests(doc, json.loads(raw))
            elif doc["reference_archive"].startswith("linked-print-"):
                from linked_print import verify_linked_print
                verify_linked_print(doc, raw, evidence)
            else:
                verify_archived_print(doc, json.loads(raw))
            continue
        ref = registry(revision)[doc["input"]]
        if (ref["provenance"] != "desktop_hancom_print"
                or any(ref[k] != doc[k] for k in ("source_sha256", "pdf", "pdf_sha256", "pages"))
                or ref["evidence"] != doc["reference_evidence"]):
            raise ValueError("Later registration differs from the pinned measurement input")
        raw = evidence(revision, ref["evidence"])
        if digest(raw) != doc["reference_evidence_sha256"]:
            raise ValueError("Later Print evidence differs from the pinned evidence")
        if "print_note" in doc:
            reviewed = reviewed_print_note(revision, ref, evidence)
            actual = ((reviewed[0], reviewed[1]) if reviewed and all(doc.get(k) == v for k, v in reviewed[2].items())
                      else None)
        else:
            actual = explicit_print(ref, json.loads(raw))
        if actual != (doc["hancom"], doc["compat"]):
            raise ValueError("Later Print measurement conditions differ")


def stage_identity(config):
    return {"engine_sha": config["engine_sha"], "protocol": PROTOCOL,
            "cohort_sha256": digest(canonical(config)), "producer_sha": os.environ["GITHUB_SHA"],
            "run_id": int(os.environ["GITHUB_RUN_ID"]), "attempt": int(os.environ["GITHUB_RUN_ATTEMPT"])}


def pilot_build(record, config):
    expected = {"stage": "pilot", **stage_identity(config)}
    if any(record.get(key) != value for key, value in expected.items()):
        return None
    result = record["measurement"]
    if any(result["backends"][backend]["status"] != "complete" for backend in BACKENDS):
        return None
    return result["build_sha256"]


def checkpoint_documents(docs):
    # Deliberately leave large documents for the ongoing expanded job.
    return [d for d in docs[1:] if 1 <= d["pages"] <= 4][:4]


def validate_expanded_checkpoint(record, docs, config):
    expected = {"stage": "expanded", **stage_identity(config)}
    if not isinstance(record, dict) or any(record.get(key) != value for key, value in expected.items()) or not docs:
        raise ValueError("Checkpoint identity or scope differs")
    measurement = validate_measurement(record["measurement"], docs)
    ids = {row["id"] for row in docs}
    for backend in BACKENDS:
        value = measurement["backends"][backend]
        if (value["status"] != "partial" or value["exit_code"] not in (0, 1)
                or {row["id"] for row in value["documents"]} != ids
                or any(row["status"] != "complete" or row["pdf_pages"] != row["rendered_pages"]
                       for row in value["documents"])):
            raise ValueError("Expanded checkpoint lacks complete paired observations")
    return record


def checkpoint_identity(record):
    return {"runner": digest(Path("/proc/sys/kernel/random/boot_id").read_bytes()),
            "record": digest(canonical(record))}


def local_checkpoint(output, docs, config):
    try:
        record = read_json(output / "checkpoints" / "expanded.json")
        if read_json(output / "expanded-checkpoint" / "checkpoint-local.json") == checkpoint_identity(record):
            return validate_expanded_checkpoint(record, checkpoint_documents(docs), config)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def materialize(config, docs, corpus):
    """Verify held source bytes, layout and independent PDF page counts on each measurement runner."""
    import pypdfium2
    write_json(corpus / "manifest.json", {"schema_version": 1, "documents": docs})
    adapter.materialize(corpus, docs)
    by_id = {row["id"]: row for row in config["documents"]}
    for doc in docs:
        archive = by_id[doc["id"]].get("reference_archive", "")
        if (archive.startswith(("indexed-", "linked-print-"))
                or archive in {"preserved-input-print-v1", "pr7657-style-delete-print-v1", "grouped-hwpx-print-v1"}):
            from indexed_print import layout_source
            registered = by_id[doc["id"]]
            if layout_source((corpus / doc["document"]["path"]).read_bytes(), registered) != registered.get("compat", "2022"):
                raise ValueError("Registered saved layout lane differs from held input")
        with pypdfium2.PdfDocument(str(corpus / doc["golden"]["path"])) as pdf:
            if len(pdf) != doc["pages"]:
                raise ValueError("Independent PDF page count mismatch")


def measure(upstream, output, stage, config=None, early_checkpoint=False):
    config, docs = contract(config)
    cached = local_checkpoint(output, docs, config) if stage == "expanded" and not early_checkpoint else None
    if early_checkpoint:
        docs = checkpoint_documents(docs)
        if not docs:
            return
    else:
        docs = docs[:1] if stage == "pilot" else docs[1:]
    verify_receipt(config)
    verify_registered(config)
    corpus = output / "corpus"
    materialize(config, docs, corpus)
    pilot = output / "numeric" / "pilot.json"
    prepared = None
    if cached:
        prepared = cached["measurement"]["build_sha256"]
    elif stage == "expanded" and pilot.is_file():
        prepared = pilot_build(read_json(pilot), config)
    directory = output / ("expanded-checkpoint" if early_checkpoint else stage)
    checkpoint_work = output / "expanded-checkpoint" / "private"
    reused_documents = set()
    checkpoint = (cached, checkpoint_work, reused_documents) if cached else None
    result = adapter.run(upstream, corpus, directory / "result.json", config["engine_sha"],
                         prepared_build=prepared, checkpoint=checkpoint, sweep_timeout=150 if early_checkpoint else 3600)
    validate_measurement(result, docs)
    artifacts = {}
    for backend in BACKENDS:
        for row in result["backends"][backend]["documents"]:
            if row["scores"]:
                work = checkpoint_work if (backend, row["id"]) in reused_documents else directory / "private"
                artifacts[backend + "/" + row["id"]], _ = adapter.document_evidence(work, backend, row["id"])
    record = {"stage": stage, **stage_identity(config), "measurement": result, "artifacts": artifacts}
    if early_checkpoint:
        if any(result["backends"][b]["status"] != "complete" for b in BACKENDS):
            print("Early expanded slice did not complete. It remains scheduled in the expanded stage.")
            return
        for backend in BACKENDS:
            result["backends"][backend]["status"] = "partial"
        validate_expanded_checkpoint(record, docs, config)
        write_json(output / "expanded-checkpoint" / "checkpoint-local.json", checkpoint_identity(record))
        write_json(output / "checkpoints" / "expanded.json", record)
        print(f"Early expanded checkpoint verified {len(docs)} paired documents as partial Track evidence.")
        return
    write_json(output / "numeric" / (stage + ".json"), record)
    print("COHORT_RECORD " + canonical(record).decode(), flush=True)
    if any(result["backends"][backend]["status"] != "complete" for backend in BACKENDS):
        raise SystemExit("Incomplete renderer coverage; numeric rows retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("stage", choices=("pilot", "expanded"))
    args = parser.parse_args()
    measure(args.upstream.resolve(), args.output.resolve(), args.stage)
