"""Bind seven frozen HWPX originals to their independently preserved Hancom Prints."""

from contextlib import closing
from hashlib import sha256

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
ORIGINALS = {'pdf/issue8153-print-codec-controls-20261022/photo-format-full.hwpx': {'pdf': 'pdf/issue8153-print-codec-controls-20261022/photo-format-full-2024.pdf',
                                                                        'source_sha256': '176d4f6948b196680c39a45763499155afa8a8740024590ce5d9d6281a84082b',
                                                                        'pdf_sha256': 'e4588c3feda9e5f61848d8cc28d36a74ecc1a668d3c3c7ded296d9da08a3b554',
                                                                        'pdf_bytes': 116569,
                                                                        'pages': 1,
                                                                        'creator': 'Hancom PDF 1.3.0.550',
                                                                        'producer': 'Hancom PDF 1.3.0.550',
                                                                        'hancom': '2024',
                                                                        'hancom_version': '13.0.0.3901',
                                                                        'compat': '2022',
                                                                        'print_mode': 'frame_print_to_pdf_ex_one_up',
                                                                        'print_method': 0,
                                                                        'input_preprocess': 'none',
                                                                        'job_id': 'cc68c5e8-6b67-4dc3-a4ab-85ce5e460971',
                                                                        'reference_evidence': 'pdf/issue8153-print-codec-controls-20261022/README.md',
                                                                        'reference_evidence_sha256': '5ea0b7d7588e17682490a04664e6f55d41be616a08a07b58cec1324b4f07a22f'},
 'pdf/issue8153-print-codec-controls-20261022/photo-format-crop.hwpx': {'pdf': 'pdf/issue8153-print-codec-controls-20261022/photo-format-crop-2024.pdf',
                                                                        'source_sha256': '0600630f171fe8ed06ae425a037bf93c930e190df0b920a4c36f94178413b152',
                                                                        'pdf_sha256': '5984b4aaf6b5a0662af0604701ddb098edc73b4a8dfbbd2d4de7e8073068d932',
                                                                        'pdf_bytes': 48607,
                                                                        'pages': 1,
                                                                        'creator': 'Hancom PDF 1.3.0.550',
                                                                        'producer': 'Hancom PDF 1.3.0.550',
                                                                        'hancom': '2024',
                                                                        'hancom_version': '13.0.0.3901',
                                                                        'compat': '2022',
                                                                        'print_mode': 'frame_print_to_pdf_ex_one_up',
                                                                        'print_method': 0,
                                                                        'input_preprocess': 'none',
                                                                        'job_id': '1ef71c45-b45f-4172-b1b2-8e1643810e70',
                                                                        'reference_evidence': 'pdf/issue8153-print-codec-controls-20261022/README.md',
                                                                        'reference_evidence_sha256': '5ea0b7d7588e17682490a04664e6f55d41be616a08a07b58cec1324b4f07a22f'},
 'mydocs/pr/assets/issue_8382/followup8438/headerrow.hwpx': {'pdf': 'pdf/issue8149/headerrow-2020.pdf',
                                                             'source_sha256': 'be1cd139194f172f6a60a119b764d9e8d9b53ab3055643cecb9d9f4f49e8189b',
                                                             'pdf_sha256': '9dc2672ff3cbb0a6b1426eed8a87b1b355b7db202b090010d97b65ce46f067b9',
                                                             'pdf_bytes': 51232,
                                                             'pages': 31,
                                                             'creator': 'Hwp 2020 0.0.0.0',
                                                             'producer': 'Hancom PDF 1.3.0.550',
                                                             'hancom': '2020',
                                                             'hancom_version': 'not recorded',
                                                             'compat': '2022',
                                                             'print_mode': 'not recorded',
                                                             'print_method': 'not recorded',
                                                             'input_preprocess': 'not recorded',
                                                             'job_id': None,
                                                             'reference_evidence': 'mydocs/pr/assets/review_8438_followup/final-original-inputs/README.md',
                                                             'reference_evidence_sha256': 'cf08b5c53fbdc4f3fb6ca443959d7f84d3c1ef144c1ee8194c38e967b6f4c23c'},
 'mydocs/pr/assets/issue_8382/followup8438/reservefit.hwpx': {'pdf': 'pdf/issue8149/reservefit-2020.pdf',
                                                              'source_sha256': '0646aa2d30657698657b5f93a0445145a5fdf044127e9091093e44b3167426b3',
                                                              'pdf_sha256': '479c4085f39e88e87f2be31780c2d66ecc2bdee9a5f3b77da7cbd6798046c0e4',
                                                              'pdf_bytes': 117565,
                                                              'pages': 65,
                                                              'creator': 'Hwp 2020 0.0.0.0',
                                                              'producer': 'Hancom PDF 1.3.0.550',
                                                              'hancom': '2020',
                                                              'hancom_version': 'not recorded',
                                                              'compat': '2022',
                                                              'print_mode': 'not recorded',
                                                              'print_method': 'not recorded',
                                                              'input_preprocess': 'not recorded',
                                                              'job_id': None,
                                                              'reference_evidence': 'mydocs/pr/assets/review_8438_followup/final-original-inputs/README.md',
                                                              'reference_evidence_sha256': 'cf08b5c53fbdc4f3fb6ca443959d7f84d3c1ef144c1ee8194c38e967b6f4c23c'},
 'mydocs/pr/assets/issue_8382/followup8438/rowfit.hwpx': {'pdf': 'pdf/issue8149/rowfit-2020.pdf',
                                                          'source_sha256': '6af8e65e6c19c488788577b0ee729d113e7e8b62ac9258c97d5ad99f82b15436',
                                                          'pdf_sha256': '85b2430460538dd0a5ca39bc4eb940029153a46e034504a80e86b147338b2d43',
                                                          'pdf_bytes': 67463,
                                                          'pages': 33,
                                                          'creator': 'Hwp 2020 0.0.0.0',
                                                          'producer': 'Hancom PDF 1.3.0.550',
                                                          'hancom': '2020',
                                                          'hancom_version': 'not recorded',
                                                          'compat': '2022',
                                                          'print_mode': 'not recorded',
                                                          'print_method': 'not recorded',
                                                          'input_preprocess': 'not recorded',
                                                          'job_id': None,
                                                          'reference_evidence': 'mydocs/pr/assets/review_8438_followup/final-original-inputs/README.md',
                                                          'reference_evidence_sha256': 'cf08b5c53fbdc4f3fb6ca443959d7f84d3c1ef144c1ee8194c38e967b6f4c23c'},
 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/metafile-golden-controls.hwpx': {'pdf': 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/metafile-golden-controls-2020.pdf',
                                                                                             'source_sha256': 'baa07cb609edacc7138d201151234becb9e7a50ab6ac318a0c9bd56229ebf120',
                                                                                             'pdf_sha256': 'b8ec430d16e8819c6457799954dee4c98fc87c0daa318929f6da3c96208a8b9e',
                                                                                             'pdf_bytes': 6162,
                                                                                             'pages': 1,
                                                                                             'creator': 'Hwp 2020 '
                                                                                                        '0.0.0.0',
                                                                                             'producer': 'Hancom PDF '
                                                                                                         '1.3.0.550',
                                                                                             'hancom': '2020',
                                                                                             'hancom_version': 'not '
                                                                                                               'recorded',
                                                                                             'compat': '2022',
                                                                                             'print_mode': 'not '
                                                                                                           'recorded',
                                                                                             'print_method': 'not '
                                                                                                             'recorded',
                                                                                             'input_preprocess': 'not '
                                                                                                                 'recorded',
                                                                                             'job_id': None,
                                                                                             'reference_evidence': 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/README.md',
                                                                                             'reference_evidence_sha256': 'dc7d40be41a4f5fe6f10c786934e212e8d0770a31d2ef1d65556c2abb56af86d'},
 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/metafile-mime-control.hwpx': {'pdf': 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/metafile-mime-control-2020.pdf',
                                                                                          'source_sha256': 'b91cc0a6012b486575bcbaadf0413d42749ab93f1c712b76ff2aa82bced9de1e',
                                                                                          'pdf_sha256': '095763ef5210d61a4a02658bcb8250f405f533cb6a158b0c74517fec4d36e969',
                                                                                          'pdf_bytes': 6162,
                                                                                          'pages': 1,
                                                                                          'creator': 'Hwp 2020 '
                                                                                                     '0.0.0.0',
                                                                                          'producer': 'Hancom PDF '
                                                                                                      '1.3.0.550',
                                                                                          'hancom': '2020',
                                                                                          'hancom_version': 'not '
                                                                                                            'recorded',
                                                                                          'compat': '2022',
                                                                                          'print_mode': 'not '
                                                                                                        'recorded',
                                                                                          'print_method': 'not '
                                                                                                          'recorded',
                                                                                          'input_preprocess': 'not '
                                                                                                              'recorded',
                                                                                          'job_id': None,
                                                                                          'reference_evidence': 'mydocs/pr/assets/issue7445/remaining-regressions-20261019/README.md',
                                                                                          'reference_evidence_sha256': 'dc7d40be41a4f5fe6f10c786934e212e8d0770a31d2ef1d65556c2abb56af86d'}}


def matches(report, source):
    return source in ORIGINALS and ORIGINALS[source]["reference_evidence"] == report


def print_conditions(source):
    entry = ORIGINALS[source]
    return entry["hancom_version"], entry["print_mode"], entry["print_method"]


def print_engine(source):
    return ORIGINALS[source]["hancom"]


def print_preprocess(source):
    return ORIGINALS[source]["input_preprocess"]

def verify_print(document, report, read, verify_source):
    import pypdfium2

    source = document["input"]
    entry = ORIGINALS[source]
    fields = {key: value for key, value in entry.items() if key not in {"creator", "producer"}}
    if (document["reference_revision"] != FIXED or any(document.get(key) != value for key, value in fields.items())
            or sha256(report).hexdigest() != entry["reference_evidence_sha256"]):
        raise ValueError("The independently reviewed Print record differs from the original")
    source_bytes = checked_asset(read, FIXED, source, entry["source_sha256"])
    if layout_source(source_bytes, document) != entry["compat"]:
        raise ValueError("The original saved layout generation changed")
    verify_source(source_bytes)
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
