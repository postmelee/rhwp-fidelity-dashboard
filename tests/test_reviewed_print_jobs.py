from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from reviewed_print_jobs import verify_download, verify_print_table


class ReviewedPrintJobTests(unittest.TestCase):
    def setUp(self):
        self.doc = dict(input="samples/input.hwp", source_sha256="1"*64, pdf="pdf/input.pdf",
                        pdf_sha256="2"*64, pdf_bytes=1245, job_id="64634405-b77c-4621-8b40-d7e2d77a0761",
                        hancom="2020", hancom_version="11.0.0.9136")

    def test_table_needs_full_input_path_and_unique_print_job(self):
        doc = self.doc
        companion = f"path\tsha256\n{doc['input']}\t{doc['source_sha256']}\n".encode()
        row = (f"| input.hwp | `{doc['source_sha256']}` | `{doc['job_id']}` | `pdf/input.pdf` "
               f"| `{doc['pdf_sha256']}` | 1245 |")
        note = ("\n## 독립 Desktop Print\n서비스 engine 2020, 실제 한컴 `11.0.0.9136`, Print method `0`, "
                "mode `hancom2020_pdf_driver_one_up`. 내려받은 크기·SHA는 서버 반환값과 일치한다.\n\n"
                "| 입력 | input SHA-256 | 비동기 job | PDF | PDF SHA-256 | bytes |\n| --- |\n" + row)
        verify_print_table(doc, note.encode(), companion)
        with self.assertRaises(ValueError):
            verify_print_table(doc, (note + "\n" + row).encode(), companion)
        with self.assertRaises(ValueError):
            verify_print_table(dict(doc, input="aliases/input.hwp"), note.encode(), companion)

    def test_saved_derivatives_have_their_own_full_path_jobs(self):
        doc = dict(self.doc, input="assets/edited.hwp", reference_archive="reviewed-desktop-saved-table-v1")
        companion = f"path\tsha256\n{doc['input']}\t{doc['source_sha256']}\n".encode()
        note = ("\n## 보정 검증의 독립 Print 원장\n아래 입력은 공개 합성 원본의 실제 편집·저장 파생본이다. "
                "succeeded/result success, engine 2020, 한컴 11.0.0.9136, Print method 0 및 one-up을 확인했다. "
                "내려받은 파일의 크기·SHA는 서버 반환과 같다.\n\n"
                "| 입력 | input SHA-256 | job | PDF | PDF SHA-256 | bytes |\n| --- |\n"
                f"| `{doc['input']}` | `{doc['source_sha256']}` | `{doc['job_id']}` | `{doc['pdf']}` "
                f"| `{doc['pdf_sha256']}` | 1245 |")
        verify_print_table(doc, note.encode(), companion)
        with self.assertRaises(ValueError):
            verify_print_table(doc, note.replace("assets/edited.hwp", "edited.hwp").encode(), companion)

    def test_download_must_belong_to_same_job_source_and_directory(self):
        doc = self.doc
        note = ("각 입력 SHA-256·원 생성 source·job·다운로드 PDF SHA-256을 연결한다. "
                "HWP/HWPX의 동일 저장본을 한컴오피스 2020 `11.0.0.9136`에서 인쇄했다.").encode()
        job = dict(job_id=doc["job_id"], engine="2020", hancom_version="11.0.0.9136", pdf_print_method=0,
                   pdf_output_mode="hancom2020_pdf_driver_one_up", status="success")
        file = dict(sha256=doc["pdf_sha256"], size=1245, output_filename="input.pdf")
        row = dict(input="/root/samples/input.hwp", input_sha256=doc["source_sha256"],
                   start=dict(job_id=doc["job_id"], target="pdf"),
                   last_status=dict(job_id=doc["job_id"], status="succeeded", terminal=True, output_bytes=1245, result=job),
                   download=dict(**file, job_id=doc["job_id"], status="success", output_path="/root/pdf/input.pdf",
                                 server=dict(**job, **file, target="pdf")))

        def verify(item):
            verify_download(doc, json.dumps([item]).encode(), note)

        verify(row)
        for key, value in (("sha256", "3"*64), ("job_id", "wrong"), ("pdf_print_method", False),
                           ("input_preprocess", "scripts_disabled")):
            changed = deepcopy(row)
            changed["download"]["server"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(changed)
        row["download"]["output_path"] = "/other/pdf/input.pdf"
        with self.assertRaises(ValueError):
            verify(row)
