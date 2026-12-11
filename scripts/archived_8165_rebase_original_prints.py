"""Verify the two original HWPX Prints documented during the #8165 rebase."""

from contextlib import closing
import json

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
REVIEW = 'mydocs/working/task_m100_8371_stage1.md'
REVIEW_SHA = 'f9d5a835c0098a58252df4ff61ff15eab5bc7ab12c1ba12bb972b9384af13d06'
INPUT_MANIFEST = 'mydocs/pr/assets/pr_8165_maintainer/provenance.json'
INPUT_MANIFEST_SHA = '0429f7489fb83603716b9b3ff716678cc42cbc8a04926d3603e1f2935fe85ada'
CASES = {
    'samples/header-footer-paper-frame.hwpx': dict(
        source_sha256='8589147dc4a70140d9ccd0c83b899932432541c9db9e714cc59cfdd4c16c67b6',
        pdf='pdf/issue_8165_rebase/header-footer-paper-frame-2024.pdf',
        pdf_sha256='f220f2c69ecf4069bb3bb4752f0484c1bd95632b524008b41fdaa67c92175168',
        pdf_bytes=10395, pages=1,
    ),
    'samples/master-page-section-carry.hwpx': dict(
        source_sha256='0b3ee48e3a4af08c8dc27359c258c080cc88d7086c7bb649e71a8b89482c2f28',
        pdf='pdf/issue_8165_rebase/master-page-section-carry-2024.pdf',
        pdf_sha256='69a9f2ac192593f3c19a32a2ab2a08b09de8d44d4396439f58f4a84e82310dce',
        pdf_bytes=10281, pages=2,
    ),
}


def matches(report, source):
    return report == REVIEW and source in CASES


def print_engine(source):
    return "2024"


def print_conditions(source):
    return "13.0.0.3901", "frame_print_to_pdf_ex_one_up", 0


def verify_print(doc, raw, read, verify_hwpx):
    import pypdfium2

    path = doc["input"]
    case = CASES[path]
    version, mode, method = print_conditions(path)
    expected = dict(case, reference_revision=FIXED, reference_evidence=REVIEW, reference_evidence_sha256=REVIEW_SHA,
                    hancom=print_engine(path), hancom_version=version, print_mode=mode, print_method=method,
                    input_preprocess="not recorded", compat="2024")
    if any(doc.get(key) != value for key, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The #8165 original or recorded Hancom conditions changed")
    if raw != checked_asset(read, FIXED, REVIEW, REVIEW_SHA):
        raise ValueError("The #8165 rebase review no longer matches its fixed bytes")
    review = raw.decode()
    if (not all(value in review for value in (version, mode, "pdf_print_method=0", "각 1쪽·2쪽", "pdf/issue_8165_rebase/"))
            or not all(reference["pdf_sha256"] in review for reference in CASES.values())):
        raise ValueError("The review no longer binds both #8165 originals to the rebase Prints")
    entries = json.loads(checked_asset(read, FIXED, INPUT_MANIFEST, INPUT_MANIFEST_SHA))["inputs"]
    originals = {row["source"]: row["sha256"] for row in entries if row["pr"] == 8165}
    if originals != {name: reference["source_sha256"] for name, reference in CASES.items()}:
        raise ValueError("The #8165 input manifest contains a different original")

    source = checked_asset(read, FIXED, path, case["source_sha256"])
    verify_hwpx(source, accept_empty_layout_field=True)
    if layout_source(source, doc) != doc["compat"]:
        raise ValueError("The #8165 original layout generation changed")
    pdf = checked_asset(read, FIXED, case["pdf"], case["pdf_sha256"])
    if len(pdf) != case["pdf_bytes"]:
        raise ValueError("The #8165 archived Print length changed")
    with pypdfium2.PdfDocument(pdf) as document:
        metadata = (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer"))
        if metadata != (case["pages"], "Hancom PDF 1.3.0.550", "Hancom PDF 1.3.0.550"):
            raise ValueError("The #8165 archived PDF product or page count changed")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The #8165 archived Print paper changed")
