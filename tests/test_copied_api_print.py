"""The public API archive must bind preserved originals to their Print job."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from copied_api_print import verify_copied_api_print


class CopiedApiPrintTests(unittest.TestCase):
    def setUp(self):
        package = BytesIO()
        with ZipFile(package, "w") as archive:
            archive.writestr("version.xml", '<HCFVersion appVersion="11, 0, 0, 3524 WIN32LEWindows_8"/>')
        self.source = package.getvalue()
        self.reference = b"%PDF held bytes"
        original = "/producer/input/offset-hwpx.hwpx"
        original_pdf = "/producer/print/offset-hwpx-hwpx-2020.pdf"
        job = "37c54eb2-57f2-456b-89e2-f847589dbf6a"
        self.doc = dict(input="samples/offset-hwpx.hwpx", pdf="pdf/offset-hwpx-2020.pdf", pages=1,
                        source_sha256=sha256(self.source).hexdigest(), pdf_sha256=sha256(self.reference).hexdigest(),
                        hancom="2020", compat="2022", print_job=job, reference_revision="a" * 40)
        self.receipt = dict(job_id=job, engine="2020", hancom_version="11.0.0.9136", input_preprocess="none",
                            backend="hwp-managed-direct-dll-host", pdf_output_mode="hancom2020_pdf_driver_one_up",
                            pdf_print_method=0, pdf_page_count=1, completed_at="2026-10-20T09:22:58.368Z")
        self.candidates = [
            dict(backend=backend, pages=1,
                 command=["python", "scripts/visual_sweep.py", "--silhouette-only", "--file-target", "case",
                          original, original_pdf, "--compat", "2022", "--dpi", "96"]
                 + (["--wasm-pkg", "/producer/pkg"] if backend == "wasm" else []))
            for backend in ("native", "wasm")
        ]
        self.row = dict(
            input=dict(path=self.doc["input"], original_path=original, sha256=self.doc["source_sha256"],
                       bytes=len(self.source)),
            pdf=dict(path=self.doc["pdf"], original_path=original_pdf, sha256=self.doc["pdf_sha256"],
                     bytes=len(self.reference)),
            print=self.receipt, candidate=self.candidates,
        )
        self.archive = dict(byte_copies_only=True, new_document_generation=0, records=[self.row])

    def verify(self):
        def read(revision, name):
            self.assertEqual(revision, self.doc["reference_revision"])
            return {self.doc["input"]: self.source, self.doc["pdf"]: self.reference}[name]
        verify_copied_api_print(self.doc, json.dumps(self.archive).encode(), read)

    def test_accepts_exact_held_inputs_and_full_scope(self):
        self.verify()

    def test_rejects_new_generation_and_duplicate_job(self):
        self.archive["new_document_generation"] = 1
        with self.assertRaisesRegex(ValueError, "byte-preserved"):
            self.verify()
        self.archive["new_document_generation"] = 0
        duplicate = deepcopy(self.row)
        duplicate["input"]["path"] = "samples/another.hwpx"
        self.archive["records"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "one public API"):
            self.verify()

    def test_rejects_preprocessing_nonprint_method_and_wrong_page_count(self):
        for field, value in (("input_preprocess", "scripts_disabled"),
                             ("pdf_print_method", False), ("pdf_page_count", 2),
                             ("completed_at", "")):
            with self.subTest(field=field):
                original = self.receipt[field]
                self.receipt[field] = value
                with self.assertRaisesRegex(ValueError, "different completion, settings or page count"):
                    self.verify()
                self.receipt[field] = original

    def test_rejects_different_execution_basename_and_page_selection(self):
        original = self.row["input"]["original_path"]
        self.row["input"]["original_path"] = "/producer/input/other.hwpx"
        with self.assertRaisesRegex(ValueError, "execution filename"):
            self.verify()
        self.row["input"]["original_path"] = original
        self.candidates[0]["command"] += ["--page", "1"]
        with self.assertRaisesRegex(ValueError, "different originals or execution conditions"):
            self.verify()

    def test_rejects_replaced_reference_and_wrong_held_size(self):
        original = self.reference
        self.reference = b"%PDF changed bytes"
        with self.assertRaisesRegex(ValueError, "asset_hash_mismatch"):
            self.verify()
        self.reference = original
        self.row["input"]["bytes"] += 1
        with self.assertRaisesRegex(ValueError, "byte count"):
            self.verify()

    def test_separately_named_copy_requires_both_archives_and_both_files(self):
        from copied_api_print import verify_fixture_copy

        doc = dict(self.doc, input="copy/inputs/held.hwpx", pdf="copy/reference/held.pdf",
                   reference_evidence="copy/provenance.json", original_evidence="original/provenance.json")
        settings = dict(self.receipt, engine_profile="2020", input_format="hwpx", format="pdf")
        case = dict(label="held", pages=1, print=settings,
                    input=dict(path="inputs/earlier.hwpx", sha256=doc["source_sha256"], bytes=len(self.source)),
                    pdf=dict(path="pdf/earlier.pdf", sha256=doc["pdf_sha256"], bytes=len(self.reference)))
        fixture = dict(label="held", input_sha256=doc["source_sha256"], pdf_sha256=doc["pdf_sha256"],
                       print=dict(settings))
        original = json.dumps({"cases": [case]}).encode()
        expected = json.dumps({"held": {"input": "held.hwpx", "pdf_sha256": doc["pdf_sha256"]}}).encode()
        doc.update(original_evidence_sha256=sha256(original).hexdigest(), expected_sha256=sha256(expected).hexdigest())
        files = {doc["original_evidence"]: original, "copy/expected.json": expected,
                 doc["input"]: self.source, doc["pdf"]: self.reference,
                 "original/inputs/earlier.hwpx": self.source, "original/pdf/earlier.pdf": self.reference}

        def check(row):
            verify_fixture_copy(doc, json.dumps({"fixtures": [row]}).encode(), lambda rev, p: files[p])

        check(fixture)
        for field, value in (("input_preprocess", "scripts_disabled"), ("pdf_print_method", False),
                             ("job_id", "another"), ("preprocess", "scripts_disabled")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(dict(fixture, print=dict(settings, **{field: value})))
        with self.assertRaises(ValueError):
            check(dict(fixture, label="other"))
        for path in (doc["input"], doc["pdf"], "original/inputs/earlier.hwpx", "original/pdf/earlier.pdf"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                with patch.dict(files, {path: b"replaced"}):
                    check(fixture)
