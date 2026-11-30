from copy import deepcopy
from unittest import TestCase

from linked_print import verify_print_file_objects


class PrintFileObjectTests(TestCase):
    def setUp(self):
        self.doc = dict(input="archive/inputs/doc.hwpx", pdf="archive/pdf/doc.pdf",
                        reference_evidence="archive/provenance.json", source_sha256="a"*64,
                        pdf_sha256="b"*64, print_job="fff00000-1234-4321-8901-123456789012", hancom="2020", pages=2)
        self.case = dict(input=dict(path="inputs/doc.hwpx", sha256="a"*64, bytes=100),
                         pdf=dict(path="pdf/doc.pdf", sha256="b"*64, bytes=300), pages=2,
                         print=dict(engine="2020", engine_profile="2020", format="pdf", input_format="hwpx",
                                    backend="hwp-managed-direct-dll-host", hancom_version="11.0.0.9136",
                                    input_preprocess="none", pdf_output_mode="hancom2020_pdf_driver_one_up",
                                    pdf_print_method=0, pdf_page_count=2, job_id=self.doc["print_job"]))

    def test_accept_original_pair(self):
        verify_print_file_objects(self.doc, {"cases": [self.case]})

    def test_reject_changed_files_and_conditions(self):
        for group, key, value in [
            ("input", "sha256", "c"*64), ("input", "path", "other/doc.hwpx"), ("pdf", "sha256", "d"*64),
            ("pdf", "path", "../pdf/doc.pdf"), ("print", "pdf_print_method", False),
            ("print", "input_preprocess", "scripts_disabled"), ("print", "format", "hwpx"),
            ("print", "job_id", "another-job"), ("print", "pdf_page_count", 1), ("print", "bytes", 301),
        ]:
            with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                case = deepcopy(self.case)
                case[group][key] = value
                verify_print_file_objects(self.doc, {"cases": [case]})

    def test_reject_repeated_job_across_sources(self):
        other = deepcopy(self.case)
        other["input"]["path"] = "other.hwpx"
        with self.assertRaises(ValueError):
            verify_print_file_objects(self.doc, {"cases": [self.case, other]})
