"""Validate the historical HWP3 caption and its first-generation HWPX Print."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
REVIEW = "mydocs/pr/archives/pr_8364_review.md"
REVIEW_SHA256 = "4d711100cc1e90415cd0e38d949e9c7f7f01151bae6ccf171936b96c4e2b61c9"
VERSION = "11.0.0.9136"
MODE = "hancom2020_pdf_driver_one_up"
UNRECORDED = "not recorded"
ORIGINALS = {   'samples/hwp3-table-caption.hwp': {   'pdf': 'pdf/hwp3-table-caption-2020.pdf',
                                          'source_sha256': 'e8ac29656b1ca41f96b1dd9f6ef88be294c61165e2daf40f75873814291795e1',
                                          'pdf_sha256': '7f996403564b65d70c89f4e2b464b297f736b5234a709aa9f8f09e11bfba2bcf',
                                          'pages': 1,
                                          'pdf_bytes': 96731,
                                          'compat': '2022'},
    'mydocs/pr/assets/issue_8303/followup8438/hwp3-caption-saved.hwpx': {   'pdf': 'pdf/hwp3-table-caption-hwpx-2020.pdf',
                                                                            'source_sha256': '468516ece6d6f5ba5fe3c4f692ba3aa12bd89d8747e5b85efb9b9c99ff2ca854',
                                                                            'pdf_sha256': '227fa3c5da909c6055f2e34072a8e1ec6750d2560a52955a55df949a4f9dd280',
                                                                            'pages': 1,
                                                                            'pdf_bytes': 93800,
                                                                            'compat': '2022'}}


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
        raise ValueError("Unregistered Hancom 2020 caption original")
    entry = ORIGINALS[source]
    version, mode, method = print_conditions(source)
    expected = dict(entry, reference_revision=FIXED, reference_evidence_sha256=REVIEW_SHA256,
                    hancom=print_engine(source), hancom_version=version, print_mode=mode,
                    print_method=method, input_preprocess=UNRECORDED)
    if any(doc.get(key) != val for key, val in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The source, Print or contributor contract differs")
    if sha256(report).hexdigest() != REVIEW_SHA256:
        raise ValueError("The exact historical Print review changed")
    note = report.decode()
    if not all(value in note for value in (source.removeprefix("mydocs/pr/"), entry["pdf"],
                                            entry["pdf_sha256"], "한컴 2020 Print")):
        raise ValueError("The review no longer binds these two distinct Print inputs")
    original = checked_asset(read, FIXED, source, entry["source_sha256"])
    if source.endswith(".hwpx"):
        if entry["source_sha256"] not in note or layout_source(original, doc) != doc["compat"]:
            raise ValueError("The exact saved HWPX has changed")
        verify_hwpx(original, accept_empty_layout_field=True)
    elif not original.startswith(b"HWP Document File V3.00") or doc["compat"] != "2022":
        raise ValueError("The legacy HWP3 original or its compatibility lane changed")
    pdf = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    if len(pdf) != entry["pdf_bytes"]:
        raise ValueError("The physical PDF length changed")
    with pypdfium2.PdfDocument(pdf) as pdfdoc:
        if (len(pdfdoc), pdfdoc.get_metadata_value("Creator"), pdfdoc.get_metadata_value("Producer")) != (
                1, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The Hancom producer or page count changed")
        with closing(pdfdoc[0]) as page:
            if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The one-up paper condition changed")
