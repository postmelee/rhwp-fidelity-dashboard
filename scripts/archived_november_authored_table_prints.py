"""Verify the exact independent Prints of six authored table controls."""

from contextlib import closing
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from archived_equation_saved_prints import physical_sheet
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source

DIRECTORY = "mydocs/pr/assets/planet6897_20261103"
REPORT = f"{DIRECTORY}/visual-reproduction.md"
INTEGRITY = f"{DIRECTORY}/input-integrity.tsv"
UNKNOWN = "not recorded"
PRODUCT = "Hancom PDF 1.3.0.550"
RECORDS = {f"samples/{name}.hwpx": (pr, f"pdf/{name}-2020.pdf", pages) for name, pr, pages in (
    ("issue8470/vertical_fit", 8475, 5),
    ("issue8470/vertical_oversize", 8475, 5),
    ("issue8471/pushed_none", 8476, 8),
    ("issue8525/band_host_spacing_22", 8531, 1),
    ("issue8525/band_host_spacing_23", 8531, 1),
    ("issue8525/band_host_spacing_24", 8531, 2),
)}
FIELDS = ("field_fit", "field_fit_rb", "field_over1414", "field_over19", "field_over19_rb")
RECORDS.update({f"samples/issue8507/{stem}.hwpx": (8522, f"pdf/issue8507/{stem}-2020.pdf", 1)
                for stem in (*FIELDS, "tac_adjacent-saved", "tac_adjacent_generator")})
TABLE_TAIL = "samples/issue8493/table_tail.hwp"
TABLE_HOST = "samples/issue8518/table_host_top.hwp"
ROWBREAK = "samples/issue8529/rowbreak_exact_fit.hwpx"
HANCOM_2022 = {TABLE_TAIL, TABLE_HOST, ROWBREAK}
RECORDS.update({
    TABLE_TAIL: (8496, "pdf/issue8493_table_tail-2020.pdf", 3),
    TABLE_HOST: (8519, "pdf/issue8518_table_host_top-2020.pdf", 2),
    ROWBREAK: (8530, "pdf/issue8529_rowbreak_exact_fit-2020.pdf", 3),
})
ALTERNATES = {
    "samples/issue8525/band_host_spacing_23.hwpx": "pdf/issue8525/band_host_spacing_23-2024.pdf",
    **{f"samples/issue8507/{stem}.hwpx": f"pdf/issue8507/{stem}-2024.pdf" for stem in ("field_over1414", "field_over19")},
}
STOCK_LINKS = (bytes(524), bytes(520) + b"\x01" + bytes(3))
LOCAL_FIELD_COMMAND = "4126dcbaa574690f1595d6f9fe91785bf6eb0e3d46112f7db9f710735856ab52"
INERT_BINDINGS_SCRIPT = "63bd6cef5092b8a28754c36955fdc9e753fa6b7d5fe4a323d20609d31e7c5dc0"


def matches(report, source):
    return report == REPORT and source in RECORDS


def print_engine(source):
    if source not in RECORDS:
        raise ValueError("Unknown November table control")
    return "2022" if source in HANCOM_2022 else "2020"


def print_conditions(source):
    pr, _, _ = RECORDS[source]
    version = "11.0.0.9136" if pr in (8475, 8476) else UNKNOWN
    return version, UNKNOWN, UNKNOWN


def read_assets(read, revision):
    rows = list(csv.DictReader(StringIO(read(revision, INTEGRITY).decode()), delimiter="\t"))
    assets = {row["path"]: row for row in rows}
    if len(assets) != len(rows):
        raise ValueError("Duplicate tracked November asset path")
    return assets


def verify_entry(assets, asset, pr, role):
    row = assets[asset]
    if row["roles"] != role or str(pr) not in re.findall(r"\d+", row["prs"]) or row["HEAD_content"] != "일치":
        raise ValueError("The manifest does not attest the original asset in this PR")
    return row["sha256"], int(row["bytes"])


def archive_record(source, raw, read, revision, *, alternate=False):
    pr, pdf, pages = RECORDS[source]
    engine = print_engine(source)
    if alternate:
        if source not in ALTERNATES:
            raise ValueError("This original has no verified alternate Print")
        pdf, engine = ALTERNATES[source], "2024"
    note = raw.decode()
    if ("원본과 독립 한컴 Print PDF는 변경하거나 다시 출력하지 않는다." not in note
            or "실제 Print 버전·출처는 각 입력의 기존 PDF 증거를 따른다." not in note):
        raise ValueError("The preserved inputs and independent Print conditions are missing")
    input_suffix, pdf_suffix = (re.escape(path.rsplit("/", 1)[-1]) for path in (source, pdf))
    compat = "2024" if alternate else "2022"
    row = re.compile(
        rf"(?m)^\| PR #{pr} \| \[{input_suffix}\]\(<\.\./\.\./\.\./\.\./{re.escape(source)}>\) "
        rf"\| \[{pdf_suffix}\]\(<\.\./\.\./\.\./\.\./{re.escape(pdf)}>\) \| {compat} \|"
    )
    if len(row.findall(note)) != 1:
        raise ValueError("The original input, independent PDF or renderer compatibility association changed")
    assets = read_assets(read, revision)
    source_sha, source_size = verify_entry(assets, source, pr, "input")
    print_sha, print_size = verify_entry(assets, pdf, pr, "pdf")
    return pdf, source_sha, source_size, print_sha, print_size, pages, engine


def verify_binary_geometry(source_path, source, read, revision):
    import olefile

    with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as doc:
        link = doc.openstream("DocOptions/_LinkDoc").read(525)
        script = doc.openstream("Scripts/DefaultJScript").read(257)
    if link not in STOCK_LINKS:
        raise ValueError("The exact saved Hancom HWP has non-stock LinkDoc data")
    blank = {name: read(revision, f"src/parser/hwpx/blank2010_assets/{file}") for name, file in BLANK_STREAMS.items()}
    blank["DocOptions/_LinkDoc"] = link
    if source_path == TABLE_HOST:
        if sha256(script).hexdigest() != INERT_BINDINGS_SCRIPT:
            raise ValueError("The archived document-variable declaration script differs")
        blank["Scripts/DefaultJScript"] = script
    verify_self_contained_hwp(source, blank)
    return physical_sheet(source)


def verify_renderable_hancom(source_path, source, pdf, pages, engine, verify_hwpx, read, revision):
    import pypdfium2

    if source_path.endswith(".hwp"):
        geometry = verify_binary_geometry(source_path, source, read, revision)
    else:
        field_count = int(source_path in {f"samples/issue8507/{stem}.hwpx" for stem in FIELDS})
        verify_hwpx(source, local_field_count=field_count, accept_empty_layout_field=True)
        if field_count:
            with ZipFile(BytesIO(source)) as package:
                section = ElementTree.fromstring(package.read("Contents/section0.xml"))
                commands = [node.text or "" for node in section.iter() if node.get("name") == "Command"]
            if len(commands) != 1 or sha256(commands[0].encode()).hexdigest() != LOCAL_FIELD_COMMAND:
                raise ValueError("The archived local Clickhere declaration differs from the verified original")
        geometry, = original_geometry(source)
    producer = PRODUCT
    if engine == "2022":
        creator = "Hwp 2022 12.0.0.4547"
        producer = "Hancom PDF 1.3.0.547"
    elif engine == "2020":
        creator = ("Hwp 2020 34.32768.0.0" if source_path.endswith("/field_over1414.hwpx") else "Hwp 2020 0.0.0.0")
    else:
        creator = PRODUCT
    with pypdfium2.PdfDocument(pdf) as printed:
        if (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer")) != (
            pages, creator, producer
        ):
            raise ValueError("The exact November PDF producer or physical page count differs")
        for index in range(pages):
            with closing(printed[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 1 for actual, saved in zip(page.get_size(), geometry, strict=True))):
                    raise ValueError("The independent table Print differs from its original physical sheet")


def verify_print(doc, raw, read, verify_hwpx):
    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unreviewed independent November table source")
    revision = doc["reference_revision"]
    pdf, source_sha, source_size, pdf_sha, pdf_size, pages, engine = archive_record(source, raw, read, revision)
    fields = ("pdf", "source_sha256", "pdf_sha256", "pdf_bytes", "pages", "compat", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "job_id")
    if tuple(doc.get(field) for field in fields) != (
        pdf, source_sha, pdf_sha, pdf_size, pages, "2022", engine, *print_conditions(source), UNKNOWN, None
    ):
        raise ValueError("The independent November Print variant or metadata differs")
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf, pdf_sha)
    if len(original) != source_size or len(printed) != pdf_size or layout_source(original, doc) != doc["compat"]:
        raise ValueError("The executed original file length, PDF length or saved compatibility differs")
    verify_renderable_hancom(source, original, printed, pages, engine, verify_hwpx, read, revision)
