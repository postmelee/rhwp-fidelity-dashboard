from io import BytesIO
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from adapter import materialize
from core import digest, read_public_asset, verify_document_inputs
from registered_print_queue import fetch


class InputRecheckTests(unittest.TestCase):
    def test_asset_limits_apply_in_the_registry_and_the_renderer(self):
        sha = "a" * 40
        cap = 100 * 1024 * 1024
        for name, limit in (("pdf/a.PDF", cap), ("tests/fixtures/a.hwpx", cap),
                            ("samples/a.hwp", cap), ("receipt.json", 32 * 1024 * 1024)):
            response = MagicMock()
            response.__enter__.return_value.read.return_value = b"pinned"
            with patch("registered_print_queue.urlopen", return_value=response):
                self.assertEqual(fetch(sha, name), b"pinned")
            response.__enter__.return_value.read.assert_called_once_with(limit + 1)
        # No allocation is needed to represent a response just over the cap.
        stream = MagicMock()
        stream.read.return_value.__len__.return_value = cap + 1
        with self.assertRaisesRegex(ValueError, "byte limit"):
            read_public_asset(stream, "large.pdf")

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base = "https://raw.githubusercontent.com/edwardkim/rhwp/" + sha + "/"
            def asset(path):
                return {"path": path, "source": base + path, "sha256": digest(b"pinned")}
            doc = {"document": asset("tests/fixtures/example.hwpx"), "golden": asset("pdf/a.pdf"),
                   "fonts": [], "font_environment": {"path": None}}
            with patch("adapter.urllib.request.urlopen", side_effect=lambda *a, **kw: BytesIO(b"pinned")):
                materialize(root, [doc])
                self.assertEqual((root / doc["document"]["path"]).read_bytes(), b"pinned")
                for name in ("tests/elsewhere/example.hwp", "tests/fixtures/example.txt",
                             "tests/fixtures/%2E%2E/elsewhere/example.hwp"):
                    doc["document"] = asset(name)
                    with self.assertRaisesRegex(ValueError, "allowed immutable origins"):
                        materialize(root, [doc])

    def test_rechecks_current_document_golden_and_shared_fonts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def asset(name):
                (root / name).write_bytes(name.encode())
                return {"path": name, "sha256": digest(name.encode())}

            font = asset("font.ttf")
            first = {"document": asset("first.hwp"), "golden": asset("first.pdf"),
                     "font_environment": {"path": None}, "fonts": [font]}
            second = {"document": asset("second.hwp"), "golden": asset("second.pdf"),
                      "font_environment": asset("environment.json"), "fonts": [font]}
            (root / "second.pdf").write_bytes(b"changed")
            verify_document_inputs(root, first)
            with self.assertRaisesRegex(ValueError, "corpus hash mismatch"):
                verify_document_inputs(root, second)
            (root / "font.ttf").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "font hash mismatch"):
                verify_document_inputs(root, first)
