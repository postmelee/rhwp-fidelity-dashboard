import hashlib
from collections import defaultdict
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from oracle_queue import worklist
from registered_print_queue import acquisition_plan


class WorklistTests(unittest.TestCase):
    def test_same_blob_keeps_separate_receipt_decisions(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            rows = []
            for path in ("first.hwp", "alias.hwp"):
                (repo / path).write_bytes(b"same bytes")
                rows.append({"path": path, "blob": "a" * 40, "oracle_state": "review_candidate",
                             "visual_deferrals": []})
            pairs = defaultdict(list, {r["path"]: [{"pdf": "one.pdf", "status": "candidate"}]
                                       for r in rows})
            result = worklist(repo, rows, pairs, [("first.hwp", "one.pdf")])
            self.assertEqual(result["unique_blobs"], 1)
            self.assertEqual(result["states"], {"verified": 1, "review_candidate": 1})
            self.assertEqual({r["source_sha256"] for r in result["tasks"]},
                             {hashlib.sha256(b"same bytes").hexdigest()})
            pairs["first.hwp"][0]["status"] = "mismatch"
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                worklist(repo, rows, pairs, [("first.hwp", "one.pdf")])


    def test_pdf_name_leads_preserve_pending_paths_and_existing_priority(self):
        tasks = [{"path": name, "source_sha256": name, "source_blob": name, "pdf_candidates": [],
                  "pdf_review_leads": ["archive/file-2020.pdf"], "oracle_state": state}
                 for name, state in (("ready", "outside_resolver_scope"), ("missing", "needs_print_review"),
                                     ("fixture", "outside_resolver_scope"), ("held", "deferred_oracle"))]
        queue = acquisition_plan({"paths": len(tasks), "tasks": tasks},
                                 [{"input": "ready", "source_sha256": "ready"}])
        self.assertEqual(queue["counts"]["ready"], 1)
        self.assertEqual(queue["counts"]["review_deferral"], 1)
        self.assertEqual([r["path"] for r in queue["queue"]["review_pdf_name_leads"]], ["fixture", "missing"])
        self.assertEqual(sum(queue["counts"].values()), 4)
