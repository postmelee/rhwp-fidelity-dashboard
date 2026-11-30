import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adapter import sweep_diagnosis


class CanvasExportDiagnosisTests(unittest.TestCase):
    def test_failed_part_reports_only_known_canvas_error(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            log = base / "sweep.log"
            log.touch()
            part = base / "silhouette-parts/p0001-0001"
            part.mkdir(parents=True)
            manifest = part / "manifest.json"
            manifest.write_text(json.dumps({"pr_review_gate": {"reason": "raster_export_failed"}}))
            self.assertEqual(sweep_diagnosis(base, log)["signals"], [])
            (part / "wasm-canvas.log").write_text("Error: Canvas metrics: InvalidStyle\nfixture-specific text")
            diagnosis = sweep_diagnosis(base, log)
            self.assertEqual(diagnosis["part_failure_reasons"], ["raster_export_failed"])
            self.assertEqual(diagnosis["signals"], ["canvas-metrics-invalid-style"])
            self.assertNotIn("fixture-specific", json.dumps(diagnosis))
            manifest.write_text(json.dumps({"pr_review_gate": {"reason": "other"}}))
            self.assertEqual(sweep_diagnosis(base, log)["signals"], [])

    def test_only_failed_unscored_wasm_rows_can_expose_the_style_diagnosis(self):
        from core import CANVAS_INVALID_STYLE, validate_backend
        from cohort_site import summarize

        doc = {"id": "case", "pages": 1, "path_sha256": "a" * 64}
        row = {"id": "case", "status": "failed", "pdf_pages": None,
               "rendered_pages": None, "scores": [], "failure_code": CANVAS_INVALID_STYLE}
        failed = {"status": "failed", "exit_code": 2, "quality_alert": False, "documents": [row]}
        validate_backend(failed, [doc], "wasm")
        for change, backend in [({}, "native"), ({"status": "complete"}, "wasm"),
                                ({"scores": [{"page": 1, "raw": 0}]}, "wasm"),
                                ({"failure_code": "untrusted log text"}, "wasm")]:
            with self.subTest(change=change, backend=backend), self.assertRaises(ValueError):
                validate_backend(dict(failed, documents=[dict(row, **change)]), [doc], backend)

        record = {"docs": [doc], "stages": {"pilot": {"measurement": {"backends": {
            "native": dict(failed, documents=[]), "wasm": failed}}}}}
        summary = summarize(record)
        self.assertEqual((summary["paired_docs"], summary["paired_pages"]), (0, 0))
        self.assertIn("Canvas text measurement rejected a style", summary["pages"][0]["status"])
        self.assertIsNone(summary["pages"][0]["wasm"])
        del row["failure_code"]
        validate_backend(failed, [doc], "wasm")
        self.assertEqual(summarize(record)["pages"][0]["status"], "unavailable / failed")
