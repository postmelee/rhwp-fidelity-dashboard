"""Verify the exact #8642 original HWP and its archived 109-page Hancom Print."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import re
from struct import unpack_from
from urllib.parse import urlsplit

from archived_declaration_hwp import pdf_uri_digests
from archived_next10_formula import RESULT
from hwp_print_alias import verify_self_contained_hwp
from indexed_print import checked_asset

FIXED = "2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0"
ROOT = "mydocs/pr/assets/planet6897_20261106"
SOURCE = f"{ROOT}/pr8642/report-838-original.hwp"
SOURCE_SHA = "686146869f9eae267c1f2ac7d82c9fa2bc0615c36a727687a2e2cf0985b6d207"
PDF = "pdf/planet6897-20261106/pr8642/report-838-original-2020.pdf"
PDF_SHA = "c4fa3f7de6e276850daa648216346d5c4564a93dbcd4dbb10494b18c6ee71ed9"
REPORT = f"{ROOT}/pr8642/report-838-print-reference.md"
REPORT_SHA = "11d881ec6b256c5998587c3df04f0436a076e4a20c338f684bc5b410b77761cd"
JOB = "70f651a3-93ff-42a3-a3d7-35f2263aa859"
LAYOUT_MANIFESTS = {
    "native": "5329e50967a31d3033c0a7463d4a1466789870c4359130da18318972694d1bd6",
    "wasm": "7fc449a805cf396d314a391100326fea2fc7dbdd525cbef52574cf1bbb4e5fd4",
}
FORMULAS = {"=SUM(?<n>:?<n>)": 12, "=SUM(C?:F?)": 8, "=SUM(ABOVE)": 5}


def matches(report, source):
    return (report, source) == (REPORT, SOURCE)


def print_engine(source):
    return "2020"


def print_conditions(source):
    return "11.0.0.9136", "hancom2020_pdf_driver_one_up", 0


def verify_layout(read):
    for backend, digest in LAYOUT_MANIFESTS.items():
        path = f"{ROOT}/final-b768bee1-20261109/cases/report-838/{backend}-manifest.json"
        record = json.loads(checked_asset(read, FIXED, path, digest))
        provenance = record["provenance"]
        if (provenance["layout_generation"], provenance["hwp"]["sha256"], provenance["pdf"]["sha256"],
                record["pr_review_gate"]["document_page_counts"]) != ("2022", SOURCE_SHA, PDF_SHA, {"rhwp": 109, "pdf": 109}):
            raise ValueError("The archived #8642 compatibility setting belongs to a different original or Print")


def field_command(field, expected_flags, expected_variant):
    if len(field) < 15:
        raise ValueError("Truncated #8642 HWP field")
    flags, variant, count = unpack_from("<IBH", field, 4)
    end = 11 + 2 * count
    if (flags, variant, len(field) - end) != (expected_flags, expected_variant, 4):
        raise ValueError("Unexpected #8642 HWP field flags or length")
    return bytes(field[11:end]).decode("utf-16-le")


def verify_resources(source, printed):
    import olefile

    with olefile.OleFileIO(BytesIO(source), raise_defects=olefile.DEFECT_INCORRECT) as wrapper:
        if wrapper.exists("DocOptions/_LinkDoc") or wrapper.exists("Scripts"):
            raise ValueError("The #8642 original has a linked document or script storage")
    formulas, hyperlinks = Counter(), []

    def local_formula(field):
        command = field_command(field, 0, 8)
        expression, separator, rest = command.partition("??")
        result_format, result_separator, result = rest.partition(";;")
        if (not separator or not result_separator or result_format != "%g," or not RESULT.fullmatch(result)
                or not re.fullmatch(r"=SUM\((?:\?[0-9]+:\?[0-9]+|C\?:F\?|ABOVE)\)", expression)):
            raise ValueError("The #8642 formula is outside the reviewed local sum forms")
        formulas[re.sub(r"[0-9]+", "<n>", expression)] += 1

    def web_annotation(field):
        command = field_command(field, 34816, 0)
        match = re.fullmatch(r"(https?\\://[^\\\s;]+);1;0;0;", command)
        if match is None:
            raise ValueError("The #8642 link is outside the reviewed web annotation form")
        uri = match[1].replace("\\:", ":", 1)
        target = urlsplit(uri)
        if not target.hostname or target.username or target.password:
            raise ValueError("The #8642 link has a different authority form")
        hyperlinks.append(sha256(uri.encode()).hexdigest())

    verify_self_contained_hwp(source, {}, validate_formula=local_formula, validate_hyperlink=web_annotation)
    if formulas != FORMULAS or len(hyperlinks) != 3 or Counter(pdf_uri_digests(printed)) != Counter(hyperlinks):
        raise ValueError("The #8642 archived Print does not match the reviewed controls and links")


def verify_print(doc, report, read):
    import pypdfium2

    version, mode, method = print_conditions(SOURCE)
    expected = dict(input=SOURCE, source_sha256=SOURCE_SHA, pdf=PDF, pdf_sha256=PDF_SHA, pdf_bytes=1066495,
                    pages=109, job_id=JOB, hancom=print_engine(SOURCE), hancom_version=version, print_mode=mode,
                    print_method=method, input_preprocess="not recorded", compat="2022", reference_revision=FIXED,
                    reference_evidence=REPORT, reference_evidence_sha256=REPORT_SHA)
    if any(doc.get(key) != value for key, value in expected.items()) or type(doc["print_method"]) is not int:
        raise ValueError("The #8642 independent Print conditions changed")
    if sha256(report).hexdigest() != REPORT_SHA or not all(value in report.decode() for value in (
            SOURCE_SHA, PDF_SHA, PDF, JOB, version, mode, "pdf_print_method: 0", "1-up 전체 문서 인쇄")):
        raise ValueError("The #8642 archived review does not bind this HWP to its direct Print")
    verify_layout(read)
    source = checked_asset(read, FIXED, SOURCE, SOURCE_SHA)
    pdf = checked_asset(read, FIXED, PDF, PDF_SHA)
    if len(pdf) != expected["pdf_bytes"]:
        raise ValueError("The #8642 independent Print byte count changed")
    with pypdfium2.PdfDocument(pdf) as printed:
        product = (len(printed), printed.get_metadata_value("Creator"), printed.get_metadata_value("Producer"))
        if product != (109, "Hwp 2020 0.0.0.0", "Hancom PDF 1.3.0.550"):
            raise ValueError("The #8642 archived environment or Print page count changed")
        verify_resources(source, printed)
