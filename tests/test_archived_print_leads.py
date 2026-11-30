import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from archived_print_leads import add_archive_leads, verify_mixed_hwp3_print
from registered_print_queue import acquisition_plan


class ArchivedJobLeadsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = "mydocs/pr/assets/check/provenance.json"
        self.folder = Path(self.archive).parent
        (self.root / self.folder).mkdir(parents=True)
        self.source = str(self.folder / "doc.hwpx")
        self.pdf = str(self.folder / "ref.pdf")
        (self.root / self.pdf).write_bytes(b"pdf bytes")
        self.source_hash = hashlib.sha256(b"original").hexdigest()
        self.job_id = "0f000000-0000-0000-0000-000000000003"
        self.row = dict(input="doc.hwpx", input_sha256=self.source_hash, pdf="ref.pdf",
                        pdf_sha256=hashlib.sha256(b"pdf bytes").hexdigest(), job_id=self.job_id,
                        print=dict(engine="2020", hancom_version="11.0.0.9136", input_preprocess="none",
                                   pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up"))

    def scan(self, rows, state="needs_print_review", pdfs=None):
        archive = self.root / self.archive
        archive.write_text(json.dumps({"cases": rows}))
        task = dict(path=self.source, source_sha256=self.source_hash, oracle_state=state,
                    source_blob="0"*40, pdf_candidates=[])
        report = {"tasks": [task], "paths": 1}
        add_archive_leads(self.root, report, [self.archive], pdfs if pdfs is not None else {self.pdf})
        return task.get("print_table_leads", []), acquisition_plan(report, [])["counts"]

    def test_archived_validation_pairs_only_the_named_files(self):
        archive = str(self.folder / "layout_validation.json")
        path = self.root / archive
        hashes = {self.source: self.source_hash, self.pdf: self.row["pdf_sha256"], "src/layout.rs": "x"}
        def inspect(digests, **fields):
            path.write_text(json.dumps({"sha256": digests, **fields}))
            task = dict(path=self.source, source_sha256=self.source_hash, source_blob="0" * 40,
                        oracle_state="needs_print_review", pdf_candidates=[])
            work = {"tasks": [task], "paths": 1}
            add_archive_leads(self.root, work, [archive], {self.pdf})
            return task, acquisition_plan(work, [])["counts"]

        task, counts = inspect(hashes)
        lead, = task["reproduction_leads"]
        self.assertEqual((lead["pdf"], lead["pdf_sha256"], lead["evidence_sha256"]),
                         (self.pdf, hashes[self.pdf], hashlib.sha256(path.read_bytes()).hexdigest()))
        self.assertEqual((counts["review_paired_files"], counts["ready"]), (1, 0))
        for changed in ({self.source: "wrong"}, {self.pdf: "wrong"},
                        {"elsewhere/other.pdf": "x"}, {"../elsewhere/other.hwpx": "x"}):
            with self.subTest(changed=changed):
                self.assertNotIn("reproduction_leads", inspect(hashes | changed)[0])
        for field in ("pdf", "reference_pdf"):
            self.assertNotIn("reproduction_leads", inspect(hashes, **{field: "other.pdf"})[0])
        (self.root / self.pdf).write_bytes(b"replacement")
        self.assertNotIn("reproduction_leads", inspect(hashes)[0])

    def test_pdf_job_sidecar_retains_only_a_review_lead(self):
        archive = str(self.folder / "ref.provenance.json")
        identity = dict(input=self.source, input_sha256=self.source_hash,
                        pdf_sha256=self.row["pdf_sha256"], engine="2020", job_id=self.job_id)
        settings = dict(engine="2020", hancom_version="11.0.0.9136", bytes=len(b"pdf bytes"),
                        pdf_print_method=0, pdf_output_mode="hancom2020_pdf_driver_one_up")
        terminal = dict(identity, result=settings, status="succeeded")

        def scan(record):
            (self.root / archive).write_text(json.dumps(record))
            task = dict(path=self.source, source_sha256=self.source_hash, source_blob="0" * 40,
                        oracle_state="review_candidate", pdf_candidates=[])
            work = {"tasks": [task], "paths": 1}
            add_archive_leads(self.root, work, [archive], {self.pdf})
            return task.get("reproduction_leads", []), acquisition_plan(work, [])["counts"]

        for record, status in ((identity | settings, "unrecorded"), (terminal, "succeeded")):
            lead, counts = scan(record)
            self.assertEqual((lead[0]["pdf"], lead[0]["recorded_status"], lead[0]["input_preprocess"]),
                             (self.pdf, status, "unrecorded"))
            self.assertEqual((counts["review_paired_files"], counts["ready"]), (1, 0))

        for wrong in (dict(terminal, input_sha256="1" * 64), dict(terminal, pdf_sha256="2" * 64),
                      dict(terminal, input="../doc.hwpx"), dict(terminal, status="failed"),
                      dict(terminal, result=dict(settings, bytes=1)),
                      dict(terminal, result=dict(settings, engine="2024")),
                      dict(terminal, result=dict(settings, pdf_print_method=False)),
                      dict(terminal, result=dict(settings, pdf_output_mode="save_as")),
                      dict(terminal, pdf="another.pdf")):
            with self.subTest(record=wrong):
                self.assertFalse(scan(wrong)[0])

    def test_held_files_and_named_print_job_produce_only_a_lead(self):
        (lead,), counts = self.scan({"case": self.row})
        self.assertEqual((lead["pdf"], lead["job_id"], lead["exact_path"]), (self.pdf, self.job_id, True))
        self.assertEqual(lead["evidence_sha256"], hashlib.sha256((self.root / self.archive).read_bytes()).hexdigest())
        self.assertEqual((counts["ready"], counts["review_print_table"]), (0, 1))
        _, deferred = self.scan([self.row], "deferred_oracle")
        self.assertEqual(deferred["review_deferral"], 1)

    def test_ambiguity_and_broken_file_links(self):
        self.assertFalse(self.scan([self.row, self.row])[0])
        self.assertFalse(self.scan([self.row], pdfs={self.pdf, "ref.pdf"})[0])
        for field, value in (("input_sha256", "changed"), ("pdf_sha256", "changed"), ("input", "../doc.hwpx"),
                             ("pdf", "/outside/ref.pdf"), ("job_id", "unknown")):
            with self.subTest(field=field):
                self.assertFalse(self.scan([dict(self.row, **{field: value})])[0])
        (self.root / self.pdf).write_bytes(b"new PDF")
        self.assertFalse(self.scan([self.row])[0])

    def test_mixed_output_archive_selects_only_matching_print_job(self):
        meta = dict(self.row["print"], bytes=9, format="pdf", input_format="hwpx", pdf_page_count=1)
        pdf = dict(input="doc.hwpx", input_sha256=self.source_hash, output="ref.pdf",
                   output_sha256=self.row["pdf_sha256"], output_bytes=9, pages=1,
                   target="pdf", engine="2020", metadata=meta, job_id=self.job_id)
        saved = dict(pdf, target="hwpx", job_id="0f000000-0000-0000-0000-000000000008")
        (lead,), counts = self.scan([saved, pdf])
        self.assertEqual((lead["pdf"], lead["recorded_pages"], counts["ready"]), (self.pdf, "1", 0))
        self.assertFalse(self.scan([dict(saved, job_id=self.job_id), pdf])[0])
        for invalid in (saved, dict(pdf, pages=True), dict(pdf, output_bytes=8),
                        dict(pdf, output_sha256="different"), dict(pdf, engine="2024"),
                        dict(pdf, metadata=dict(meta, format="hwpx")),
                        dict(pdf, metadata=dict(meta, input_preprocess="scripts_disabled"))):
            with self.subTest(invalid=invalid):
                self.assertFalse(self.scan([invalid])[0])

    def test_hwp3_release_admission_checks_bytes_job_uniqueness_and_print_layout(self):
        src, pdf = "samples/doc.hwp", "pdf/out.pdf"
        data = {src: b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05test", pdf: b"%PDF-test"}
        doc = dict(input=src, pdf=pdf, source_sha256=hashlib.sha256(data[src]).hexdigest(),
                   pdf_sha256=hashlib.sha256(data[pdf]).hexdigest(), hancom="2020", compat="2022", pages=1,
                   reference_revision="rev", print_job=self.job_id)
        meta = dict(self.row["print"], input_format="hwp", format="pdf", bytes=len(data[pdf]), pdf_page_count=1)
        row = dict(input=src, output=pdf, input_sha256=doc["source_sha256"], output_sha256=doc["pdf_sha256"],
                   target="pdf", engine="2020", pages=1, job_id=self.job_id, metadata=meta, output_bytes=len(data[pdf]))
        def read(revision, path):
            self.assertEqual(revision, "rev")
            return data[path]
        verify_mixed_hwp3_print(doc, [row], read)
        for rows, entry in (([row, dict(row, target="hwpx")], doc), ([row], dict(doc, compat="2024")),
                            ([dict(row, metadata=dict(meta, input_preprocess="changed"))], doc),
                            ([dict(row, status="failed")], doc), ([row], dict(doc, pages=2))):
            with self.assertRaises(ValueError):
                verify_mixed_hwp3_print(entry, rows, read)
        data[src] = b"other"
        with self.assertRaises(ValueError):
            verify_mixed_hwp3_print(doc, [row], read)

    def test_incompatible_or_failed_output(self):
        for field, value in (("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                             ("pdf_output_mode", "export"), ("terminal_status", "failed"),
                             ("hancom_version", "13.0.1.2"), ("job_id", "0f000000-0000-0000-0000-000000000004")):
            with self.subTest(field=field):
                self.assertFalse(self.scan([dict(self.row, print=dict(self.row["print"], **{field: value}))])[0])
