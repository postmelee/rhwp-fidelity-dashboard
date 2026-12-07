"""Verify the independent Hancom Prints of the archived page-layout fixtures."""

from contextlib import closing
from csv import DictReader
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import PurePosixPath
import posixpath
import re
from zipfile import ZipFile

from archived_equation_saved_prints import physical_sheet
from archived_hwpx_controls import verify_field_start
from archived_november_authored_table_prints import (
    REPORT, UNKNOWN, PRODUCT, read_assets, verify_entry,
)
from archived_pr7704_reflow_prints import original_geometry
from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source

LEVELS = "mydocs/pr/assets/issue_8425/probe/levels.hwpx"
LEVELS_2024 = "pdf/issue-8425/levels-2024.pdf"
INTEGRATION = "mydocs/pr/assets/planet6897_20261103/integration-commits.md"
PICTURE = "samples/issue8472/cell_picture_row_split.hwp"
SCAFFOLD = "samples/issue8520/scaffold_table_footnote.hwpx"
TITLED_HOST = "samples/issue7687/titled-host.hwpx"
TITLED_HOST_HEAD = "495fc8f86a1500c17aa6cc6ae55a1afcb072e9bc"
TITLED_HOST_REPORT = "mydocs/pr/assets/integration-planet6897/final-validation-20261025/EVIDENCE.md"
BOUNDARY_REPORT = "mydocs/working/task_m100_7419_stage1.md"
OCTOBER_ARCHIVE = "mydocs/pr/assets/planet6897_20261018"
OCTOBER_REPORT = f"{OCTOBER_ARCHIVE}/documents/inputs_and_print_pdfs.md"
OCTOBER_HEADS = {
    7973: "ff1d1f5bbeba9db05d069a80e409257fcb97a7c5",
    7975: "31bfbcc003ff051833793404395d859edbad9c9c",
    7976: "7f85ab9b0198edbd68d848e43b370831407c33bd",
    7987: "fe5d9ebd5260eca29c23e913d8b81cc1c209ccac",
    8005: "839af8c92427d834d7042ec540c5e0fbab01473c",
    8034: "fe9d0e8c3cadaf362d5cf6b38ecef6ac4c0746c1",
    8059: "1367ff84693d4745f40efe5889b56835c2793688",
    8068: "b7505e0ac6850acd1108368d9843c806b65ccf27",
    8082: "a44f2432b1d207fd05227eb3258970eecc7292c5",
}
OCTOBER_2020 = {
    "samples/issue7390/eq-uppercase-greek.hwpx": (7987, "pdf/issue7390/eq-uppercase-greek-2020.pdf", 1),
    "samples/issue7687/empty-host.hwpx": (8005, "pdf/issue7687/empty-host-2020.pdf", 6),
    "samples/issue7865/eq-plusminus.hwpx": (7976, "pdf/issue7865/eq-plusminus-2020.pdf", 1),
    "samples/issue7872/nested-tac-row-drop.hwpx": (7973, "pdf/issue7872/nested-tac-row-drop-2020.pdf", 1),
    "samples/issue7873/eq-rm-quarterspace.hwpx": (7975, "pdf/issue7873/eq-rm-quarterspace-2020.pdf", 1),
}
OCTOBER_PRINTS = {
    f"samples/issue{issue}/{name}.hwpx": (pr, f"pdf/issue{issue}/{name}-2024.pdf", pages)
    for issue, pr, pages, names in (
        (7870, 8059, 2, ("flow_37", "tac_37")),
        (7972, 8034, 1, ("inactive-cell-margin",)),
        (8067, 8068, 1, ("flow_L1", "flow_L1_tablepad", "flow_L3", "flow_L3_tablepad", "tac_L1", "tac_L3")),
        (8081, 8082, 2, ("span_36", "span_38")),
    )
    for name in names
}
OCTOBER_PRINTS.update(OCTOBER_2020)
BOUNDARIES = {
    **{f"tests/fixtures/issue7419-boundaries/{name}.hwpx": (7433, f"pdf/issue7419/{name}-print-2024.pdf", 1)
       for name in ("common-height-4838", "nested-explicit-break", "nested-outer-margins", "nested-surrounding-text")},
    **{f"samples/issue7419/{name}.hwpx": (7433, f"pdf/issue7419/{name}-print-2024.pdf", 1)
       for name in ("tac_nested_two_line_cell_no_lineseg", "tac_two_line_cell_no_lineseg")},
}
RECORDS = {
    LEVELS: (8433, "pdf/issue-8425/levels-2020.pdf", 1),
    PICTURE: (8477, "pdf/issue8472_cell_picture_row_split-2020.pdf", 2),
    SCAFFOLD: (8535, "pdf/issue8520/scaffold_table_footnote-2024.pdf", 2),
    TITLED_HOST: (8157, "pdf/issue7687/titled-host-2020.pdf", 4),
    **BOUNDARIES,
    **OCTOBER_PRINTS,
}
RECORDS.update({f"samples/{name}.hwpx": (pr, f"pdf/{name}-2022.pdf", pages) for name, pr, pages in (
    ("issue8435/156618114-logo-textbox-offset", 8437, 2),
    ("issue8435/156638890-logo-textbox", 8437, 3),
    ("issue8435/156770078-logo-table", 8437, 3),
    ("issue8441/156669499-tac-logo-line", 8444, 1),
    ("issue8441/156715172-tac-table-picture", 8444, 4),
    ("issue8462/156552561-offpage-textbox", 8465, 3),
    ("issue8462/156633674-offpage-logo", 8465, 1),
    ("issue8467/36412338-approval-footer-split", 8473, 2),
    ("issue8467/36416725-approval-footer-split", 8473, 2),
    ("issue8491/156602236-press-logo", 8498, 3),
    ("issue8502/36316493-approval-body", 8508, 5),
    ("issue8510/156500952-k-startup-league", 8512, 5),
)})
SCRIPT_PATH = "samples/issue8491/156602236-press-logo.hwpx"
EXTENDED_FIELD_PATH = "samples/issue8462/156552561-offpage-textbox.hwpx"
EXTENDED_FIELD_SHA = "f66bac646f294e22dcc931dca4b6493312b6435a42345dd6d6ad41f005a9c8a8"
SCRIPTS = {
    "Scripts/headerScripts.js": "f23abe459e32a899af2081e05752afe193fb00489405be94799b3658b7d5688f",
    "Scripts/sourceScripts.js": "5d7a68005602c589c8d272d040c6bf7a1054d394b871f9cb0e515b60fc690e99",
}
IMAGE_HEADERS = {".bmp": b"BM", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
LINKS = re.compile(r"(?m)^\| PR #(\d+) \| \[[^\]]+\]\(<([^>]+)>\) \| \[[^\]]+\]\(<([^>]+)>\) \| (\d{4}) \|")


def report_path(source):
    if source == TITLED_HOST:
        return TITLED_HOST_REPORT
    if source in OCTOBER_PRINTS:
        return OCTOBER_REPORT
    return BOUNDARY_REPORT if source in BOUNDARIES else REPORT


def matches(report, source):
    return source in RECORDS and report == report_path(source)


def print_engine(source):
    if source not in RECORDS:
        raise ValueError("Unknown original layout fixture")
    if source == TITLED_HOST or source in OCTOBER_2020:
        return "2020"
    if source in BOUNDARIES or source in OCTOBER_PRINTS:
        return "2024"
    return {LEVELS: "2020", SCAFFOLD: "2024"}.get(source, "2022")


def print_conditions(source):
    pr, _, _ = RECORDS[source]
    if source == SCAFFOLD or source in BOUNDARIES:
        return "13.0.0.3901", "one-up", 0
    if source in OCTOBER_2020:
        return UNKNOWN, UNKNOWN, UNKNOWN
    if source in OCTOBER_PRINTS:
        return "13.0.0.564", UNKNOWN, UNKNOWN
    if source == PICTURE:
        return "12.0.0.4547", UNKNOWN, 0
    version = "11.0.0.9136" if pr == 8433 else "12.0.0.4547" if pr in (8444, 8465, 8473) else UNKNOWN
    return version, UNKNOWN, UNKNOWN


def stored_layout(source):
    return "2024" if source in BOUNDARIES else "2022"


def boundary_record(source, note, read, revision):
    _, pdf, pages = BOUNDARIES[source]
    statement = "모든9개 입력을 한컴2024 `13.0.0.3901`, `PrintMethod=0`, `frame_print_to_pdf_ex_one_up`으로 새로 출력했다."
    if statement not in note or "기준은 `pdf/issue7419/*-print-2024.pdf`다." not in note:
        raise ValueError("The original independent boundary Print conditions are not attested")
    name = re.escape(PurePosixPath(source).name)
    rows = re.findall(rf"(?m)^\| `{name}` \| `([a-f0-9]{{64}})` \| `([a-f0-9]{{64}})` \|$", note)
    if len(rows) != 1:
        raise ValueError("The original boundary input or Print hash differs")
    source_sha, printed_sha = rows[0]
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf, printed_sha)
    return pdf, source_sha, len(original), printed_sha, len(printed), pages, "2024"


def october_record(source, note, read, revision):
    pr, pdf, pages = OCTOBER_PRINTS[source]
    path = PurePosixPath(source)
    key = f"footnote8081-{path.stem.replace('_', '')}" if pr == 8082 else f"added-{path.parent.name}-{path.stem}-hwpx"
    key = {7973: "nested-tac-fixture", 7975: "eq-rm-space", 7976: "eq-plusminus",
           7987: "eq-uppercase-greek"}.get(pr, key)
    engine = print_engine(source)
    review_compat = "2022" if engine == "2020" else "2024"
    creator, producer = (("Hwp 2020 0.0.0.0", PRODUCT) if engine == "2020"
                         else ("Hwp 2024 13.0.0.564", "Hancom PDF 1.3.0.547"))
    lines = [line for line in note.splitlines() if line.startswith(f"| {key} | ")]
    if ("문서 67개는 독립 한컴 Print" not in note or len(lines) != 1
            or f"/{source}>)" not in lines[0] or f"/{pdf}>)" not in lines[0]
            or not lines[0].endswith(f" | {pages} | {review_compat} |")):
        raise ValueError("The integrated report does not identify the exact independent layout Print")

    def index_row(name):
        content = StringIO(read(revision, f"{OCTOBER_ARCHIVE}/{name}").decode())
        row, = [item for item in DictReader(content, delimiter="\t") if item["key"] == key]
        return row

    original, printed = index_row("inputs.tsv"), index_row("pdf_reference_provenance.tsv")
    if ((original["input"], original["reference_pdf"], original["reference_pages"], original["compat"]) !=
            (source, pdf, str(pages), review_compat)
            or (printed["reference_kind"], printed["reference_pdf"], printed["sha256"], printed["pages"],
                printed["creator"], printed["producer"]) !=
            ("hancom_print_reference", pdf, original["reference_pdf_sha256"], str(pages),
             creator, producer)):
        raise ValueError("The archived input, independent Print and PDF producer do not agree")
    for path, digest in ((source, original["input_sha256"]), (pdf, printed["sha256"])):
        if checked_asset(read, revision, path, digest) != checked_asset(read, OCTOBER_HEADS[pr], path, digest):
            raise ValueError("The frozen asset differs from the original layout review head")
    return (pdf, original["input_sha256"], int(original["input_bytes"]), printed["sha256"],
            int(original["reference_pdf_bytes"]), pages, engine)


def archive_record(source, raw, read, revision, *, alternate=False):
    pr, pdf, pages = RECORDS[source]
    engine = print_engine(source)
    if alternate:
        if source != LEVELS:
            raise ValueError("There is no separate Print reference for this original")
        pdf, engine = LEVELS_2024, "2024"
    note = raw.decode()
    if source == TITLED_HOST:
        link = re.findall(rf"(?m)^\| `titled-host` \| `{re.escape(source)}` / `([a-f0-9]{{64}})` "
                          rf"\| `{re.escape(pdf)}` / `([a-f0-9]{{64}})` \|$", note)
        if len(link) != 1:
            raise ValueError("The integration record does not bind the original titled-host hashes")
        source_sha, pdf_sha = link[0]
        review = read(revision, "mydocs/pr/archives/pr_8157_review.md").decode()
        if (f"독립 Print PDF: `{pdf}`." not in review
                or not any(line.startswith("| `titled-host` | 4쪽 /") for line in review.splitlines())):
            raise ValueError("The original four-page titled-host Print is not attested")
        original = checked_asset(read, revision, source, source_sha)
        printed = checked_asset(read, revision, pdf, pdf_sha)
        if (original, printed) != (checked_asset(read, TITLED_HOST_HEAD, source, source_sha),
                                   checked_asset(read, TITLED_HOST_HEAD, pdf, pdf_sha)):
            raise ValueError("The frozen titled-host pair differs from the original review")
        return pdf, source_sha, len(original), pdf_sha, len(printed), pages, engine
    if source in BOUNDARIES:
        return boundary_record(source, note, read, revision)
    if source in OCTOBER_PRINTS:
        return october_record(source, note, read, revision)
    if "원본과 독립 한컴 Print PDF는 변경하거나 다시 출력하지 않는다." not in note:
        raise ValueError("The retained reproduction note does not preserve the independent Print")
    base = posixpath.dirname(REPORT)
    rows = [(owner, posixpath.normpath(posixpath.join(base, original)),
             posixpath.normpath(posixpath.join(base, print_pdf)), compat)
            for owner, original, print_pdf, compat in LINKS.findall(note)]
    exact = (str(pr), source, pdf, "2024" if alternate or source == SCAFFOLD else "2022")
    if rows.count(exact) != 1:
        raise ValueError("The fixed author, original, Print PDF or layout condition differs")
    assets = read_assets(read, revision)
    source_sha, source_size = verify_entry(assets, source, pr, "input")
    pdf_sha, pdf_size = verify_entry(assets, pdf, pr, "pdf")
    return pdf, source_sha, source_size, pdf_sha, pdf_size, pages, engine


def verify_extended_field(node):
    tree = [(item.tag, sorted(item.attrib.items()), item.text or "", len(item)) for item in node.iter()]
    exact = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode()
    if sha256(exact).hexdigest() != EXTENDED_FIELD_SHA:
        raise ValueError("An unreviewed extended local textbox field was encountered")
    # This exact field carries one additional HelpState scalar and one display meta tag.
    normalized = deepcopy(node)
    del normalized[1]
    del normalized[0][-1]
    normalized[0].set("cnt", str(len(normalized[0])))
    verify_field_start(normalized)


def verify_resources(source, original, verify_hwpx):
    count = int(source == EXTENDED_FIELD_PATH or source.startswith(("samples/issue8467/", "samples/issue8502/")))
    scripts = SCRIPTS if source == SCRIPT_PATH else None
    local = verify_extended_field if source == EXTENDED_FIELD_PATH else None
    verify_hwpx(original, local_field_count=count, known_script_hashes=scripts, accept_empty_layout_field=True,
                validate_contextual_start=local)
    with ZipFile(BytesIO(original)) as package:
        for info in package.infolist():
            if not info.filename.startswith("BinData/") or info.is_dir():
                continue
            with package.open(info) as stream:
                header = stream.read(8)
            if (PurePosixPath(info.filename).suffix.lower() not in IMAGE_HEADERS
                    or not any(header.startswith(magic) for magic in IMAGE_HEADERS.values())):
                raise ValueError("The embedded resource is not a reviewed raster image type")
        if scripts:
            callback = package.read("Scripts/sourceScripts.js").decode("utf-16-le").strip("\x00\ufeff \t\r\n")
            callback = re.sub(r"//[^\r\n]*|/\*.*?\*/", "", callback, flags=re.DOTALL)
            if not re.fullmatch(r"\s*function\s+OnDocument_New\s*\(\s*\)\s*\{\s*\}\s*", callback):
                raise ValueError("The known source must contain only the empty creation callback")


def verify_pdf(original, printed, pages, engine, *, binary=False, october_print=False):
    import pypdfium2

    geometry, = [physical_sheet(original)] if binary else original_geometry(original)
    creator, producer = {
        "2020": ("Hwp 2020 0.0.0.0", PRODUCT),
        "2022": ("Hwp 2022 12.0.0.4547", "Hancom PDF 1.3.0.547"),
        "2024": (PRODUCT, PRODUCT),
    }[engine]
    if october_print and engine == "2024":
        creator, producer = "Hwp 2024 13.0.0.564", "Hancom PDF 1.3.0.547"
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (pages, creator, producer):
            raise ValueError("The archived original PDF producer or page count differs")
        for index in range(pages):
            with closing(pdf[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 1 for actual, saved in zip(page.get_size(), geometry, strict=True))):
                    raise ValueError("The exact original Print changes its physical sheet")


def verify_print(doc, raw, read, verify_hwpx):
    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unverified original November layout Print")
    revision = doc["reference_revision"]
    pdf, source_sha, source_size, pdf_sha, pdf_size, pages, engine = archive_record(source, raw, read, revision)
    fields = ("pdf", "source_sha256", "pdf_sha256", "pdf_bytes", "pages", "compat", "hancom", "hancom_version",
              "print_mode", "print_method", "input_preprocess", "job_id")
    if tuple(doc.get(field) for field in fields) != (
        pdf, source_sha, pdf_sha, pdf_size, pages, stored_layout(source), engine, *print_conditions(source), UNKNOWN, None
    ) or type(doc.get("print_method")) is not type(print_conditions(source)[2]):
        raise ValueError("The frozen source, Print or documented product details differ")
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf, pdf_sha)
    if (len(original), len(printed), layout_source(original, doc)) != (source_size, pdf_size, doc["compat"]):
        raise ValueError("The archived original or Print size/compatibility has changed")
    if source == PICTURE:
        stock = {stream: read(revision, f"src/parser/hwpx/blank2010_assets/{name}")
                 for stream, name in BLANK_STREAMS.items()}
        stock["DocOptions/_LinkDoc"] = bytes(524)
        verify_self_contained_hwp(original, stock)
    else:
        verify_resources(source, original, verify_hwpx)
    verify_pdf(original, printed, pages, engine, binary=source == PICTURE, october_print=source in OCTOBER_PRINTS)
