import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import BACKENDS, digest
from shard_page_summary import ranked_pages, report


def image_bytes(data):
    return bytes.fromhex("89504e470d0a1a0a0000000d494844520000000100000002") + data


class PageSummaryTests(unittest.TestCase):
    def test_logs_incomplete_coverage_without_raw_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            backends = {
                "native": {"documents": [{"id": "doc", "status": "partial", "pdf_pages": 3,
                                          "rendered_pages": 2, "scores": [{"page": 1}, {"page": 2}]}]},
                "wasm": {"documents": [{"id": "doc", "status": "failed", "pdf_pages": None,
                                        "rendered_pages": None, "scores": [], "path": "/private/forbidden"}]},
            }
            (work / "worker.json").write_text(json.dumps({"numeric": {"measurement": {"backends": backends}}}))
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as log:
                report(work)
            self.assertEqual(log.getvalue().splitlines(), [
                "Incomplete coverage: native/doc status=partial reference_pages=3 rendered_pages=2 compared_pages=2",
                "Incomplete coverage: wasm/doc status=failed reference_pages=unknown rendered_pages=unknown compared_pages=0",
            ])

    def test_ranks_one_page_per_complete_document(self):
        backends = {}
        for b in BACKENDS:
            docs = []
            for i in range(6):
                scores = [{"page": p, "raw": 100 if b == "native" else 96 - i - p} for p in (1, 2)]
                docs.append({"id": f"doc-{i}", "status": "complete", "scores": scores, "pdf_pages": 2,
                             "rendered_pages": 3 if i == 5 else 2})
            docs[4]["status"] = "partial"
            backends[b] = {"documents": docs}
        self.assertEqual([(k, p) for _, k, p, *_ in ranked_pages(backends)],
                         [("doc-3", 2), ("doc-2", 2), ("doc-1", 2)])

    def test_checks_bytes_on_each_side_and_ignores_checkpoint_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            artifacts, backends = {}, {}
            for b, score in (("native", 99), ("wasm", 86)):
                base = work / "private" / b / "full" / "doc" / "doc"
                rendered, reference = image_bytes(b.encode()), image_bytes((b + "-ref").encode())
                inputs = {"page": 1, "rhwp_sha256": digest(rendered), "pdf_sha256": digest(reference),
                          "pdf_png": "/private/path"}
                checkpoint = {"inputs": inputs, "details": {"silhouette_raw_match_percent": score}}
                files = {"silhouette.tsv": b"tsv", "run_manifest.json": b"{}", "rhwp_png/rhwp_001.png": rendered,
                         "pdf_png/pdf-001.png": reference,
                         "silhouette-metrics/p000001.json": json.dumps(checkpoint).encode()}
                for name, body in files.items():
                    path = base / name
                    path.parent.mkdir(exist_ok=True, parents=True)
                    path.write_bytes(body)
                artifacts[b + "/doc"] = {"tsv_sha256": digest(b"tsv"), "run_manifest_sha256": digest(b"{}")}
                backends[b] = {"documents": [{"id": "doc", "status": "complete", "rendered_pages": 1,
                                               "pdf_pages": 1, "scores": [{"page": 1, "raw": score}]}]}
            (work / "worker.json").write_text(json.dumps({"numeric": {"artifacts": artifacts,
                                                          "measurement": {"backends": backends}}}))
            def summary():
                with redirect_stdout(io.StringIO()) as out:
                    report(work)
                return out.getvalue()

            text = summary()
            for value in (b"native", b"native-ref", b"wasm", b"wasm-ref"):
                self.assertIn(digest(image_bytes(value)), text)
            self.assertNotIn("/private", text)
            self.assertIn("1×2", text)
            (base / "pdf_png/pdf-001.png").write_bytes(b"changed")
            self.assertIn("unavailable", summary())
            self.assertNotIn(digest(image_bytes(b"wasm-ref")), summary())
            self.assertIn(digest(image_bytes(b"native-ref")), summary())
