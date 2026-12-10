"""Verify three independently preserved Hancom Prints of exact frozen originals."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
ORIGINALS = {'mydocs/pr/assets/semanticist21-20261008/initial-outer-margin-inputs-v453/outer-margin-edit.hwpx': {'pdf': 'pdf/semanticist21-20261008/table_properties_outer_margin_sync-0523-c083046f7120-2020.pdf',
                                                                                                     'source_sha256': 'c083046f7120f86b4e39cbd1e524fee6b1be789ca1680cc0f5e702fe52b610d4',
                                                                                                     'pdf_sha256': '3a6ccff438807eb571e9468312ba80fa2d68ac3f5fcb18c343653b3e39fb8e58',
                                                                                                     'pdf_bytes': 6025,
                                                                                                     'pages': 1,
                                                                                                     'creator': 'Hwp '
                                                                                                                '2020 '
                                                                                                                '0.0.0.0',
                                                                                                     'producer': 'Hancom '
                                                                                                                 'PDF '
                                                                                                                 '1.3.0.550',
                                                                                                     'hancom': '2020',
                                                                                                     'hancom_version': 'not '
                                                                                                                       'recorded',
                                                                                                     'compat': '2022',
                                                                                                     'print_mode': 'not '
                                                                                                                   'recorded',
                                                                                                     'print_method': 0,
                                                                                                     'input_preprocess': 'not '
                                                                                                                         'recorded',
                                                                                                     'job_id': 'ff875439-f936-49ef-9302-e7b8006fb46e',
                                                                                                     'reference_evidence': 'mydocs/pr/assets/semanticist21-20261008/initial-outer-margin-inputs-v453/README.md',
                                                                                                     'reference_evidence_sha256': '693eea108a40068e80a92af401d1a3c6c40bb2f8555a790d6d3c0ebfa860dcf2',
                                                                                                     'secondary_evidence': 'pdf/semanticist21-20261008/references.tsv',
                                                                                                     'secondary_evidence_sha256': '123cb95c6d815b91d2c36ed430ca80f6e73c3f95352bf2f5e13364d238b34611'},
 'mydocs/pr/assets/semanticist21-20261008/patterns-six-v90/input.hwpx': {'pdf': 'pdf/semanticist21-20261008/maintainer_object_boxes-0000-216166ae3b7d-2020.pdf',
                                                                         'source_sha256': '216166ae3b7d760fd03d9ebb297e8bb268fca5a13e0534380a8a8465901a58ae',
                                                                         'pdf_sha256': '9ac1553a70c91cb86d890ea9d9e2b50cd5c34bc230420db3512a2a9f7e9b41e4',
                                                                         'pdf_bytes': 12397,
                                                                         'pages': 1,
                                                                         'creator': 'Hwp 2020 0.0.0.0',
                                                                         'producer': 'Hancom PDF 1.3.0.550',
                                                                         'hancom': '2020',
                                                                         'hancom_version': 'not recorded',
                                                                         'compat': '2022',
                                                                         'print_mode': 'one-up',
                                                                         'print_method': 0,
                                                                         'input_preprocess': 'not recorded',
                                                                         'job_id': 'eee5c48f-346a-4856-9dd9-67fa8707dd20',
                                                                         'reference_evidence': 'mydocs/pr/assets/semanticist21-20261008/patterns-six-v90/README.md',
                                                                         'reference_evidence_sha256': 'ec65bc0a8b89eb0ba34c52e7d5603872405643d685906f4ad5ffd6e86d285688',
                                                                         'secondary_evidence': 'pdf/semanticist21-20261008/references.tsv',
                                                                         'secondary_evidence_sha256': '123cb95c6d815b91d2c36ed430ca80f6e73c3f95352bf2f5e13364d238b34611'},
 'samples/issue6551/113424_evaluation_guideline.hwpx': {'pdf': 'pdf/113424_evaluation_guideline-2024.pdf',
                                                        'source_sha256': '21cf24446bcf558c62b715965a62e8d656e9dcd64e8b071b110f571cc3fb81e0',
                                                        'pdf_sha256': 'f2db782bb42cabd2b96cd8985415554803ad7d4322904177a9e1bc903115bf6d',
                                                        'pdf_bytes': 713698,
                                                        'pages': 46,
                                                        'creator': 'Hwp 2024 0.0.0.0',
                                                        'producer': 'Hancom PDF 1.3.0.550',
                                                        'hancom': '2024',
                                                        'hancom_version': '13.0.0.3901',
                                                        'compat': '2024',
                                                        'print_mode': 'not recorded',
                                                        'print_method': 'not recorded',
                                                        'input_preprocess': 'not recorded',
                                                        'job_id': None,
                                                        'reference_evidence': 'mydocs/pr/assets/planet6897_integration_final/README.md',
                                                        'reference_evidence_sha256': '8fa223c3965deb8204aa17ef8902486497509d6ace7052f3ee7e94919971a2ca',
                                                        'secondary_evidence': 'samples/issue6551/MANIFEST.json',
                                                        'secondary_evidence_sha256': 'd4ec192129f8f1b23a3fd5bb8582e1a0f2d06e96546ab776a19ce287919cf843'}}


def matches(report, source):
    return source in ORIGINALS and ORIGINALS[source]["reference_evidence"] == report


def print_conditions(source):
    entry = ORIGINALS[source]
    return entry["hancom_version"], entry["print_mode"], entry["print_method"]


def print_engine(source):
    return ORIGINALS[source]["hancom"]


def verify_print(document, report, read, verify_source):
    import pypdfium2

    path = document["input"]
    entry = ORIGINALS[path]
    expected = {key: value for key, value in entry.items()
                if key not in {"creator", "producer", "secondary_evidence", "secondary_evidence_sha256"}}
    if (document["reference_revision"] != FIXED or any(document.get(key) != value for key, value in expected.items())
            or sha256(report).hexdigest() != entry["reference_evidence_sha256"]):
        raise ValueError("The independently verified Print conditions changed")
    checked_asset(read, FIXED, entry["secondary_evidence"], entry["secondary_evidence_sha256"])
    raw = checked_asset(read, FIXED, path, entry["source_sha256"])
    if layout_source(raw, document) != entry["compat"]:
        raise ValueError("The original saved layout generation changed")
    verify_source(raw)
    printed = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    if len(printed) != entry["pdf_bytes"]:
        raise ValueError("The archived Print byte count changed")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                entry["pages"], entry["creator"], entry["producer"]):
            raise ValueError("The independent Hancom Print metadata changed")
        for page_number in range(len(pdf)):
            with closing(pdf[page_number]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The original A4 Print sheet changed")
