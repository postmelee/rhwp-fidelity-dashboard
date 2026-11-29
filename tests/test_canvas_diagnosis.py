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
