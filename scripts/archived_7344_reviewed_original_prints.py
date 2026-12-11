"""Check the one-up Hancom 2020 originals retained in the #7628 review."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVIEW = "mydocs/pr/archives/pr_7628_review.md"
REVIEW_SHA256 = "7f8f5614b7f9bb8f6d44061d72a6f65be8a857f53312eda6fac1459aa0f83c44"
VERSION = "11.0.0.9136"
MODE = "hancom2020_pdf_driver_one_up"
UNRECORDED = "not recorded"
ORIGINALS = {   'samples/issue7344/original/36308670_seoul_approval.hwpx': {   'pdf': 'pdf/issue7344/36308670-2020.pdf',
                                                                   'source_sha256': 'd65b785ece5319287c6fdd4b78742b25a856a86b40b0e6b8b14371dd3cbfc134',
                                                                   'pdf_sha256': '94ff472c75bc2f5e4a211ae743c841f13da8df4b49296da861c5e14ed9603e5c',
                                                                   'pages': 2,
                                                                   'pdf_bytes': 216249,
                                                                   'local_fields': 2},
    'samples/issue7344/original/36312980_seoul_approval.hwpx': {   'pdf': 'pdf/issue7344/36312980-2020.pdf',
                                                                   'source_sha256': '57e3acec05d3c856e931b5c4146fae6ecd3f96c6356fc7d6d99c501a83a34e21',
                                                                   'pdf_sha256': 'ef35e530d654dcbfc9c4f008e89b2280d7a297b0e7bbcb2f39efef344ea4532b',
                                                                   'pages': 1,
                                                                   'pdf_bytes': 38491,
                                                                   'local_fields': 1},
    'samples/issue7344/original/36414761_seoul_approval.hwpx': {   'pdf': 'pdf/issue7344/36414761-2020.pdf',
                                                                   'source_sha256': 'b6dd9fef43c34a099384cb2e0a0795642dc268a3a50f54affc713f4814717541',
                                                                   'pdf_sha256': '77b776755b080f5f8621f53910636e2922fc2d407cbf37afdc8e5750d575bbc3',
                                                                   'pages': 2,
                                                                   'pdf_bytes': 125070,
                                                                   'local_fields': 2},
    'samples/issue7344/original/36455985_seoul_approval.hwpx': {   'pdf': 'pdf/issue7344/36455985-2020.pdf',
                                                                   'source_sha256': '9518b5ee4ca2c625b9b6ac8504def1915472bd7be60023eec9b79a4f38f045a2',
                                                                   'pdf_sha256': '6b6dc687b810ab6a1f6def894334fcf9e2bde1084d1a7ad6bf38b1416fc2b8a7',
                                                                   'pages': 1,
                                                                   'pdf_bytes': 38803,
                                                                   'local_fields': 1},
    'samples/issue7344/original/36494836_seoul_approval.hwpx': {   'pdf': 'pdf/issue7344/36494836-2020.pdf',
                                                                   'source_sha256': '4103c9e87b43bd783043c9d757d83179363e9ca5e50cc6c50bcea7220ac86358',
                                                                   'pdf_sha256': '485e04ee4d309235cdbb0bcb345432c879391d850e1b4831a3d22136a2dbabde',
                                                                   'pages': 1,
                                                                   'pdf_bytes': 36394,
                                                                   'local_fields': 1}}


def matches(report, source):
    return report == REVIEW and source in ORIGINALS


def print_engine(source):
    return "2020"


def print_conditions(source):
    return VERSION, MODE, 0


def verify_print(doc, report, read, verify_hwpx):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unregistered Hancom 2020 original")
    entry = ORIGINALS[source]
    version, mode, method = print_conditions(source)
    expected = {key: entry[key] for key in ("source_sha256", "pdf", "pdf_sha256", "pdf_bytes", "pages")}
    expected.update(reference_revision=FIXED, reference_evidence_sha256=REVIEW_SHA256, hancom=print_engine(source),
                    hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess=UNRECORDED, compat="2022")
    if any(doc.get(key) != val for key, val in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The original Print or recorded contract no longer matches")
    if sha256(report).hexdigest() != REVIEW_SHA256:
        raise ValueError("The original desktop Print evidence changed")
    note = report.decode()
    source_pdf = [line for line in note.splitlines() if source in line and entry["pdf"] in line]
    if (len(source_pdf) != 1 or f"| {entry['pages']} |" not in source_pdf[0]
            or not all(k in note for k in (entry["source_sha256"], entry["pdf_sha256"],
                                          "HWP2020 MCP", "Print method0/one-up", f"runtime{version}"))):
        raise ValueError("The desktop review no longer binds the original and one-up Print")
    original = checked_asset(read, FIXED, source, entry["source_sha256"])
    pdf = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    verify_hwpx(original, local_field_count=entry["local_fields"], accept_empty_layout_field=True)
    if len(pdf) != entry["pdf_bytes"] or layout_source(original, doc) != doc["compat"]:
        raise ValueError("The matching original layout or Print byte count changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        if (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer")) != (
                entry["pages"], "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The Hancom producer or physical page count changed")
        for number in range(len(pdfdoc)):
            with closing(pdfdoc[number]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The physical reference printout changed")
