from pathlib import Path
from subprocess import CompletedProcess
import unittest
from unittest.mock import patch

import check_browser_evidence as evidence


class StudioEvidenceTest(unittest.TestCase):
    def test_only_missing_or_expired_archive_responses_allow_fallback(self):
        for status in (403, 404, 410, 429, 500):
            result = CompletedProcess([], 1, b"", f"gh: error (HTTP {status})\n".encode())
            with self.subTest(status=status), patch.object(evidence.subprocess, "run", return_value=result):
                if status in (404, 410):
                    self.assertIsNone(evidence.api("actions/artifacts/1", allow_unavailable=True))
                else:
                    with self.assertRaisesRegex(RuntimeError, f"HTTP {status}"):
                        evidence.api("actions/artifacts/1", allow_unavailable=True)
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}"):
                    evidence.api("actions/jobs/1")

    def test_preserved_record_requires_the_original_bytes(self):
        raw = Path(evidence.__file__).with_name("site").joinpath("studio-screen.json").read_bytes()
        self.assertEqual(evidence.read_snapshot(raw)["job"], evidence.JOB)
        with self.assertRaisesRegex(ValueError, "verified snapshot"):
            evidence.read_snapshot(raw + b" ")

    def test_available_archive_with_wrong_bytes_fails(self):
        upload = {"started_at": "2026-11-18T09:13:15Z", "completed_at": "2026-11-18T09:13:17Z"}
        artifact = {"id": evidence.ARTIFACT, "workflow_run": {"id": evidence.RUN},
                    "name": "frontend-canvas-evidence", "created_at": upload["started_at"],
                    "digest": "sha256:" + evidence.DIGEST, "expired": False}
        with patch.object(evidence, "api", side_effect=[artifact, b"wrong archive"]):
            with self.assertRaisesRegex(ValueError, "artifact digest differs"):
                evidence.original_archive(upload)
