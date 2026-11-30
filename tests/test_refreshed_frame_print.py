"""Bind one archived one-up Print case to its held HWPX and download."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preserved_print import verify_refreshed_frame_print


class RefreshedFramePrintTests(unittest.TestCase):
    def setUp(self):
        package = BytesIO()
        with ZipFile(package, "w") as archive:
            archive.writestr("version.xml", '<HCFVersion appVersion="13, 0, 0, 3457 WIN32LEWindows_10"/>')
        self.source, self.pdf = package.getvalue(), b"%PDF held data"
        self.job = "a4523a14-cd2a-41c6-a774-f9c990bc15e1"
        self.doc = dict(input="samples/example.hwpx", pdf="pdf/example-hwpx-2024.pdf", pages=64,
                        source_sha256=sha256(self.source).hexdigest(), pdf_sha256=sha256(self.pdf).hexdigest(),
                        hancom="2024", compat="2024", print_job=self.job, reference_revision="a" * 40)
        settings = dict(engine="2024", hancom_version="13.0.0.3901", pdf_print_method=0,
                        pdf_output_mode="frame_print_to_pdf_ex_one_up")
        self.row = dict(input=self.doc["input"], input_sha256=self.doc["source_sha256"], pdf=self.doc["pdf"],
                        bytes=len(self.pdf), pages=64, sha256=self.doc["pdf_sha256"], job_id=self.job, **settings)
        self.server = dict(engine_profile="2024", backend="hwp-managed-direct-dll-host", target="pdf",
                           job_id=self.job, input_filename="example.hwpx", output_filename="example-hwpx-2024.pdf",
                           size=len(self.pdf), sha256=self.doc["pdf_sha256"], pdf_page_count=64,
                           status="success", input_preprocess="none", **settings)
        self.download = dict(status="success", job_id=self.job, output_filename="example-hwpx-2024.pdf",
                             size=len(self.pdf), sha256=self.doc["pdf_sha256"], server=self.server)
        self.archive = dict(pdfs=[self.row], download_receipts=[self.download])

    def verify(self):
        def read(revision, name):
            self.assertEqual(revision, self.doc["reference_revision"])
            return {self.doc["input"]: self.source, self.doc["pdf"]: self.pdf}[name]
        verify_refreshed_frame_print(self.doc, json.dumps(self.archive).encode(), read)

    def test_frame_print_with_matching_download(self):
        self.verify()

    def test_reject_changed_server_job_path_mode_or_preprocessing(self):
        for field, change in dict(job_id="other", input_filename="other.hwpx", pdf_print_method=False,
                                  pdf_output_mode="export", input_preprocess="scripts_disabled").items():
            with self.subTest(field=field):
                original = self.server[field]
                self.server[field] = change
                with self.assertRaisesRegex(ValueError, "different inputs or conditions"):
                    self.verify()
                self.server[field] = original

    def test_reject_duplicate_download(self):
        self.archive["download_receipts"].append(deepcopy(self.download))
        with self.assertRaisesRegex(ValueError, "one archived HWPX Print"):
            self.verify()

    def test_reject_changed_size_page_count_or_pdf_bytes(self):
        self.download["size"] += 1
        with self.assertRaisesRegex(ValueError, "different sizes or page scopes"):
            self.verify()
        self.download["size"] -= 1
        self.server["pdf_page_count"] -= 1
        with self.assertRaisesRegex(ValueError, "different sizes or page scopes"):
            self.verify()
        self.server["pdf_page_count"] += 1
        self.pdf = b"%PDF other data"
        with self.assertRaisesRegex(ValueError, "Held HWPX or PDF differs"):
            self.verify()
