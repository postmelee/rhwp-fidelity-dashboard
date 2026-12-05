import unittest

from core import digest
from linked_print import verify_linked_print


class LinkedPrintTest(unittest.TestCase):
    def test_desktop_profile_files_require_the_unique_original_and_print_pdf(self):
        from copy import deepcopy
        import json
        from contextlib import nullcontext
        from types import SimpleNamespace
        from unittest.mock import patch

        from linked_print import verify_original_desktop_print

        source, pdf = "pdf/control.hwpx", "pdf/control-2020.pdf"
        job = "00112233-4455-6677-8899-aabbccddeeff"
        data = {source: b"source", pdf: b"reference"}
        doc = dict(input=source, pdf=pdf, source_sha256=digest(data[source]), pdf_sha256=digest(data[pdf]),
                   hancom="2020", hancom_version="11.0.0.9136", job_id=job, compat="2022", pages=1,
                   reference_revision="rev", reference_archive="original-desktop-profile-files-v1")
        assets = [dict(path=path, sha256=digest(raw), bytes=len(raw)) for path, raw in data.items()]
        result = dict(job_id=job, status="success", backend="hwp-managed-direct-dll-host", input_format="hwpx",
                      format="pdf", pdf_page_count=1, bytes=len(data[pdf]), engine="2020", engine_profile="2020",
                      hancom_version="11.0.0.9136", pdf_print_method=0, input_preprocess="none",
                      pdf_output_mode="hancom2020_pdf_driver_one_up")
        archive = dict(files=assets, mcp=[result])

        class Pdf(list):
            def get_metadata_value(self, key):
                return {"Producer": "Hancom PDF 1.3.0.550", "Creator": "Hwp 2020 0.0.0.0"}[key]

        def verify(evidence):
            verify_original_desktop_print(doc, json.dumps(evidence).encode(), lambda rev, path: data[path])

        library = SimpleNamespace(PdfDocument=lambda _: nullcontext(Pdf([None])))
        with patch.dict("sys.modules", {"pypdfium2": library}), patch("indexed_print.layout_source", return_value="2022"):
            verify(archive)
            for field, value in (("engine_profile", "2024"), ("input_preprocess", "scripts_disabled"),
                                 ("pdf_page_count", 2), ("bytes", 10)):
                invalid = deepcopy(archive)
                invalid["mcp"][0][field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    verify(invalid)
            for ambiguous in ("pdf/other.hwpx", "pdf/control-2024.pdf"):
                with self.subTest(file=ambiguous), self.assertRaises(ValueError):
                    verify(dict(archive, files=[*assets, dict(assets[-1], path=ambiguous)]))

    def test_roundtrip_joins_the_original_path_and_both_backend_receipts(self):
        import json
        from contextlib import nullcontext
        from types import SimpleNamespace
        from unittest.mock import patch

        job = "00112233-4455-6677-8899-aabbccddeeff"
        source, pdf = "samples/chart.hwpx", "pdf/chart.pdf"
        pair = dict(input=source, pdf=pdf, inputSha256=digest(b"source"), pdfSha256=digest(b"pdf"),
                    jobId=job, engine="2020")
        index_path = "mydocs/review/roundtrip-inputs.json"
        index = json.dumps({"inputs": [pair]}).encode()
        assets = {source: b"source", pdf: b"pdf", index_path: index}
        doc = dict(input=source, pdf=pdf, source_sha256=pair["inputSha256"], pdf_sha256=pair["pdfSha256"],
                   pages=1, compat="2022", hancom="2020", hancom_version="11.0.0.9136",
                   print_mode="hancom2020_pdf_driver_one_up", input_preprocess="none", print_job=job,
                   reference_revision="rev", reference_evidence="mydocs/review/final-saves-verification.json",
                   reference_archive="linked-print-roundtrip-saves-v1", roundtrip_inputs_sha256=digest(index))
        result = dict(job_id=job, status="success", backend="hwp-managed-direct-dll-host", input_format="hwpx",
                      format="pdf", pdf_page_count=1, bytes=3, engine="2020", hancom_version=doc["hancom_version"],
                      pdf_print_method=0, pdf_output_mode=doc["print_mode"], input_preprocess="none")
        native = dict(backend="native", extension="hwpx", exit=0, pages=1, jobId=job, hancom=result,
                      inputSha256=pair["inputSha256"], pdfSha256=pair["pdfSha256"])
        wasm = dict(native, backend="wasm")

        class Pdf(list):
            def get_metadata_value(self, key):
                return "Hancom PDF 1.3.0.550" if key == "Producer" else None

        def verify(runs):
            verify_linked_print(doc, json.dumps({"runs": runs}).encode(), lambda rev, path: assets[path])

        library = SimpleNamespace(PdfDocument=lambda _: nullcontext(Pdf([None])))
        with patch.dict("sys.modules", {"pypdfium2": library}), patch("indexed_print.layout_source", return_value="2022"):
            verify([native, wasm])
            for evidence in ([native], [native, native], [native, dict(wasm, pdfSha256="0"*64)],
                             [native, dict(wasm, hancom=dict(result, input_preprocess="scripts_disabled"))]):
                with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                    verify(evidence)
            assets[index_path] = b"changed index"
            with self.assertRaises(ValueError):
                verify([native, wasm])

    def test_case_job_requires_unique_source_and_original_print_contract(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from linked_print import verify_case_job_print

        job = "00112233-4455-6677-8899-aabbccddeeff"
        source = "samples/blank.hwpx"
        pdf = "pdf/blank.pdf"
        doc = dict(input=source, pdf=pdf, pages=1, print_job=job, hancom="2020",
                   hancom_version="11.0.0.9136", input_preprocess="none",
                   print_mode="hancom2020_pdf_driver_one_up", source_sha256="a"*64, pdf_sha256="b"*64)
        oracle = dict(engine=doc["hancom"], hancom_version=doc["hancom_version"],
                      input_preprocessing=doc["input_preprocess"], output_mode=doc["print_mode"],
                      input_and_pdf_server_client_local_hashes_verified=True)
        case = dict(input=source, pdf=pdf, mcp_job=job, input_sha256=doc["source_sha256"],
                    pdf_sha256=doc["pdf_sha256"], semantic_validation=dict(input="blank.hwpx", hancom_pdf_pages=1))

        with patch.dict("sys.modules", {"pypdfium2": SimpleNamespace()}):
            for message, records, conditions in [
                ("one archived", [case, dict(case, input="samples/other.hwpx")], oracle),
                ("one-up Print", [case], dict(oracle, input_preprocessing="changed")),
                ("job, or page count", [dict(case, semantic_validation=dict(
                    case["semantic_validation"], hancom_pdf_pages=2))], oracle),
            ]:
                with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                    verify_case_job_print(doc, dict(oracle=conditions, cases=records), lambda *args: b"")

    def test_single_job_rejects_unrelated_pdf_and_preprocessed_source(self):
        import json
        from unittest.mock import patch

        job = "00112233-4455-6677-8899-aabbccddeeff"
        files = {"samples/one.hwp": b"original", "pdf/one.pdf": b"pdf"}
        doc = dict(input="samples/one.hwp", pdf="pdf/one.pdf", source_sha256=digest(b"original"),
                   pdf_sha256=digest(b"pdf"), print_job=job, pages=1, hancom="2020", compat="2022",
                   reference_revision="rev", reference_archive="linked-print-single-result-v1")
        result = dict(bytes=3, pdf_page_count=1, input_format="hwp", format="pdf", hancom_version="11.0.0.9136",
                      pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up",
                      backend="hwp-managed-direct-dll-host", input_preprocess="none")
        record = dict(input=doc["input"], pdf=doc["pdf"], input_sha256=doc["source_sha256"],
                      pdf_sha256=doc["pdf_sha256"], job_id=job, engine="2020", result=result)
        def check(row):
            verify_linked_print(doc, json.dumps(row).encode(), lambda rev, path: files[path])
        with patch("indexed_print.layout_source", return_value="2022"), patch("indexed_print.count_pdf_pages", return_value=1):
            check(record)
            for changes in ({"job_id": "another"}, {"pdf_sha256": "0"*64}, {"transport_alias": "other.hwp"},
                            {"result": result | {"bytes": 4}}, {"result": result | {"input_preprocess": "patched"}},
                            {"result": result | {"pdf_page_count": 2}}, {"result": result | {"status": "failed"}}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    check(record | changes)

    def test_operator_record_beside_pdf_binds_the_unchanged_original(self):
        from unittest.mock import patch

        assets = {"samples/one.hwp": b"source", "pdf/one-2020.pdf": b"pdf"}
        doc = dict(input="samples/one.hwp", pdf="pdf/one-2020.pdf", hancom="2020", compat="2022", pages=1,
                   print_job="00112233-4455-6677-8899-aabbccddeeff", source_sha256=digest(b"source"),
                   pdf_sha256=digest(b"pdf"), reference_evidence="pdf/README.md", reference_revision="rev",
                   reference_archive="linked-print-adjacent-note-v1")
        note = (f"- 입력: `samples/one.hwp`\n- 입력 SHA-256: `{doc['source_sha256']}`\n"
                f"- 기준: `one-2020.pdf`\n- PDF SHA-256: `{doc['pdf_sha256']}`\n"
                "- 크기·쪽수: 3바이트, 1쪽\n- 출력: 2026-10-25, Hancom 2020 `11.0.0.9136`, MCP `engine=2020`,\n"
                "  `pdf_print_method=0`, `hancom2020_pdf_driver_one_up`\n"
                f"- 작업 ID: `{doc['print_job']}`\n\n"
                "원본 내용을 수정하지 않고 Print로 출력했다. HWPX로 변환한 저장본의 출력이 아니다.")
        def verify(text):
            verify_linked_print(doc, text.encode(), lambda rev, path: assets[path])
        with patch("indexed_print.layout_source", return_value="2022"), patch("indexed_print.count_pdf_pages", return_value=1):
            verify(note)
            for old in ("samples/one.hwp", "one-2020.pdf", doc["source_sha256"], doc["pdf_sha256"], doc["print_job"],
                        "3바이트", "1쪽", "11.0.0.9136", "method=0", "one_up", "수정하지 않고"):
                with self.subTest(field=old), self.assertRaises(ValueError):
                    verify(note.replace(old, "changed"))
            with self.assertRaises(ValueError):
                verify(note + "\n" + note)
            assets["pdf/one-2020.pdf"] = b"new"
            with self.assertRaises(ValueError):
                verify(note)

    def test_original_print_note_rejects_changed_or_ambiguous_attestation(self):
        from unittest.mock import patch

        doc = dict(input="samples/one.hwpx", pdf="pdf/one.pdf", hancom="2020", compat="2022",
                   print_job="00112233-4455-6677-8899-aabbccddeeff", pages=2, reference_revision="rev",
                   reference_archive="linked-print-original-note-v1", source_sha256=digest(b"source"),
                   pdf_sha256=digest(b"pdf"))
        note = (f"- 원본: `samples/one.hwpx`, SHA256 `{doc['source_sha256']}`. "
                f"고정 upstream base `{'a' * 40}`에도 같은 바이트다.\n"
                f"- 기준: `pdf/one.pdf`, SHA256 `{doc['pdf_sha256']}`,2쪽.\n"
                f"- 실제 출력: Hancom2020 `11.0.0.9136`, managed direct DLL, PrintMethod0, 한 쪽씩 인쇄, "
                f"원본 용지/방향 유지, 전처리 없음. job `{doc['print_job']}`.")
        assets = {"samples/one.hwpx": b"source", "pdf/one.pdf": b"pdf"}

        def check(text):
            verify_linked_print(doc, text.encode(), lambda rev, path: assets[path])

        with patch("indexed_print.layout_source", return_value="2022"), patch("indexed_print.count_pdf_pages", return_value=2):
            check(note)
            for original, replacement in (("one.hwpx", "two.hwpx"), ("one.pdf", "two.pdf"),
                                          ("2쪽", "1쪽"), (doc["print_job"], "another-job"),
                                          ("11.0.0.9136", "different"), ("전처리 없음", "전처리 적용")):
                with self.subTest(original=original), self.assertRaises(ValueError):
                    check(note.replace(original, replacement))
            with self.assertRaises(ValueError):
                check(note + "\n" + note)
            assets["pdf/one.pdf"] = b"other"
            with self.assertRaises(ValueError):
                check(note)

    def test_the_four_files_and_job_belong_to_the_same_pair(self):
        job = "00112233-4455-6677-8899-aabbccddeeff"
        table = ("input_format\tjob_id\tengine\thancom_version\tinput_preprocess\tpdf_print_method\tpdf_output_mode\tpages\n"
                 f"hwpx\t{job}\t2024\t13.0.0.3901\tnone\t0\tframe_print_to_pdf_ex_one_up\t2\n").encode()
        note = "| [HWPX](one.hwpx) | [한컴2024 PDF](one.pdf) | scores |".encode()
        files = ("file\tsha256\n" + f"README.md\t{digest(note)}\nprint.tsv\t{digest(table)}\n"
                 + f"one.hwpx\t{'1' * 64}\none.pdf\t{'2' * 64}\n").encode()
        data = {"example/README.md": note, "example/files.tsv": files}
        doc = dict(reference_evidence="example/print.tsv", print_job=job, pages=2, hancom="2024",
                   input="example/one.hwpx", pdf="example/one.pdf", source_sha256="1"*64, pdf_sha256="2"*64,
                   reference_revision="rev", print_note_sha256=digest(note), print_note="example/README.md",
                   reference_archive="linked-print-files-v1", file_table_sha256=digest(files))
        def check(doc, table):
            verify_linked_print(doc, table, lambda rev, path: data[path])
        check(doc, table)
        for change in (dict(pdf="example/other.pdf"), dict(source_sha256="9"*64),
                       dict(pages=1), dict(print_note_sha256="5"*64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(dict(doc, **change), table)
        with self.assertRaises(ValueError):
            check(doc, table.replace(b"none", b"scripts_disabled"))

    def test_review_must_attest_both_hashes_and_conditions_for_the_same_job(self):
        job = "00112233-4455-6677-8899-aabbccddeeff"
        src, pdf = "1"*64, "2"*64
        doc = dict(reference_evidence="pdf/references.tsv", print_job=job, pages=4, hancom="2020",
                   input="samples/a.hwp", pdf="pdf/a.pdf", source_sha256=src, pdf_sha256=pdf,
                   reference_revision="rev", print_note="review.md", reference_archive="linked-print-review-v1")
        table = ("job_id\tinput\tpdf\tinput_sha256\tpdf_sha256\tinput_integrity\tjob_status\tengine\tprint_method\tpages\n"
                 f"{job}\tsamples/a.hwp\ta.pdf\t{src}\t{pdf}\tmatched\tsucceeded\t2020\t0\t4\n").encode()
        note = (f"actual job `{job}` runtime11.0.0.9136/PrintMethod0/1-up/전4쪽/input preprocess없음 "
                f"원본 SHA `{src}` PDF SHA `{pdf}`")
        def check(text):
            raw = text.encode()
            verify_linked_print(dict(doc, print_note_sha256=digest(raw)), table, lambda rev, path: raw)
        check(note)
        for text in (note.replace(" PDF SHA", "\nPDF SHA"), note.replace("없음", "변경"), note.replace(job, "other")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                check(text)
