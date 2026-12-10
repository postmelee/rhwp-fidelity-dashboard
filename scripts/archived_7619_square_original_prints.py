"""Verify independent Hancom Prints of three frozen square-wrap fixtures."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
ORIGINALS = {'samples/page_anchored_square/page_anchored_square_reflow_narrow.hwpx': {'pdf': 'pdf/page_anchored_square/page_anchored_square_reflow_narrow-2020.pdf',
                                                                          'source_sha256': '2454813ec3a22323bc5a7e4a20fcea3670478e62a88b6318a13ff15aedbb3923',
                                                                          'pdf_sha256': '5f99b5d6f1a31e06ad7d9d4c271fb7d907ebe11f13f909881fb046b3c504d2c5',
                                                                          'pdf_bytes': 24641,
                                                                          'pages': 1,
                                                                          'creator': 'Hwp 2020 0.0.0.0',
                                                                          'producer': 'Hancom PDF 1.3.0.550',
                                                                          'hancom': '2020',
                                                                          'hancom_version': '11.0.0.9136',
                                                                          'compat': '2022',
                                                                          'print_mode': 'hancom2020_pdf_driver_one_up',
                                                                          'print_method': 'not recorded',
                                                                          'input_preprocess': 'not recorded',
                                                                          'job_id': None,
                                                                          'reference_evidence': 'mydocs/pr/assets/pr7619_maintainer_20261008/README.md',
                                                                          'reference_evidence_sha256': 'cea0d23612c66f9d41fbbce077426bdc922a06b509aeb9f1782680ac3d694b86',
                                                                          'secondary_evidence': 'mydocs/pr/assets/issue_7548_reflow_band/README.md',
                                                                          'secondary_evidence_sha256': '6ce95cc4da60ce3566aab6f0abbd378fbdc6c67a4e96669b284d42b3fa263e4b'},
 'samples/page_anchored_square/page_anchored_square_reflow_allow_overlap.hwpx': {'pdf': 'pdf/page_anchored_square/page_anchored_square_reflow_allow_overlap-2020.pdf',
                                                                                 'source_sha256': 'fe8d2341e919f23978750d936129bb987a0e488f1392f5459578144144018791',
                                                                                 'pdf_sha256': '1967b0396b0fb69875ea4b2e21ac7b68030265646cbdb34cfc1b8db2655b9149',
                                                                                 'pdf_bytes': 24623,
                                                                                 'pages': 1,
                                                                                 'creator': 'Hwp 2020 0.0.0.0',
                                                                                 'producer': 'Hancom PDF 1.3.0.550',
                                                                                 'hancom': '2020',
                                                                                 'hancom_version': '11.0.0.9136',
                                                                                 'compat': '2022',
                                                                                 'print_mode': 'hancom2020_pdf_driver_one_up',
                                                                                 'print_method': 'not recorded',
                                                                                 'input_preprocess': 'not recorded',
                                                                                 'job_id': None,
                                                                                 'reference_evidence': 'mydocs/pr/assets/pr7619_maintainer_20261008/README.md',
                                                                                 'reference_evidence_sha256': 'cea0d23612c66f9d41fbbce077426bdc922a06b509aeb9f1782680ac3d694b86',
                                                                                 'secondary_evidence': 'mydocs/pr/assets/issue_7548_reflow_band/README.md',
                                                                                 'secondary_evidence_sha256': '6ce95cc4da60ce3566aab6f0abbd378fbdc6c67a4e96669b284d42b3fa263e4b'},
 'samples/para_square_lane/para_square_lane_reflow.hwpx': {'pdf': 'pdf/para_square_lane/para_square_lane_reflow-2020.pdf',
                                                           'source_sha256': 'ec69ea339b29243b5769c73f3df29b1a23f68c8c9f9b1bc180cd3cfa1bac1900',
                                                           'pdf_sha256': '89f93b32457a0774e733ecc9f3eef578ab9269f73481cb0726a72959be504666',
                                                           'pdf_bytes': 26402,
                                                           'pages': 1,
                                                           'creator': 'Hwp 2020 0.0.0.0',
                                                           'producer': 'Hancom PDF 1.3.0.550',
                                                           'hancom': '2020',
                                                           'hancom_version': '11.0.0.9136',
                                                           'compat': '2022',
                                                           'print_mode': 'hancom2020_pdf_driver_one_up',
                                                           'print_method': 'not recorded',
                                                           'input_preprocess': 'not recorded',
                                                           'job_id': None,
                                                           'reference_evidence': 'mydocs/pr/assets/pr7619_maintainer_20261008/README.md',
                                                           'reference_evidence_sha256': 'cea0d23612c66f9d41fbbce077426bdc922a06b509aeb9f1782680ac3d694b86',
                                                           'secondary_evidence': 'mydocs/pr/assets/issue_7548_reflow_band/README.md',
                                                           'secondary_evidence_sha256': '6ce95cc4da60ce3566aab6f0abbd378fbdc6c67a4e96669b284d42b3fa263e4b'}}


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
    lookup_fields = {"creator", "producer", "secondary_evidence", "secondary_evidence_sha256"}
    expected = {key: value for key, value in entry.items() if key not in lookup_fields}
    if (document["reference_revision"] != FIXED or any(document.get(key) != value for key, value in expected.items())
            or sha256(report).hexdigest() != entry["reference_evidence_sha256"]):
        raise ValueError("The archived square-wrap source or independent Print conditions changed")
    checked_asset(read, FIXED, entry["secondary_evidence"], entry["secondary_evidence_sha256"])
    source = checked_asset(read, FIXED, path, entry["source_sha256"])
    if layout_source(source, document) != entry["compat"]:
        raise ValueError("The saved source layout changed")
    verify_source(source, accept_empty_layout_field=True)
    printed = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    if len(printed) != entry["pdf_bytes"]:
        raise ValueError("The archived Print byte count changed")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                1, entry["creator"], entry["producer"]):
            raise ValueError("The independent Print metadata changed")
        with closing(pdf[0]) as page:
            if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                raise ValueError("The original A4 sheet changed")
