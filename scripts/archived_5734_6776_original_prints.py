"""Verify the original picture-frame and water-facility Hancom Print records."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from indexed_print import checked_asset, layout_source

FIXED = '2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0'
ORIGINALS = {'samples/issue5734/cell_float_stack_stored_vpos.hwpx': {'pdf': 'pdf/cell_float_stack_stored_vpos-2020.pdf',
                                                         'source_sha256': 'c1fb8e471f295848b8e5ac5043dac13313e633d39a51940e22b776d09a64723b',
                                                         'pdf_sha256': '04265b5080350c29246efb2c8107f30fc3af599f4fab37cc73077182a30885cc',
                                                         'pdf_bytes': 19326,
                                                         'pages': 2,
                                                         'creator': 'Hwp 2022 0.0.0.0',
                                                         'producer': 'Hancom PDF 1.3.0.550',
                                                         'hancom': '2022',
                                                         'hancom_version': 'not recorded',
                                                         'compat': '2022',
                                                         'print_mode': 'not recorded',
                                                         'print_method': 'not recorded',
                                                         'input_preprocess': 'not recorded',
                                                         'job_id': None,
                                                         'reference_evidence': 'mydocs/pr/assets/issue7445/completed-20261009/rebase-7bb143879-20261023/stored-picture-cut-frame/README.md',
                                                         'reference_evidence_sha256': '908b5b2c521a1ddf0c30a79150d54a823ec17eb3e3a9390750d1190c0ba5126a',
                                                         'field_command_sha256': [],
                                                         'secondary_evidence': None,
                                                         'secondary_evidence_sha256': None},
 'samples/issue6776/36367506-water-facility-approval.hwpx': {'pdf': 'pdf/36367506-water-facility-approval-2020.pdf',
                                                             'source_sha256': '62ee54efc7fd9f5fd06cbfdb5843edcdbf84074b05ede5571c15078d4f1b14ab',
                                                             'pdf_sha256': 'fe82e237046659fdd770811dbd30c8f199d155d9737f1a8d0732f19f2049deda',
                                                             'pdf_bytes': 80369,
                                                             'pages': 3,
                                                             'creator': 'Hwp 2022 0.0.0.0',
                                                             'producer': 'Hancom PDF 1.3.0.550',
                                                             'hancom': '2022',
                                                             'hancom_version': '12.0.0.4605',
                                                             'compat': '2022',
                                                             'print_mode': 'not recorded',
                                                             'print_method': 'not recorded',
                                                             'input_preprocess': 'not recorded',
                                                             'job_id': None,
                                                             'reference_evidence': 'mydocs/pr/assets/issue7445/completed-20261009/stage33-20261021/README.md',
                                                             'reference_evidence_sha256': '9707d0ed63d94aa051f5d64b46d846a2393469872c5c7d6ad5e70f8d2bdec6c6',
                                                             'field_command_sha256': ['95d99cc349afb508de52516e6123ca22ef830c1c0efbbeeed3134080b37a8e30'],
                                                             'secondary_evidence': 'samples/issue6776/MANIFEST.json',
                                                             'secondary_evidence_sha256': '8a9c390d71a7cb7289152748049500c4226d308ea65cd0372a1cc0d6280a7d38'}}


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
    evidence_fields = {"creator", "producer", "field_command_sha256", "secondary_evidence", "secondary_evidence_sha256"}
    expected = {key: value for key, value in entry.items() if key not in evidence_fields}
    if (document["reference_revision"] != FIXED or any(document.get(key) != value for key, value in expected.items())
            or sha256(report).hexdigest() != entry["reference_evidence_sha256"]):
        raise ValueError("The archived independent Print conditions changed")
    if entry["secondary_evidence"]:
        checked_asset(read, FIXED, entry["secondary_evidence"], entry["secondary_evidence_sha256"])
    source = checked_asset(read, FIXED, path, entry["source_sha256"])
    if layout_source(source, document) != "2022":
        raise ValueError("The original layout generation changed")
    commands = entry["field_command_sha256"]
    verify_source(source, accept_empty_layout_field=True, local_field_count=len(commands))
    actual = []
    with ZipFile(BytesIO(source)) as package:
        for part in package.namelist():
            if part.startswith("Contents/section") and part.endswith(".xml"):
                actual.extend(sha256((node.text or "").encode()).hexdigest()
                              for node in ElementTree.fromstring(package.read(part)).iter()
                              if node.get("name") == "Command")
    if actual != commands:
        raise ValueError("The archived local field declaration changed")
    printed = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    if len(printed) != entry["pdf_bytes"]:
        raise ValueError("The archived independent Print byte count changed")
    with pypdfium2.PdfDocument(printed) as pdf:
        if (len(pdf), pdf.get_metadata_value("Creator"), pdf.get_metadata_value("Producer")) != (
                entry["pages"], entry["creator"], entry["producer"]):
            raise ValueError("The archived Hancom 2022 Print metadata changed")
        for page_number in range(len(pdf)):
            with closing(pdf[page_number]) as page:
                if tuple(page.get_size()) != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The original A4 Print sheet changed")
