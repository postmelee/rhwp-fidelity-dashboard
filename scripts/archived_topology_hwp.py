"""Authenticate the three directly printed #7998 generated HWP originals."""

from io import BytesIO
import json

from archived_coanchored_hwp import verify_twinned_pages
from hwp_print_alias import verify_self_contained_hwp
from indexed_print import MODES, checked_asset


FOLDER = "pdf/issue7998/cell-regions/topology"
REPORT = f"{FOLDER}/provenance.json"
INPUTS = {f"{FOLDER}/edited/{name}.hwp" for name in ("colspan-into", "colspan-split", "rowspan-merge-row")}


def matches(report, source):
    return report == REPORT and source in INPUTS


def own_print(archive, path):
    name = path.removeprefix(f"{FOLDER}/")
    generated, = [row for row in archive["generatedInputs"] if row["input"] == name]
    receipt, = [row for row in archive["independentPrints"] if row["printedInput"] == path]
    fields = ("source", "engine", "hancomVersion", "printMethod", "outputMode", "pageCount", "printedInputSha256")
    if (tuple(receipt[key] for key in fields) != ("automated Hancom Print", "2020", "11.0.0.9136", 0,
                                                   MODES["2020"][1], 1, generated["sha256"])
            or type(receipt["printMethod"]) is not int or generated["identical"] is not True
            or generated["reproducedSha256"] != generated["sha256"]):
        raise ValueError("The #7998 generated original or independent Print settings differ")
    return generated, receipt


def verify_print(doc, raw, read, verify_hwpx):
    import olefile
    import pypdfium2

    path, revision = doc["input"], doc["reference_revision"]
    archive = json.loads(raw)
    # v0.9.1 Visual Sweep specifies layout 2022 for Hancom 2020 Print.
    fields = ("hancom", "hancom_version", "print_mode", "print_method", "input_preprocess", "compat", "pages")
    if (not matches(doc["reference_evidence"], path) or archive["issue"] != 7998 or archive["stage"] != 27
            or tuple(doc[key] for key in fields) != ("2020", "11.0.0.9136", MODES["2020"][1], 0,
                                                      "not recorded", "2022", 1)
            or type(doc["print_method"]) is not int or "job_id" in doc):
        raise ValueError("The registered #7998 HWP Print conditions differ")
    _, original = own_print(archive, path)
    if (doc["source_sha256"], doc["pdf"], doc["pdf_sha256"], doc["pdf_bytes"]) != (
            original["printedInputSha256"], original["pdf"], original["sha256"], original["bytes"]):
        raise ValueError("The registered #7998 original and PDF differ from the archive")

    references = []
    for source_path in (path, path + "x"):
        generated, receipt = own_print(archive, source_path)
        source = checked_asset(read, revision, source_path, generated["sha256"])
        pdf = checked_asset(read, revision, receipt["pdf"], receipt["sha256"])
        if (len(source), len(pdf)) != (generated["bytes"], receipt["bytes"]):
            raise ValueError("The #7998 generated original or Print bytes differ")
        if source_path == path:
            with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as hwp:
                if any(parts[0] in {"DocOptions", "Scripts"} for parts in hwp.listdir(storages=True)):
                    raise ValueError("The #7998 generated HWP has script or link storage")
            verify_self_contained_hwp(source, {})
        else:
            verify_hwpx(source, accept_empty_layout_field=True)
        with pypdfium2.PdfDocument(pdf) as printed:
            if len(printed) != 1 or printed.get_metadata_value("Creator") != "Hwp 2020 0.0.0.0":
                raise ValueError("The actual #7998 Hancom Print metadata differ")
        references.append(pdf)
    if references[0] == references[1]:
        raise ValueError("The #7998 HWP and HWPX must have separate archived Prints")
    return verify_twinned_pages(*references, 1)
