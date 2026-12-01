import unittest

from candidate_print_review import audit, grade_candidate


class CandidatePrintReviewTests(unittest.TestCase):
    def inspect(self, path):
        return {"state": "readable", "sha256": path, "pages": 2}

    def test_a_job_with_different_pages_or_pdf_bytes_is_held(self):
        for change in ({"recorded_pages": 1}, {"pdf_sha256": "other"}):
            claim = dict(pdf_sha256="held.pdf", recorded_pages=2, job_id="job")
            result = grade_candidate("held.pdf", [dict(claim, **change)], self.inspect)
            self.assertEqual(result["state"], "reference_mismatch")

    def test_tabular_job_and_equal_bytes_are_review_leads(self):
        matches = {"pdf_sha256": "held.pdf", "recorded_pages": "2", "job_id": "job"}
        self.assertEqual(grade_candidate("held.pdf", [matches], self.inspect)["state"],
                         "review_print_job")
        result = grade_candidate("held.pdf", [dict(matches, exact_path=False)], self.inspect)
        self.assertEqual(result["state"], "review_print_origin")
        result = grade_candidate("held.pdf", [{"kind": "filename"}], self.inspect)
        self.assertEqual(result["state"], "need_pair_evidence")

    def test_all_existing_candidate_classes_are_reported_once(self):
        held = {"path": "samples/held.hwpx", "source_sha256": "held",
                "pdf_candidates": [{"path": "a.pdf", "audit_status": "verified"},
                                   {"path": "b.pdf", "audit_status": "verified"}]}
        empty = {"path": "samples/no-match.hwp", "source_sha256": "empty", "pdf_candidates": []}
        report = {"source_revision": "a", "reference_revision": "b", "alias_review": [],
                  "acquisition": {"queue": {"review_existing_pdf": [held],
                                            "review_pdf_name_leads": [empty],
                                            "check_local_print_preflight": [empty]}}}
        result = audit(report, self.inspect)
        self.assertEqual(result["paths"], 2)
        self.assertEqual(result["pdf_paths"], 2)
        self.assertEqual(result["decisions"], {"competing_references": 1, "no_held_pdf": 1})
        report["acquisition"]["queue"]["review_pdf_name_leads"].append(held)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit(report, self.inspect)
