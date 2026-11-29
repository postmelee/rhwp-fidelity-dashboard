import hashlib
from collections import defaultdict
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from oracle_queue import add_print_table_leads, worklist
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

    def test_table_lead_tracks_alias_without_admitting_it(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            pdf = b"reference"
            (repo / "out.pdf").write_bytes(pdf)
            sha = hashlib.sha256(pdf).hexdigest()
            head = "input\tinput_sha256\tinput_integrity\tpdf\tpdf_sha256\tbytes\tpages\tjob_id\tjob_status\tprint_method\tengine\n"
            row = f"src.hwp\tdigest\tmatched\tout.pdf\t{sha}\t9\t2\tjob\tsucceeded\t0\t2020\n"
            (repo / "references.tsv").write_text(head + row + row.replace(sha, "f" * 64)
                                                 + row.replace("out.pdf", "../out.pdf"))
            tasks = [{"path": name, "source_sha256": "digest", "source_blob": "blob",
                      "oracle_state": state, "pdf_candidates": []}
                     for name, state in (("src.hwp", "needs_print_review"), ("alias.hwp", "outside_resolver_scope"),
                                         ("held.hwp", "deferred_oracle"))]
            report = {"paths": len(tasks), "tasks": tasks}
            add_print_table_leads(repo, report, ["references.tsv"], {"out.pdf"})
            self.assertEqual([len(t["print_table_leads"]) for t in tasks], [1, 1, 1])
            self.assertEqual([t["print_table_leads"][0]["exact_path"] for t in tasks], [True, False, False])
            plan = acquisition_plan(report, [])
            self.assertEqual(plan["counts"]["ready"], 0)
            self.assertEqual(plan["counts"]["review_print_table"], 2)
            self.assertEqual(plan["counts"]["review_deferral"], 1)
