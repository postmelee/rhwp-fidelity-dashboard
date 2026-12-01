"""Verify retained desktop Print receipts and their original paths in the same review."""
import csv
import io
import json
from pathlib import PurePosixPath

from indexed_print import JOB, checked_asset, layout_source, relative


def verify_print_table(doc, raw, path_list):
    saved = doc.get("reference_archive") == "reviewed-desktop-saved-table-v1"
    if saved:
        heading = "보정 검증의 독립 Print 원장"
        conditions = ("아래 입력은 공개 합성 원본의 실제 편집·저장 파생본이다.", "succeeded/result success, engine 2020, "
                      "한컴 11.0.0.9136, Print method 0 및 one-up을 확인했다.", "내려받은 파일의 크기·SHA는 서버 반환과 같다.")
    else:
        heading = "독립 Desktop Print"
        conditions = ("서비스 engine 2020, 실제 한컴 `11.0.0.9136`, Print method `0`, mode `hancom2020_pdf_driver_one_up`.",
                      "내려받은 크기·SHA는 서버 반환값과 일치한다.")
    section = raw.decode().partition("\n## " + heading + "\n")[2].split("\n## ", 1)[0]
    if not all(condition in section for condition in conditions):
        raise ValueError("Desktop Print conditions missing from the job table")
    matches = [r for r in csv.DictReader(io.StringIO(path_list.decode()), delimiter="\t") if r["path"] == doc["input"]]
    if len(matches) != 1 or matches[0]["sha256"] != doc["source_sha256"]:
        raise ValueError("Input was not identified by its full path in this review")
    source = PurePosixPath(doc["input"])
    name = f"`{source}`" if saved else source.name
    if not saved and source.parent.parent.name == "edit-boundary" and name == "edited.hwp":
        if "편집 파생본의 입력은 `edit-boundary/<문서>/edited.hwp`에 있다." not in section:
            raise ValueError("Missing edited input path mapping")
        name = "edited-" + source.parent.name + ".hwp"
    job_column = "job" if saved else "비동기 job"
    header = f"| 입력 | input SHA-256 | {job_column} | PDF | PDF SHA-256 | bytes |"
    if section.count(header) != 1:
        raise ValueError("Expected one source and Print job table")
    table = section.split(header + "\n", 1)[1].split("\n\n", 1)[0].splitlines()[1:]
    row = (f"| {name} | `{doc['source_sha256']}` | `{doc['job_id']}` | `{doc['pdf']}` "
           f"| `{doc['pdf_sha256']}` | {doc['pdf_bytes']} |")
    if table.count(row) != 1 or sum(doc["job_id"] in line for line in table) != 1:
        raise ValueError("Print job does not uniquely match the original, PDF and length")


def verify_download(doc, raw, note):
    if ("HWP/HWPX의 동일 저장본을 한컴오피스 2020 `11.0.0.9136`에서 인쇄했다." not in note.decode()
            or "각 입력 SHA-256·원 생성 source·job·다운로드 PDF SHA-256을 연결한다." not in note.decode()):
        raise ValueError("Missing same-input Print attestation")
    rows = json.loads(raw)
    selected = [r for r in rows if r["input"].endswith("/" + doc["input"])]
    if len(selected) != 1 or sum(r["start"]["job_id"] == doc["job_id"] for r in rows) != 1:
        raise ValueError("Expected one saved input and Print job")
    row = selected[0]
    start, final, download = row["start"], row["last_status"], row["download"]
    result, server = final["result"], download["server"]
    root = row["input"][:-len(doc["input"])]
    pdf_name = PurePosixPath(doc["pdf"]).name
    if (row["input_sha256"] != doc["source_sha256"] or download["output_path"] != root + doc["pdf"]
            or any(x["job_id"] != doc["job_id"] for x in (start, final, result, download, server))
            or final["status"] != "succeeded" or final["terminal"] is not True
            or any(x["status"] != "success" for x in (result, download, server))
            or start["target"] != "pdf" or server["target"] != "pdf" or final["output_bytes"] != doc["pdf_bytes"]
            or any((x["sha256"], x["size"], x["output_filename"]) !=
                   (doc["pdf_sha256"], doc["pdf_bytes"], pdf_name) for x in (download, server))):
        raise ValueError("Download and terminal Print job disagree")
    for receipt in (result, server):
        if (receipt["engine"] != doc["hancom"] or receipt["hancom_version"] != doc["hancom_version"]
                or type(receipt["pdf_print_method"]) is not int or receipt["pdf_print_method"] != 0
                or receipt["pdf_output_mode"] != "hancom2020_pdf_driver_one_up"
                or receipt.get("input_preprocess") not in (None, "none")):
            raise ValueError("Different engine, Print method or input treatment")


def verify_reviewed_job(doc, raw, read):
    import pypdfium2

    rev = doc["reference_revision"]
    source = relative(doc["input"], {".hwp", ".hwpx"})
    pdf = relative(doc["pdf"], {".pdf"})
    original = checked_asset(read, rev, source, doc["source_sha256"])
    data = checked_asset(read, rev, pdf, doc["pdf_sha256"])
    companion = checked_asset(read, rev, doc["print_note"], doc["print_note_sha256"])
    if (doc["hancom"] != "2020" or doc["hancom_version"] != "11.0.0.9136" or not JOB.fullmatch(doc["job_id"])
            or len(data) != doc["pdf_bytes"] or layout_source(original, doc) != doc["compat"]):
        raise ValueError("Reviewed Print identity or product differs")
    if doc["reference_archive"] in {"reviewed-desktop-table-v1", "reviewed-desktop-saved-table-v1"}:
        verify_print_table(doc, raw, companion)
    else:
        verify_download(doc, raw, companion)
    with pypdfium2.PdfDocument(data) as output:
        if (len(output) != doc["pages"] or output.get_metadata_value("Producer") != "Hancom PDF 1.3.0.550"
                or output.get_metadata_value("Creator") not in {"Hwp 2020 0.0.0.0", "Hwp 2020 " + doc["hancom_version"]}):
            raise ValueError("Held PDF metadata or page count disagrees with the job")
