"""Verify archived one-up Prints of the closed legacy-chart HWPX fixtures."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
from struct import unpack_from
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import MODES, checked_asset, layout_source
from recovered_print_tables import verify_content


ROOT = "mydocs/pr/assets/legacy_chart_physical_layout_20261020"
REPORT = f"{ROOT}/README.md"
ORIGINAL = "samples/hwpx/143E433F503322BD33.hwpx"
ROW = re.compile(
    r"^\| ([\w.-]+) \| `([^`]+\.hwpx)` \| `([a-f0-9]{64})` \| "
    r"`([^`]+\.pdf)` \| `([a-f0-9]{64})` \|$"
)
UNKNOWN = "not recorded"
# The two saved field encodings contain three local SUMs and one internal bookmark link.
LOCAL_FIELDS = frozenset({
    "a022eb79b24c00e3062884b02e2e66096cc83c1f48d551623da76d0692bea8a2",
    "a0070953744b695d5675d433cc35fbaa397e46d6d432dc92c32a6fb78f58162c",
})


def matches(report, path):
    return report == REPORT and (
        path == ORIGINAL or re.fullmatch(re.escape(ROOT) + r"/inputs/pension-[a-z0-9.-]+\.hwpx", path) is not None
    )


def field_tree(node):
    return (node.tag, sorted(node.attrib.items()), (node.text or "").strip(),
            [field_tree(child) for child in node])


def check_resources(source, *, field_encodings=LOCAL_FIELDS):
    import olefile

    verify_content(source)
    with ZipFile(BytesIO(source)) as archive:
        ole_path, = [member for member in archive.namelist() if member.lower().endswith(".ole")]
        if PurePosixPath(ole_path).parent.as_posix() != "BinData":
            raise ValueError("The archived chart object is not in the embedded resources")
        ole_name = PurePosixPath(ole_path).stem
        controls, links, fields = [], [], []
        for member in archive.namelist():
            if not member.lower().endswith((".xml", ".hpf", ".rdf", ".rels")):
                continue
            for node in ElementTree.fromstring(archive.read(member)).iter():
                tag = node.tag.rsplit("}", 1)[-1].lower()
                if tag == "ole":
                    controls.append((node.get("binaryItemIDRef"), node.get("href"), node.get("hasMoniker")))
                elif tag in {"fieldbegin", "fieldend"} and member == "Contents/section0.xml":
                    fields.append(field_tree(node))
                elif tag == "linkinfo":
                    if len(node) or (node.text or "").strip() or node.attrib.keys() - {"path", "pageInherit", "footnoteInherit"}:
                        raise ValueError("The archive has an unreviewed linked-document record")
                    links.append(node.get("path"))
                elif ("field" in tag or "hyperlink" in tag or tag in {"externaldata", "relationship", "usershapes"}
                      or any(key.rsplit("}", 1)[-1].lower() in {"documentpath", "externalpath"} and value
                             for key, value in node.attrib.items())):
                    raise ValueError("The archive contains a path-dependent field or external resource")
        if controls != [(ole_name, "", "0")] or links != [""]:
            raise ValueError("The chart must be local and embedded with an empty document link")
        field_digest = sha256(json.dumps(fields, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
        if field_digest not in field_encodings:
            raise ValueError("The archived local formulas and bookmark link differ")
        payload = archive.read(ole_path)
        if not olefile.isOleFile(BytesIO(payload)) and unpack_from("<I", payload)[0] == len(payload) - 4:
            payload = payload[4:]
        with closing(olefile.OleFileIO(BytesIO(payload), raise_defects=olefile.DEFECT_INCORRECT)) as storage:
            if storage.listdir() != [["Contents"]]:
                raise ValueError("The legacy chart has an unreviewed OLE stream")


def verify_print(doc, raw, read):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unknown legacy-chart HWPX archive")
    note = raw.decode()
    if "MCP engine 2020의 PrintMethod 0 1-up" not in note:
        raise ValueError("The archive must attest that the PDF was made by one-up Hancom Print")
    rows = [match.groups() for line in note.splitlines() if (match := ROW.fullmatch(line)) and match[2] == source]
    (label, _, source_sha, pdf, pdf_sha), = rows
    if pdf != f"{ROOT}/pdf/{label}.pdf":
        raise ValueError("The archive row names a different Print PDF")
    expected = (source_sha, pdf, pdf_sha, 1, "2020", UNKNOWN, MODES["2020"][1], 0, UNKNOWN, "2022")
    fields = ("source_sha256", "pdf", "pdf_sha256", "pages", "hancom", "hancom_version", "print_mode", "print_method",
              "input_preprocess", "compat")
    if tuple(doc[field] for field in fields) != expected or type(doc["print_method"]) is not int or "job_id" in doc:
        raise ValueError("The archived original, PDF, and Print conditions differ")
    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, source_sha)
    output = checked_asset(read, revision, pdf, pdf_sha)
    if layout_source(original, doc) != "2022" or len(output) != doc["pdf_bytes"]:
        raise ValueError("The HWPX layout or PDF size differs")
    check_resources(original)
    with pypdfium2.PdfDocument(output) as printed:
        if (len(printed) != 1 or printed.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or not re.fullmatch(r"Hwp 2020 (?:[0-9]+\.){3}[0-9]+", printed.get_metadata_value("Creator"))):
            raise ValueError("Unexpected Hancom Print metadata or page count")
        with closing(printed[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() != 0:
                raise ValueError("The archived Print must retain the entire A4 page")
