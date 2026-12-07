"""Validate independent desktop Prints retained for archived layout controls."""

from contextlib import closing
from pathlib import PurePosixPath
import re

from archived_pr7704_reflow_prints import original_geometry
from indexed_print import checked_asset, layout_source


BASE = "mydocs/pr/assets/issue7642/preservation_controls_20261019"
REPORT = f"{BASE}/README.md"
UNKNOWN = "not recorded"
PDF_PRODUCT = "Hancom PDF 1.3.0.550"
ASSET_ROW = re.compile(
    r"^\| \[[^\]]+\]\(([^)]+)\) \| `[^`]+` \| (\d+) \| `([a-f0-9]{64})` \|$",
    re.MULTILINE,
)


def archive_assets(data):
    note = data.decode()
    if ("실제 실행 바이트 그대로 보존한다." not in note
            or "독립 PDF는 해당 한컴 버전에서 Print로 출력한 원문 대응본이다." not in note):
        raise ValueError("The archive does not attest independent Prints of the executed inputs")
    rows = ASSET_ROW.findall(note)
    assets = {f"{BASE}/{name}": (int(size), digest) for name, size, digest in rows}
    if len(rows) != 86 or len(assets) != len(rows):
        raise ValueError("The preserved layout file inventory changed")
    return assets


def matches(report, source):
    if report != REPORT or not source.startswith(f"{BASE}/"):
        return False
    relative = PurePosixPath(source.removeprefix(f"{BASE}/"))
    return (len(relative.parts) == 2 and relative.suffix == ".hwpx"
            and re.fullmatch(r"[a-z0-9-]+", relative.parent.name) is not None
            and re.fullmatch(r"[a-z0-9-]+", relative.stem) is not None)


def paired_pdf(assets, source):
    stem = source.removesuffix(".hwpx")
    matches = [(f"{stem}-{engine}.pdf", engine) for engine in ("2020", "2024") if f"{stem}-{engine}.pdf" in assets]
    pair, = matches
    return pair


def print_engine(source):
    return "2024" if "/page-number-normal-" in source and "-engine2024/" in source else "2020"


def print_conditions(source):
    if not matches(REPORT, source):
        raise ValueError("Unknown archived layout control")
    return UNKNOWN, UNKNOWN, UNKNOWN


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("The exact layout control archive has changed")
    assets = archive_assets(raw)
    pdf_path, engine = paired_pdf(assets, source)
    version, mode, method = print_conditions(source)
    fields = ("pdf", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    if (engine != print_engine(source)
            or tuple(doc[key] for key in fields) != (pdf_path, engine, version, mode, method, UNKNOWN)):
        raise ValueError("The preserved layout Print product or conditions differ")

    original_bytes, source_sha = assets[source]
    pdf_bytes, pdf_sha = assets[pdf_path]
    if (doc["source_sha256"], doc["pdf_sha256"], doc["pdf_bytes"]) != (source_sha, pdf_sha, pdf_bytes):
        raise ValueError("The preserved input or PDF digests differ")
    revision = doc["reference_revision"]
    original = checked_asset(read, revision, source, source_sha)
    pdf = checked_asset(read, revision, pdf_path, pdf_sha)
    if (len(original), len(pdf), layout_source(original, doc)) != (original_bytes, pdf_bytes, doc["compat"]):
        raise ValueError("The executed saved layout or asset length differs")
    verify_hwpx(original)
    expected, = original_geometry(original)

    with pypdfium2.PdfDocument(pdf) as printed:
        creator = printed.get_metadata_value("Creator")
        expected_creator = (creator == PDF_PRODUCT if engine == "2024"
                            else re.fullmatch(r"Hwp 2020 (?:\d+\.){3}\d+", creator) is not None)
        if (not expected_creator or printed.get_metadata_value("Producer") != PDF_PRODUCT
                or len(printed) != doc["pages"] or len(printed) < 1):
            raise ValueError("The preserved physical Print product or pages differ")
        for index in range(len(printed)):
            with closing(printed[index]) as page:
                if (page.get_rotation() or page.get_cropbox() != page.get_mediabox()
                        or any(abs(actual - saved) > 2 for actual, saved in zip(page.get_size(), expected, strict=True))):
                    raise ValueError("The preserved Print does not contain the full physical sheet")
