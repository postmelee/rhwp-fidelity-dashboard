"""Verify exact contributor Print pairs for page layout controls."""

from contextlib import closing
from hashlib import sha256
import json

from indexed_print import checked_asset, layout_source


FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
UNRECORDED = "not recorded"
VISUAL_INPUTS = "mydocs/pr/assets/open9_integration_20261119/visual-inputs.json"
VISUAL_INPUTS_SHA256 = "79045bb8d89dea76b5c8f560383afa1102270fe65b797c3921adffa59006a721"
ORIGINALS = {'samples/issue7216/short_table_after.hwpx': {'head': '4041972c2576e7d53494dc1fa27339a08f9de95a',
                                              'pdf': 'samples/issue7216/short_table_after-2020.pdf',
                                              'source_sha256': '876bbe995ce2ee557fae43c873e1a3aa78208d966cda8ce69245826ff7e0864e',
                                              'pdf_sha256': 'b541fa0aafc2bd402ea68b2fcb78066219363dcb018f0f17d877fe314e03f29c',
                                              'pages': 1,
                                              'review': 'mydocs/pr/archives/pr_7233_review.md',
                                              'engine': '2020',
                                              'version': 'not recorded',
                                              'compat': '2022',
                                              'creator': 'Hwp 2020 0.0.0.0'},
 'samples/issue7216/short_table_before.hwpx': {'head': '4041972c2576e7d53494dc1fa27339a08f9de95a',
                                               'pdf': 'samples/issue7216/short_table_before-2020.pdf',
                                               'source_sha256': '8a3f935463e5095ff28e8e939865ba1e505e492fe485fb8c67684a7613beb12b',
                                               'pdf_sha256': 'f179ddb745dc08589d6b16f3c54931477e96dfc2af00f217b1d19c412538edd1',
                                               'pages': 1,
                                               'review': 'mydocs/pr/archives/pr_7233_review.md',
                                               'engine': '2020',
                                               'version': 'not recorded',
                                               'compat': '2022',
                                               'creator': 'Hwp 2020 0.0.0.0'},
 'samples/issue7216/tall_table_after.hwpx': {'head': '4041972c2576e7d53494dc1fa27339a08f9de95a',
                                             'pdf': 'samples/issue7216/tall_table_after-2020.pdf',
                                             'source_sha256': 'ba2ec290b1406476431c9be2421147d7c500f614138f94b5cde78a4158409f9f',
                                             'pdf_sha256': '9610f80615236c298575c34db74819a4407e330be4322aef0c504fb8d1913ca7',
                                             'pages': 2,
                                             'review': 'mydocs/pr/archives/pr_7233_review.md',
                                             'engine': '2020',
                                             'version': 'not recorded',
                                             'compat': '2022',
                                             'creator': 'Hwp 2020 0.0.0.0'},
 'samples/issue7232/cell_align_justify.hwpx': {'head': '050394e006d4e838d10c4c2d0e05220ad7846b66',
                                               'pdf': 'samples/issue7232/cell_align_justify-2020.pdf',
                                               'source_sha256': 'aae71df3733cf3161f54ebb44e586e548a643215481f1dba3adf2f238a255e34',
                                               'pdf_sha256': '825ebaf02e78e2eacd572638b767fd3a98e87536a303662ff7bd5bfc8367beeb',
                                               'pages': 1,
                                               'review': 'mydocs/pr/archives/pr_7244_review_impl.md',
                                               'engine': '2020',
                                               'version': '11.0.0.9136',
                                               'compat': '2022',
                                               'creator': 'Hwp 2020 0.0.0.0'},
 'samples/issue7232/cell_align_left.hwpx': {'head': '050394e006d4e838d10c4c2d0e05220ad7846b66',
                                            'pdf': 'samples/issue7232/cell_align_left-2020.pdf',
                                            'source_sha256': 'e3a1a27bf429b4464f50ce280c3ed154e878816d1823215ce64c7a26511e5ffd',
                                            'pdf_sha256': '43bab6e2141dffd9dd87c2931040f4a329b84c9b099f3decd2227deab130d381',
                                            'pages': 1,
                                            'review': 'mydocs/pr/archives/pr_7244_review_impl.md',
                                            'engine': '2020',
                                            'version': '11.0.0.9136',
                                            'compat': '2022',
                                            'creator': 'Hwp 2020 0.0.0.0'},
 'samples/issue9060/a1-small-top-para-offset.hwpx': {'head': '8253c9bfc93998439b3efe12c213a26e3d1ebc5b',
                                                     'pdf': 'pdf/issue9060/a1-small-top-para-offset-2024.pdf',
                                                     'source_sha256': '83b6a5577e3541c3c49c10609b6881878dc38e76091c59b092f0c11c67e9d524',
                                                     'pdf_sha256': '12c88cc4100a91788bbaed4e85dead2696186f01b6b99ad47a6a3e8ea6b580f3',
                                                     'pages': 2,
                                                     'review': 'mydocs/pr/archives/pr_9182_review.md',
                                                     'engine': '2024',
                                                     'version': 'not recorded',
                                                     'compat': '2024',
                                                     'creator': 'Hancom PDF 1.3.0.550'},
 'samples/issue9060/t34-rows4000-para-offset-split.hwpx': {'head': '8253c9bfc93998439b3efe12c213a26e3d1ebc5b',
                                                           'pdf': 'pdf/issue9060/t34-rows4000-para-offset-split-2024.pdf',
                                                           'source_sha256': 'e3a546b5b49a7d1bd34cb7532ebd5cbc6d25b7894eab9754133a0b4f9c113e16',
                                                           'pdf_sha256': 'd584d2d4a71f4f98efb3eb5ba1248b6dfcaa64fb7c7dcf4c530b11820523e10f',
                                                           'pages': 2,
                                                           'review': 'mydocs/pr/archives/pr_9182_review.md',
                                                           'engine': '2024',
                                                           'version': 'not recorded',
                                                           'compat': '2024',
                                                           'creator': 'Hancom PDF 1.3.0.550'}}


def matches(report, source):
    return source in ORIGINALS and report == ORIGINALS[source]["review"]


def print_engine(source):
    return ORIGINALS[source]["engine"]


def print_conditions(source):
    return ORIGINALS[source]["version"], UNRECORDED, UNRECORDED


def fields(source):
    entry = ORIGINALS[source]
    return {key: entry[key] for key in ("pdf", "source_sha256", "pdf_sha256", "pages")}


def verify_print(row, report, read, verify_hwpx):
    import pypdfium2

    source = row["input"]
    if not matches(row["reference_evidence"], source):
        raise ValueError("Unknown archived page-layout original")
    entry = ORIGINALS[source]
    expected = dict(fields(source), reference_revision=FIXED, reference_evidence_sha256=sha256(report).hexdigest(),
                    hancom=entry["engine"], hancom_version=entry["version"], print_mode=UNRECORDED,
                    print_method=UNRECORDED, input_preprocess=UNRECORDED, compat=entry["compat"])
    if any(row.get(key) != value for key, value in expected.items()):
        raise ValueError("The archived original, printout, or recorded conditions differ")
    note = report.decode()
    if source not in note or entry["pdf"] not in note:
        raise ValueError("The independent review names a different source or PDF")
    original = checked_asset(read, FIXED, source, entry["source_sha256"])
    pdf = checked_asset(read, FIXED, entry["pdf"], entry["pdf_sha256"])
    checked_asset(read, entry["head"], source, entry["source_sha256"])
    checked_asset(read, entry["head"], entry["pdf"], entry["pdf_sha256"])
    if len(pdf) != row["pdf_bytes"] or layout_source(original, row) != entry["compat"]:
        raise ValueError("The source layout or printed byte length changed")
    if entry["engine"] == "2024":
        visual_inputs = json.loads(checked_asset(read, FIXED, VISUAL_INPUTS, VISUAL_INPUTS_SHA256))
        exact = [item for item in visual_inputs if item["pr"] == 9182 and item["source"] == source]
        if len(exact) != 1 or (exact[0]["source_sha256"], exact[0]["path"], exact[0]["sha256"],
                               exact[0]["meta"]["Pages"]) != (entry["source_sha256"], entry["pdf"],
                                                             entry["pdf_sha256"], str(entry["pages"])):
            raise ValueError("The integration retained a different 2024 original or printout")
    verify_hwpx(original, accept_empty_layout_field=True)
    with pypdfium2.PdfDocument(pdf) as document:
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (
                entry["pages"], entry["creator"], "Hancom PDF 1.3.0.550"):
            raise ValueError("The PDF producer or page count changed")
        for index in range(len(document)):
            with closing(document[index]) as page:
                if page.get_size() != (595, 841) or page.get_rotation() or page.get_cropbox() != page.get_mediabox():
                    raise ValueError("The PDF page is outside the verified A4 printout")
