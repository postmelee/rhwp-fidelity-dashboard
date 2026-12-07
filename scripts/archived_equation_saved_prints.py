"""Verify the exact independently printed Hancom 2024 equation HWP controls."""

from contextlib import closing
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import PurePosixPath
import re
from struct import unpack_from
import zlib

from hwp_print_alias import BLANK_STREAMS, records, verify_self_contained_hwp
from indexed_print import checked_asset, layout_source

BASE = "pdf/issue7642-extended-base-script-diagnostic"
CROSS = "pdf/issue7642-cross-version-reference-diagnostic"
METRICS = "tests/fixtures/equation-font-metrics"
OPERATOR = f"{METRICS}/operator-script-saved-2024.hwp"
STRUCTURE = f"{METRICS}/hancom-structure-saved-2024.hwp"
FIGURE = "pdf/issue7642-figure-space-diagnostic/figure-space-2024.hwp"
LOGICAL = "pdf/issue7642-logical-symbol-diagnostic-20261017"
LOGICAL_JOBS = {f"{LOGICAL}/logical-symbol-matrix-saved-2024.hwp": "원본 Print job:",
                f"{LOGICAL}/logical-symbol-isolated-fractions-saved-2024.hwp": "중괄호 Print job:"}
EDIT = "samples/issue7899/exam_math_8-edited.hwp"
SWEEP = "mydocs/pr/assets/issue7642/final_sweep_20261019/summary.tsv"
STROKE_REVIEW = "mydocs/pr/assets/issue7642-independent-diagnostics"
STROKE_STAGES = {
    "pdf/issue7642-negation-contract/negation-contract-2024.hwp": (81, None),
    "pdf/issue7642-negation-contract/negation-contract-2024-v2.hwp": (81, None),
    "pdf/issue7642-not-operand-diagnostic/not-operand-2024.hwp": (82, "## 독립 출력의 관측값과 후보 구현"),
    "pdf/issue7642-not-glyph-frame/not-glyph-frame-2024.hwp": (83, "## 추가 Print와 후보 구현"),
}
SPACE = "pdf/issue7642-explicit-space-term-diagnostic-20261017/explicit-space-terms-saved-2024.hwp"
VECTOR = "pdf/issue7642-vector-operator-gap-diagnostic-20261017/vector-operator-gaps-saved-2024.hwp"
JUSTIFY = "mydocs/pr/assets/issue7642/independent_controls_20261019/kopub-justify-controls-saved-2024.hwp"
SWEEP_STAGES = {SPACE: (2229, "explicit-space-terms", 6), VECTOR: (2244, "vector-operator-gaps", 12),
                JUSTIFY: (3679, "kopub-justify-controls-saved", 1)}
V8 = f"{BASE}/extended-base-script-v8-2024.hwp"
V8_NOTE = "mydocs/working/task_m100_7642_stage172.md"
VERSION = "13.0.0.3901"
MODE = "frame_print_to_pdf_ex_one_up"
UNKNOWN = "not recorded"
JOB = re.compile(r"`([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})`")
SHA = re.compile(r"`([0-9a-f]{64})`")
ARCHIVE = {f"{BASE}/extended-base-script{version}-2024.hwp":
           (V8_NOTE if version == "-v8" else f"{BASE}/README.md",
            f"{BASE}/extended-base-script{version}-2024.pdf", pages)
           for version, pages in zip(("", *(f"-v{i}" for i in range(2, 12))),
                                     (1, 1, 1, 4, 5, 2, 3, 2, 4, 5, 2), strict=True)}
ARCHIVE.update({f"{CROSS}/{lane}-resaved-hancom-2024.hwp":
                (f"{CROSS}/README.md", f"{CROSS}/{lane}-resaved-hancom-2024.pdf", pages)
                for lane, pages in (("catalog", 18), ("structural", 30))})
ARCHIVE[OPERATOR] = (f"{METRICS}/HANCOM_OPERATOR_SCRIPTS.md", f"{METRICS}/operator-script-saved-2024.pdf", 8)
ARCHIVE[EDIT] = ("samples/issue7899/README.md", "samples/issue7899/exam_math_8-edited-2020.pdf", 1)
ARCHIVE[STRUCTURE] = (f"{METRICS}/HANCOM_STRUCTURE_DIAGNOSTIC.md", STRUCTURE.removesuffix(".hwp") + ".pdf", 16)
ARCHIVE[FIGURE] = ("pdf/issue7642-figure-space-diagnostic/README.md", FIGURE.removesuffix(".hwp") + ".pdf", 1)
ARCHIVE.update({source: (f"{LOGICAL}/HANCOM_LOGICAL_TERM_PRINT.md", source.removesuffix(".hwp") + ".pdf", 6)
                for source in LOGICAL_JOBS})
ARCHIVE.update({source: (f"mydocs/working/task_m100_7642_stage{stage}.md", source.removesuffix(".hwp") + ".pdf", pages)
                for source, (stage, _, pages) in SWEEP_STAGES.items()})
ARCHIVE.update({source: (f"mydocs/working/task_m100_7642_stage{stage}.md", source.removesuffix(".hwp") + ".pdf", 1)
                for source, (stage, _) in STROKE_STAGES.items()})


def matches(report, source):
    return source in ARCHIVE and ARCHIVE[source][0] == report


def print_conditions(source):
    if source not in ARCHIVE:
        raise ValueError("Unknown saved equation Print")
    if source == EDIT:
        return "11.0.0.9136", "one-up", UNKNOWN
    return VERSION, UNKNOWN if source == VECTOR else MODE, 0

def print_engine(source):
    return "2020" if source == EDIT else "2024"

def print_preprocess(source):
    return "none" if source == EDIT else UNKNOWN


def record_values(note, marker, pattern):
    line, = [line for line in note.splitlines() if marker in line]
    value, = pattern.findall(line)
    return value


def archived_digests(source, raw, read, revision):
    note = raw.decode()
    if source == EDIT:
        if "같은 편집 저장본을 한컴 2020 11.0.0.9136에서 preprocessing 없이 one-up Print한 1쪽 기준" not in note:
            raise ValueError("The exact #7899 edited-input Print is not attested")
        return (record_values(note, "| 편집 저장본 |", SHA),
                record_values(note, "| 독립 한컴 Print |", SHA), None, record_values(note, "MCP job은", JOB))
    _, expected_mode, _ = print_conditions(source)
    if VERSION not in note or (expected_mode != UNKNOWN and expected_mode not in note) or not re.search(r"(?i)(?:print[ _]?method|pdf_print_method)[` :=]*0(?![0-9])", note):
        raise ValueError("The original saved HWP Print conditions differ")
    _, pdf, _ = ARCHIVE[source]
    if source in SWEEP_STAGES:
        _, key, pages = SWEEP_STAGES[source]
        rows = csv.DictReader(StringIO(read(revision, SWEEP).decode()), delimiter="\t")
        row, = [row for row in rows if row["input"] == source and row["key"] == key]
        if (row["pdf"], row["pages"], row["compat"]) != (pdf, str(pages), "2024"):
            raise ValueError("The final paired sweep binds another saved equation original")
        source_sha, pdf_sha = row["input_sha256"], row["pdf_sha256"]
        if source == JUSTIFY:
            if ("저장본은 별도 `target pdf`" not in note or
                    "1쪽 출력했다(`stage3673-kopub-justify-print`)" not in note or
                    "/stage3672-kopub-justify-save/" not in row["executed_input"] or
                    "/stage3673-kopub-justify-print/" not in row["executed_pdf"]):
                raise ValueError("The KoPub justified PDF was not attested as printing the saved input")
            save_job = print_job = None
        elif source == SPACE:
            proof = note.split("## 독립 Print가 구분한 경계", 1)[1].split("\n\n", 2)[1]
            if "그 저장본의 6쪽 Print PDF" not in proof:
                raise ValueError("The explicit-space Print was not linked to the saved input")
            save_job, print_job = JOB.findall(proof)
        else:
            if "`vector-operator-gaps`의 XML 원본·한컴 저장 HWP·Print PDF" not in note:
                raise ValueError("The vector Print was not tied to the saved input")
            save_job, print_job = None, record_values(note, "Print job `", JOB)
    elif source in STROKE_STAGES:
        review = read(revision, f"{STROKE_REVIEW}/README.md").decode()
        if ("이를 한컴에서 정상 저장한 HWP, 저장본의 Print PDF" not in review or
                f"`{PurePosixPath(source).parent}/`" not in review):
            raise ValueError("The archived stroke project does not identify the saved HWP as the Print input")
        listed = json.loads(read(revision, f"{STROKE_REVIEW}/file-inventory.json"))["files"]
        source_row, = [row for row in listed if row["path"] == source]
        pdf_row, = [row for row in listed if row["path"] == pdf]
        source_sha, pdf_sha = source_row["sha256"], pdf_row["sha256"]
        _, heading = STROKE_STAGES[source]
        if heading:
            record = note.split(heading, 1)[1].split("\n\n", 2)[1]
            save_job, print_job = JOB.findall(record)
            if pdf_sha not in record:
                raise ValueError("The archived stroke job names a different Print")
        else:
            if "`negation-contract-2024.hwp` / PDF" not in note or "각 v2 쌍이다." not in note:
                raise ValueError("The original and v2 negation Prints are not individually attested")
            save_job = print_job = None
    elif source == V8:
        if "그 저장 HWP와 Print PDF는 같은 폴더" not in note:
            raise ValueError("The v8 Print does not identify its saved HWP")
        source_sha = record_values(note, "HWP SHA-256:", SHA)
        pdf_sha = record_values(note, "PDF SHA-256:", SHA)
        save_job = record_values(note, "저장 job:", JOB)
        print_job = record_values(note, "Print job:", JOB)
    elif source == OPERATOR:
        if "PDF는 RHWP 출력이나 PDF 저장 기능으로 만들지 않았다." not in note:
            raise ValueError("The operator's independent Print process is absent")
        source_sha = record_values(note, f"| `{PurePosixPath(source).name}`", SHA)
        pdf_sha = record_values(note, f"| `{PurePosixPath(pdf).name}`", SHA)
        save_job = record_values(note, "정상 저장 job:", JOB)
        print_job = record_values(note, "독립 Print job:", JOB)
    elif source == STRUCTURE:
        if "그 저장본을 별도 Print 경로로 출력했다." not in note:
            raise ValueError("The structure Print does not identify the exact saved HWP")
        def listed_sha(asset):
            name = PurePosixPath(asset).name
            match, = re.findall(r"\]\(" + re.escape(name) + r"\):[^\n]*\n  SHA-256 `([0-9a-f]{64})`\.", note)
            return match
        source_sha, pdf_sha = listed_sha(source), listed_sha(pdf)
        save_job = record_values(note, "- 저장: job", JOB)
        print_job = record_values(note, "- Print: job", JOB)
    elif source == FIGURE:
        source_sha = record_values(note, "- figure-space-2024.hwp:", SHA)
        pdf_sha = record_values(note, "- figure-space-2024.pdf:", SHA)
        save_job, print_job = JOB.findall(next(line for line in note.splitlines() if line.startswith("저장 job")))
    elif source in LOGICAL_JOBS:
        if "정상 저장한 HWP와 그 저장본의\n독립 Print PDF다." not in note:
            raise ValueError("The logical term Print does not identify the exact saved HWP")
        source_sha = record_values(note, f"| `{PurePosixPath(source).name}`", SHA)
        pdf_sha = record_values(note, f"| `{PurePosixPath(pdf).name}`", SHA)
        save_job = None
        print_job = record_values(note, LOGICAL_JOBS[source], JOB)
    elif source.startswith(CROSS + "/"):
        if "해당 저장본을\n같은 제품의 Print로 출력했다." not in note:
            raise ValueError("The cross-version archive does not identify its independently printed HWP")
        source_sha = record_values(note, f"| `{source}`", SHA)
        pdf_sha = record_values(note, f"| `{pdf}`", SHA)
        save_job = record_values(note, f"| `{source}`", JOB)
        print_job = record_values(note, f"| `{pdf}`", JOB)
    else:
        if "독립 Print PDF를 함께 보존한다." not in note:
            raise ValueError("The saved HWP and separate Print record are missing")
        name, pdf_name = (PurePosixPath(asset).name for asset in (source, pdf))
        row, = [part for part in re.split(r"(?m)^### 입력 \d+\s*$", note) if f"]({name})" in part]
        source_sha = record_values(row, f"]({name})", SHA)
        pdf_sha = record_values(row, f"]({pdf_name})", SHA)
        save_job = record_values(row, "저장 job:", JOB)
        print_job = record_values(row, "Print job:", JOB)
    if save_job and save_job == print_job:
        raise ValueError("A saved export is not an independent Print job")
    return source_sha, pdf_sha, save_job, print_job


def physical_sheet(original):
    import olefile

    dimensions = set()
    with olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT) as doc:
        flags, = unpack_from("<I", doc.openstream("FileHeader").read(40), 36)
        for path in doc.listdir():
            if not re.fullmatch(r"BodyText/Section[0-9]+", "/".join(path)):
                continue
            section = doc.openstream(path).read()
            if flags & 1:
                section = zlib.decompress(section, -15)
            for tag, page in records(section):
                if tag != 73:
                    continue
                if len(page) != 40:
                    raise ValueError("Unexpected saved PageDef size")
                width, height = (value / 100 for value in unpack_from("<II", page))
                landscape = unpack_from("<I", page, 36)[0] & 1
                dimensions.add((height, width) if landscape else (width, height))
    expected, = dimensions
    return expected


def verify_print(doc, raw, read, script_hash):
    import pypdfium2

    source = doc["input"]
    if not matches(doc["reference_evidence"], source):
        raise ValueError("Unreviewed saved equation Print")
    _, pdf, pages = ARCHIVE[source]
    conditions = ("pdf", "pages", "compat", "hancom", "hancom_version", "print_mode", "print_method", "input_preprocess")
    version, mode, method = print_conditions(source)
    engine = print_engine(source)
    compat = "2022" if source == EDIT else "2024"
    if (tuple(doc[key] for key in conditions) != (pdf, pages, compat, engine, version, mode, method, print_preprocess(source))
            or type(doc["print_method"]) is not type(method)):
        raise ValueError("The verified saved HWP Print conditions differ")
    revision = doc["reference_revision"]
    source_sha, pdf_sha, _, print_job = archived_digests(source, raw, read, revision)
    if (doc["source_sha256"], doc["pdf_sha256"], doc.get("job_id")) != (source_sha, pdf_sha, print_job):
        raise ValueError("The original saved equation input, Print PDF or job digest differs")
    original = checked_asset(read, revision, source, source_sha)
    printed = checked_asset(read, revision, pdf, pdf_sha)
    if layout_source(original, doc) != compat or len(printed) != doc["pdf_bytes"]:
        raise ValueError("The saved layout generation or Print length differs")
    blank = {name: read(revision, f"src/parser/hwpx/blank2010_assets/{filename}")
             for name, filename in BLANK_STREAMS.items()}
    flagged_stock = {OPERATOR, STRUCTURE, *LOGICAL_JOBS, *SWEEP_STAGES}
    blank["DocOptions/_LinkDoc"] = bytes(520) + b"\x01" + bytes(3) if source in flagged_stock else bytes(524)
    if source == EDIT:
        import olefile

        with olefile.OleFileIO(BytesIO(original), raise_defects=olefile.DEFECT_INCORRECT) as document:
            script = document.openstream("Scripts/DefaultJScript").read(257)
        if len(script) > 256 or sha256(script).hexdigest() != script_hash:
            raise ValueError("The approved inert Hancom script template differs")
        blank["Scripts/DefaultJScript"] = script
    verify_self_contained_hwp(original, blank)
    expected = physical_sheet(original)
    with pypdfium2.PdfDocument(printed) as document:
        product = "Hancom PDF 1.3.0.550"
        creator = "Hwp 2020 0.0.0.0" if source == EDIT else product
        if (len(document), document.get_metadata_value("Creator"), document.get_metadata_value("Producer")) != (pages, creator, product):
            raise ValueError("The archived PDF producer or page count differs")
        for index in range(pages):
            with closing(document[index]) as page:
                if (page.get_cropbox() != page.get_mediabox() or page.get_rotation() != 0
                        or any(abs(actual - value) > 2 for actual, value in zip(page.get_size(), expected, strict=True))):
                    raise ValueError("The original saved equation Print crops or changes the physical sheet")
