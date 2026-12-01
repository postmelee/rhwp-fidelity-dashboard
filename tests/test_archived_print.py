import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import digest
from receipt_cohort import verify_registered


class ArchivedPrintTests(unittest.TestCase):
    def test_counter_table_reuses_a_job_only_for_identical_before_and_after_inputs(self):
        from linked_print import verify_counter_print

        job = "12345678-abcd-abcd-abcd-0123456789ab"
        doc = {"input": "samples/after/a.hwpx", "pdf": "pdf/a.pdf", "reference_evidence": "samples/README.md",
               "source_sha256": "a"*64, "pdf_sha256": "b"*64, "hancom": "2020", "compat": "2022", "job_id": job}
        text = ("\n## 입력과 독립 Print의 연결\n"
                "한컴2020 runtime11.0.0.9136·PrintMethod0·1-up·input_preprocess none이다.\n"
                "동일 whole-input SHA일 때만 기존 Print를 재사용했다.\n\n"
                "| 단계 | 입력 | 입력 SHA256 | 독립 Print | PDF SHA256 | job | 현재 Native |\n| --- |\n")
        after = (f"| after | [a.hwpx](after/a.hwpx) | `{doc['source_sha256']}` | [a.pdf](../pdf/a.pdf) "
                 f"| `{doc['pdf_sha256']}` | `{job}` | 미측정 |")
        before = after.replace("after", "before")
        verify_counter_print(doc, (text + before + "\n" + after).encode())
        hwp = dict(doc, input="samples/after/a.hwp")
        verify_counter_print(hwp, (text + after.replace("a.hwpx", "a.hwp")).encode())
        with self.assertRaises(ValueError):
            verify_counter_print(hwp, (text + after).encode())
        for bad in (text + before, text + after + "\n" + after,
                    text + before.replace("a"*64, "c"*64) + "\n" + after,
                    text.replace("preprocess none", "preprocess unknown") + after,
                    text + after.replace("../pdf/a.pdf", "../other/a.pdf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_counter_print(doc, bad.encode())

    def test_style_delete_table_binds_one_row_to_print_conditions(self):
        from receipt_cohort import verify_style_delete_print

        job = "12345678-abcd-abcd-abcd-0123456789ab"
        doc = {"input": "samples/edited.hwp", "pdf": "pdf/edited.pdf", "reference_evidence": "samples/README.md",
               "source_sha256": "a" * 64, "pdf_sha256": "b" * 64, "hancom": "2020", "job_id": job}
        conditions = ("6개 입력의 같은 바이트를 실제 한컴2020 runtime11.0.0.9136에서 PrintMethod0/1-up/\n"
                      "`hancom2020_pdf_driver_one_up`/input_preprocess none으로 출력했다.")
        header = "| 편집 저장본 | 입력 SHA256 | 같은 입력의 독립 Print | PDF SHA256 | job |"
        row = (f"| [edited.hwp](edited.hwp) | `{doc['source_sha256']}` | [edited.pdf](../pdf/edited.pdf) "
               f"| `{doc['pdf_sha256']}` | `{job}` |")
        other_rows = [row.replace("edited", f"file-{n}").replace(job, f"0000000{n}" + job[8:]) for n in range(5)]
        note = "\n".join([conditions, header, "| --- |", row, *other_rows])
        verify_style_delete_print(doc, note.encode())
        for bad in (note.replace("input_preprocess none", "unknown"),
                    note.replace("edited.pdf", "previous.pdf"),
                    note.replace(doc["source_sha256"], "c" * 64),
                    note.replace(doc["pdf_sha256"], "e" * 64),
                    note.replace(job, "abcdef01-abcd-abcd-abcd-0123456789ab"),
                    note.replace(row, "") + "\n\n" + row,
                    note.replace("file-0", "edited"),
                    note.replace("00000000" + job[8:], job)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_style_delete_print(doc, bad.encode())

    def setUp(self):
        self.document = {
            "id": "archived-case",
            "input": "samples/case.hwpx",
            "source_sha256": "a" * 64,
            "pdf": "pdf/case-2024.pdf",
            "pdf_sha256": "b" * 64,
            "pages": 2,
            "reference_revision": "c" * 40,
            "reference_evidence": "mydocs/pr/assets/official-print-references.json",
            "reference_archive": "official-print-references-v1",
            "hancom": "2024",
            "compat": "2024",
        }
        self.archive = {
            "references": [{
                "key": "case",
                "input": self.document["input"],
                "input_sha256": self.document["source_sha256"],
                "pdf": self.document["pdf"],
                "pdf_sha256": self.document["pdf_sha256"],
                "pages": 2,
                "receipt": {
                    "job_id": "1d535beb-ec42-4ea9-b3ef-a318fedddd61",
                    "hancom_version": "13.0.0.3901",
                    "engine": "2024",
                    "pdf_print_method": 0,
                    "pdf_output_mode": "frame_print_to_pdf_ex_one_up",
                    "input_preprocess": "none",
                    "pdf_page_count": 2,
                },
            }],
            "independent_print_content_control": [{
                "document": "case",
                "prior_pages": 2,
                "new_pages": 2,
                "matched_text_pages": 2,
                "print_text_differences": [],
            }],
        }

    def verify(self, expected_digest=None):
        raw = json.dumps(self.archive).encode()
        doc = dict(self.document, reference_evidence_sha256=expected_digest or digest(raw))
        with patch("registered_print_queue.fetch", return_value=raw) as fetch:
            verify_registered({"documents": [doc]})
            fetch.assert_called_once_with(doc["reference_revision"], doc["reference_evidence"])

    def test_archived_reference_validates_through_normal_cohort_entrypoint(self):
        self.verify()

    def test_rejects_replaced_archive_and_pdf(self):
        with self.assertRaisesRegex(ValueError, "pinned evidence"):
            self.verify(expected_digest="0" * 64)
        self.archive["references"][0]["pdf_sha256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "pinned measurement input"):
            self.verify()

    def test_rejects_different_modes_and_preprocessing(self):
        receipt = self.archive["references"][0]["receipt"]
        for key, value in (("pdf_output_mode", "hancom2024_pdf_driver_one_up"),
                           ("input_preprocess", "scripts_disabled"),
                           ("pdf_print_method", False),
                           ("pdf_page_count", 1),
                           ("job_id", "not-a-job-uuid"),
                           ("hancom_version", "13.0")):
            with self.subTest(key=key), patch.dict(receipt, {key: value}):
                with self.assertRaisesRegex(ValueError, "job conditions"):
                    self.verify()

    def test_rejects_different_compatibility_profile(self):
        self.document["compat"] = "2022"
        with self.assertRaisesRegex(ValueError, "job conditions"):
            self.verify()

    def test_rejects_incomplete_text_comparison(self):
        self.archive["independent_print_content_control"][0]["matched_text_pages"] = 1
        with self.assertRaisesRegex(ValueError, "content control"):
            self.verify()

    def test_flat_mcp_archive_binds_source_output_and_print_conditions(self):
        row = self.archive["references"][0]
        row.update(row.pop("receipt"), backend="hwp-managed-direct-dll-host",
                   hwpx_version={"appVersion": "13, 0, 0, 3622 WIN32LEWindows_10"})
        self.document["reference_archive"] = "mcp-print-references-v1"
        self.archive = {"records": [row]}
        self.verify()
        for key, value in (("input_sha256", "d" * 64), ("pdf_sha256", "e" * 64),
                           ("pages", 3), ("input_preprocess", "scripts_disabled"),
                           ("pdf_print_method", False), ("pdf_output_mode", "export"),
                           ("engine", "2020"), ("hwpx_version", None)):
            with self.subTest(key=key), patch.dict(row, {key: value}):
                with self.assertRaises(ValueError):
                    self.verify()
        self.archive["records"].append(row.copy())
        with self.assertRaisesRegex(ValueError, "one archived Print job"):
            self.verify()

    def test_visual_evidence_uses_only_the_matching_print_job_and_layout(self):
        row = self.archive["references"][0]
        row.update(row.pop("receipt"), engine="2020", hancom_version="11.0.0.9136",
                   pdf_output_mode="hancom2020_pdf_driver_one_up")
        self.document.update(reference_archive="visual-print-evidence-v1", hancom="2020", compat="2022")
        self.archive = {"compat": "2022", "print": row}
        self.verify()
        for obj, key, value in ((self.archive, "compat", "2024"), (row, "input", "other.hwpx"),
                                (row, "pdf_output_mode", "export"), (row, "input_preprocess", None)):
            with self.subTest(key=key), patch.dict(obj, {key: value}):
                with self.assertRaises(ValueError):
                    self.verify()

    def test_documented_tsv_binds_the_same_job_note_and_input(self):
        doc = dict(self.document, hancom="2020", compat="2022", pdf="pdf/case.pdf",
                   reference_archive="documented-print-table-v1", reference_evidence="pdf/references.tsv",
                   print_note="samples/README.md")
        job = "1d535beb-ec42-4ea9-b3ef-a318fedddd61"
        header = "input\tinput_sha256\tpdf\tpdf_sha256\tpages\tjob_status\tinput_integrity\tengine\tprint_method\tjob_id\n"
        row = f"samples/case.hwpx\t{doc['source_sha256']}\tcase.pdf\t{doc['pdf_sha256']}\t2\tsucceeded\tmatched\t2020\t0\t{job}\n"
        note = ("한컴2020 runtime11.0.0.9136/PrintMethod0/1-up/input_preprocess none\n"
                f"| [case.hwpx](case.hwpx) | `{doc['source_sha256']}` | "
                f"[case.pdf](../pdf/case.pdf) | 2 | `{job}` |\n")

        def check(lines, body):
            assets = {doc["reference_evidence"]: (header + lines).encode(), doc["print_note"]: body.encode()}
            record = dict(doc, reference_evidence_sha256=digest(assets[doc["reference_evidence"]]),
                          print_note_sha256=digest(assets[doc["print_note"]]))
            with patch("registered_print_queue.fetch", side_effect=lambda rev, path: assets[path]):
                verify_registered({"documents": [record]})

        check(row, note)
        for lines, body in ((row + row, note), (row.replace("matched", "unknown"), note),
                            (row, note.replace(job, "another-job")), (row, note.replace("none", "scripts_disabled")),
                            (row, note.replace("../pdf/case.pdf", "../pdf/another.pdf"))):
            with self.subTest(lines=lines, body=body), self.assertRaises(ValueError):
                check(lines, body)

    def test_reprint_must_be_the_same_pdf_even_when_both_versions_are_from_hancom(self):
        from linked_print import verify_reviewed_one_up

        assets = {"samples/a.hwp": b"source", "pdf/a.pdf": b"retained"}
        job = {"job": "3ccbb549-8d5b-4e8c-8124-c1b236267fbb", "version": "11.0.0.9136",
               "engine": "2020", "print_method": 0, "output_mode": "hancom2020_pdf_driver_one_up",
               "sha256": digest(assets["pdf/a.pdf"])}
        doc = dict(input="samples/a.hwp", source_sha256=digest(assets["samples/a.hwp"]), pdf="pdf/a.pdf",
                   pdf_sha256=job["sha256"], hancom="2020", compat="2022", hancom_version=job["version"],
                   pages=2, job_id=job["job"], reference_revision="c"*40, reference_archive="reviewed-independent-reprint-v1")
        row = dict(sample=doc["input"], sample_sha256=doc["source_sha256"], pdf=doc["pdf"],
                   pdf_sha256=doc["pdf_sha256"], engine="2020", independent_reprint=job)
        with patch("indexed_print.layout_source", return_value="2022"), patch.dict(sys.modules, pypdfium2=MagicMock()):
            pdf = sys.modules["pypdfium2"].PdfDocument.return_value.__enter__.return_value
            pdf.__len__.return_value = 2
            pdf.get_metadata_value.side_effect = {"Producer": "Hancom PDF 1.3.0.550", "Creator": "Hwp 2020 0.0.0.0"}.__getitem__
            def verify():
                verify_reviewed_one_up(doc, json.dumps({"case": row}).encode(), lambda rev, path: assets[path])
            verify()
            for changes in ({"sha256": "b"*64}, {"print_method": False}, {"job": "other"}):
                with self.subTest(changes=changes), patch.dict(job, changes), self.assertRaises(ValueError):
                    verify()

    def test_desktop_control_rejects_same_input_with_a_different_job_or_preprocessing(self):
        from linked_print import verify_original_desktop_print

        assets = {"pdf/original.hwpx": b"source", "pdf/one-up.pdf": b"PDF"}
        job = "e4a6529b-12da-4cf1-90cd-66717219f3e8"
        doc = dict(input="pdf/original.hwpx", pdf="pdf/one-up.pdf", source_sha256=digest(b"source"),
                   pdf_sha256=digest(b"PDF"), reference_revision="a"*40, hancom="2020", compat="2022",
                   pages=1, hancom_version="11.0.0.9136", job_id=job, reference_archive="original-desktop-control-pairs-v1")
        row = dict(hwp=doc["input"], input_sha256=doc["source_sha256"], pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"],
                   result="succeeded", engine=2020, pages=1, pdf_bytes=3, print_method=0, job_id=job,
                   backend="hwp-managed-direct-dll-host", hancom_version="11.0.0.9136", input_preprocess="none")
        with patch("indexed_print.layout_source", return_value="2022"), patch.dict(sys.modules, pypdfium2=MagicMock()):
            pdf = sys.modules["pypdfium2"].PdfDocument.return_value.__enter__.return_value
            pdf.__len__.return_value = 1
            pdf.get_metadata_value.side_effect = {"Creator": "Hwp 2020 0.0.0.0", "Producer": "Hancom PDF 1.3.0.550"}.__getitem__

            def verify():
                verify_original_desktop_print(doc, json.dumps([row]).encode(), lambda revision, path: assets[path])

            verify()
            for fields in ({"job_id": "other"}, {"input_preprocess": "scripts_disabled"},
                           {"pdf_sha256": "0"*64}, {"pages": True}, {"print_method": False}):
                with self.subTest(fields=fields), patch.dict(row, fields), self.assertRaises(ValueError):
                    verify()

    def test_same_input_review_keeps_distributor_pdfs_and_changed_jobs_out(self):
        from linked_print import verify_same_input_review

        note = "| [original](original.hwpx) | [Print](actual.pdf) | 같은 입력의 MCP 2020 Print PDF |"
        blobs = {"records/original.hwpx": b"source", "records/actual.pdf": b"%PDF", "records/pairs.md": note.encode()}
        job = "1204007e-effe-4420-b18f-8dd0b7a38cbe"
        doc = dict(input="records/original.hwpx", pdf="records/actual.pdf", source_sha256=digest(b"source"),
                   pdf_sha256=digest(b"%PDF"), reference_revision="a"*40, print_note="records/pairs.md",
                   print_note_sha256=digest(note.encode()), hancom="2020", hancom_version="11.0.0.9136",
                   compat="2022", pages=1, job_id=job)
        receipt = dict(hancom_version=doc["hancom_version"], engine="2020", pdf_print_method=0,
                       pdf_output_mode="hancom2020_pdf_driver_one_up")
        row = dict(input=doc["input"], input_sha256=doc["source_sha256"], pdf=doc["pdf"], pdf_sha256=doc["pdf_sha256"],
                   engine="2020", job_id=job, print_result=receipt, used_as_visual_sweep_baseline=True,
                   print_contract_verified=True, pdf_role="같은 입력의 MCP 2020 Print PDF")
        with patch("indexed_print.layout_source", return_value="2022"), patch.dict(sys.modules, pypdfium2=MagicMock()):
            pdf = sys.modules["pypdfium2"].PdfDocument.return_value.__enter__.return_value
            pdf.__len__.return_value = 1
            pdf.get_metadata_value.side_effect = {"Creator": "Hwp 2020 0.0.0.0", "Producer": "Hancom PDF 1.3.0.550"}.__getitem__
            def verify():
                verify_same_input_review(doc, json.dumps({"records":[row]}).encode(), lambda rev, path: blobs[path])
            verify()
            for fields in ({"pdf_role":"배포 PDF"}, {"job_id":"other"}, {"pdf_sha256":"0"*64}):
                with self.subTest(fields=fields), patch.dict(row, fields), self.assertRaises(ValueError):
                    verify()
            with patch.dict(receipt, input_preprocess="scripts_disabled"), self.assertRaises(ValueError):
                verify()

    def test_manual_2022_requires_print_attestation_and_integrity(self):
        from receipt_cohort import verify_manual_2022

        source, pdf = b"input", b"pdf"
        table = ("path\tbytes\tsha256\tprs\troles\tHEAD_content\n"
                 f"x.hwpx\t5\t{digest(source)}\t1\tinput\t일치\n"
                 f"x-2020.pdf\t3\t{digest(pdf)}\t1\tpdf\t일치\n").encode()
        doc = dict(input="x.hwpx", pdf="x-2020.pdf", pages=1, hancom="2022", compat="2022",
                   reference_revision="a"*40, integrity_table="table", integrity_sha256=digest(table),
                   source_sha256=digest(source), pdf_sha256=digest(pdf), upstream_pr=1)
        note = ("한/글 2022(12.0.0.4547) 파일 → 인쇄 → Hancom PDF(한 쪽씩)\n"
                "//! 입력 `x.hwpx`; 독립 Print `x-2020.pdf`.\n//! 전체 1쪽,").encode()
        assets = {"table": table, "x.hwpx": source, "x-2020.pdf": pdf}
        with patch("indexed_print.layout_source", return_value="2022"), patch.dict(sys.modules, pypdfium2=MagicMock()):
            reader = sys.modules["pypdfium2"].PdfDocument.return_value.__enter__.return_value
            reader.__len__.return_value = 1
            reader.get_metadata_dict.return_value = {"Creator": "Hwp 2022 12.0.0.4547", "Producer": "Hancom PDF 1.3.0.547"}
            def verify(value):
                verify_manual_2022(value, note, lambda revision, path: assets[path])
            verify(doc)
            for key, value in (("hancom", "2020"), ("compat", "2024"), ("pages", 2),
                               ("upstream_pr", 2), ("pdf_sha256", digest(b"other"))):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    verify(dict(doc, **{key: value}))
            reader.get_metadata_dict.return_value["Producer"] = "Other renderer"
            with self.assertRaisesRegex(ValueError, "producer"):
                verify(doc)

    def test_manual_set_binds_the_operator_settings_and_preserved_pdf(self):
        from receipt_cohort import verify_operator_print_set

        raw_source, raw_pdf = b"source", b"reference"
        doc = dict(input="source.hwp", pdf="held.pdf", source_sha256=digest(raw_source),
                   pdf_sha256=digest(raw_pdf), reference_revision="a" * 40, hancom="2020",
                   compat="2022", pages=1)
        row = dict(input=doc["input"], pdf=doc["pdf"], inputSha256=doc["source_sha256"],
                   pdfSha256=doc["pdf_sha256"], inputPageCount=1, pdfPages=1, inputBytes=len(raw_source),
                   pdfBytes=len(raw_pdf), printTimestampUtc="2026-11-07T07:34:16Z")
        rows = [row] + [dict(row, input=f"{i}.hwpx", pdf=f"{i}.pdf") for i in range(6)]
        settings = dict(horizontalPercent=100, verticalPercent=100, pagesPerSheet=1, paper="original paper",
                        pageRange="all pages", evidence="Explicit print-operator attestation in the user conversation",
                        scope="All seven files in files, including the preserved table HWP reprint")
        record = dict(product="Hancom Office 2020", version="11.0.0.9166", producer="Hancom PDF 1.3.0.550",
                      os="Windows", outputRoute="Print PDF", explicit100PercentScale="confirmed-by-print-operator",
                      pageGeometryPoints=[595, 841], printSettingsConfirmation=settings, files=rows)
        assets = {doc["input"]: raw_source, doc["pdf"]: raw_pdf}
        def verify():
            verify_operator_print_set(doc, json.dumps(record).encode(), lambda rev, path: assets[path])
        with patch("indexed_print.layout_source", return_value="2022"), patch.dict(sys.modules, pypdfium2=MagicMock()):
            pdf = sys.modules["pypdfium2"].PdfDocument.return_value.__enter__.return_value
            pdf.__len__.return_value = 1
            pdf[0].get_size.return_value = (595, 841)
            pdf.get_metadata_dict.return_value = {"Creator": "Hwp 2020 11.0.0.9166", "Producer": record["producer"]}
            verify()
            for target, changes in ((settings, {"pageRange": "first page"}), (settings, {"pagesPerSheet": True}),
                                    (row, {"pdf": "overwritten.pdf"}), (assets, {doc["pdf"]: b"changed"}),
                                    (rows[1], {"input": doc["input"]})):
                with self.subTest(changes=changes), patch.dict(target, changes), self.assertRaises(ValueError):
                    verify()
            pdf[0].get_size.return_value = (420, 595)
            with self.assertRaises(ValueError):
                verify()

    def test_manual_print_requires_exact_attestation_and_pair(self):
        self.document["reference_archive"] = "reviewed-manual-print-v1"
        row = {
            "input": {"path": self.document["input"], "sha256": self.document["source_sha256"]},
            "reference_print": {
                "path": self.document["pdf"], "sha256": self.document["pdf_sha256"],
                "origin": "사용자가 win10-ted에서 산출한 한컴 2024 Hancom PDF Print 제공",
                "creator": "Hwp 2024 13.0.0.3901", "producer": "Hancom PDF 1.3.0.550",
            },
            "pages": 2, "layout_generation": "2024",
        }
        self.archive = {"documents": [row]}
        self.verify()
        for key, value in (("origin", "저장소의 기존 한컴 2020 Hancom PDF Print 재사용"),
                           ("producer", "PDF export"), ("sha256", "0" * 64)):
            with self.subTest(key=key), patch.dict(row["reference_print"], {key: value}):
                with self.assertRaises(ValueError):
                    self.verify()
        with patch.dict(row, {"pages": 1}):
            with self.assertRaises(ValueError):
                self.verify()
        self.archive["documents"].append(row)
        with self.assertRaises(ValueError):
            self.verify()
