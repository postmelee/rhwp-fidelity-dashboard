"""Verify the independent Prints and identical frozen HWPX copy retained for Task1749."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from xml.etree import ElementTree
from zipfile import ZipFile

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source, save_version_metadata
from recovered_print_tables import verify_content


HWP = "samples/task1749/saved_bounds_cumulative_page_break.hwp"
HWPX = HWP + "x"
ALIAS = "mydocs/pr/assets/issue7445/saved_bounds_cumulative_page_break.hwpx"
HWP_PDF = "pdf/task1749/saved_bounds_cumulative_page_break-hwp-2020.pdf"
HWPX_PDF = "pdf/task1749/saved_bounds_cumulative_page_break-hwpx-2020.pdf"
HWP_REPORT = "mydocs/pr/assets/planet6897_followup_20261011/qualified-print-d80593/README.md"
HWPX_REPORT = "mydocs/pr/assets/planet6897_green_20261002/savedbounds1749_reflow_validation.json"
HWP_LINK = "05346de71d91d5ac64d5af37cdaf56cd9bb32a8cfcbfeab839c8a7f495bc8c78"
HWP_FIELD = "9138b8bde422e1d0726ee40c37518c993285b2c50be0175dfefd98b600e5c8c4"
HWPX_FIELDS = (
    "f267d6f6ff46840e646b0e1a285b257bf6d0e64543068217f76b9ce6020eb74b",
    "70ef09fd1a8de7687d091bc588e92fde1d69a3870d2b8baa8d01ea3bbed4378d",
)
UNKNOWN = "not recorded"


def matches(report, source):
    return (report == HWP_REPORT and source == HWP) or (report == HWPX_REPORT and source in {HWPX, ALIAS})


def check_hwpx(original):
    verify_content(original)
    with ZipFile(BytesIO(original)) as package:
        fields, links = [], []
        for name in package.namelist():
            if not name.endswith((".xml", ".hpf", ".rdf", ".rels")):
                continue
            for node in ElementTree.fromstring(package.read(name)).iter():
                tag = node.tag.rsplit("}", 1)[-1].lower()
                if "field" in tag:
                    fields.append(sha256(ElementTree.tostring(node)).hexdigest())
                if tag == "linkinfo":
                    links.append((node.get("path"), len(node)))
                if tag in {"ole", "externaldata", "relationship", "usershapes", "hyperlink"}:
                    raise ValueError("Unexpected external or embedded control in the archived Task1749 HWPX")
        if (tuple(fields) != HWPX_FIELDS or links != [("", 0)]
                or sum(name.startswith("BinData/") for name in package.namelist()) != 1):
            raise ValueError("The archived Task1749 local field or resource differs")


def verify_print(doc, raw, read):
    import olefile
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown Task1749 Print archive")
    binary = source == HWP
    pdf_path, layout = (HWP_PDF, "2024") if binary else (HWPX_PDF, "2022")
    if ((doc["pdf"], doc["compat"], doc["hancom"], doc["pages"]) != (pdf_path, layout, "2020", 5)
            or any(doc[field] != UNKNOWN for field in ("hancom_version", "print_method", "print_mode", "input_preprocess"))):
        raise ValueError("The archived Task1749 Print conditions differ")
    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, doc["source_sha256"])
    pdf = checked_asset(read, revision, pdf_path, doc["pdf_sha256"])
    if len(pdf) != doc["pdf_bytes"]:
        raise ValueError("The original Task1749 PDF byte count differs")

    if binary:
        section = raw.decode().split("### task1749-original-hwp", 1)[1].split("###", 1)[0]
        value = (f"- 입력: `{source}` / SHA-256 `{doc['source_sha256']}`",
                 f"- 독립 한컴 Print: `{pdf_path}` / SHA-256 `{doc['pdf_sha256']}`")
        if not all(item in section for item in value) or layout_source(original, doc) != layout:
            raise ValueError("The HWP and independent Print hashes or layout differ")
        with closing(olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT)) as hwp:
            link = hwp.openstream("DocOptions/_LinkDoc").read(525)
        if len(link) != 524 or link[:2] != bytes(2) or sha256(link).hexdigest() != HWP_LINK:
            raise ValueError("The HWP local link record differs")
        stock = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{name}")
                 for stream, name in BLANK_STREAMS.items()}
        stock["DocOptions/_LinkDoc"] = link
        verify_self_contained_hwp(original, stock, local_field_sha256=HWP_FIELD)
    else:
        evidence = json.loads(raw)
        recorded = evidence["pdf_provenance"]
        if (evidence["source"], evidence["source_sha256"], evidence["canonical_pdf"], evidence["pdf_sha256"],
            recorded["engine"], recorded["pages"]) != (HWPX, doc["source_sha256"], pdf_path, doc["pdf_sha256"], "2020", 5):
            raise ValueError("The archived HWPX and independent Print hashes differ")
        if recorded["job_id"] != "d8b8659f-76ec-4ab7-b889-2f9eb044a4c8":
            raise ValueError("The archived HWPX job has changed")
        old_major = save_version_metadata(original, ".hwpx")[1]
        if old_major != "11" or original != checked_asset(read, revision, HWPX, doc["source_sha256"]):
            raise ValueError("The HWPX must use the recorded pre-2024 layout and exact original bytes")
        if source == ALIAS:
            note = read(revision, "samples/task1749/README.md").decode()
            if f"(../../{ALIAS})에 바이트 동일하게 이동" not in note:
                raise ValueError("The relocated HWPX was not attested as the same original bytes")
        check_hwpx(original)

    with pypdfium2.PdfDocument(pdf) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
            5, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"
        ):
            raise ValueError("The Task1749 independent Print product or physical page count differs")
