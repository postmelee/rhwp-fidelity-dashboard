import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from devel_history import classify, publish


class DevelHistoryTests(unittest.TestCase):
    def test_latest_and_historical_gaps_preserve_exact_scope_and_attempts(self):
        a, b, c, d, e, f, g = [v*40 for v in "abcdef0"]
        records = [{"upstream_sha": x, "source_ref": ref, "status": "failed", "run_id": i, "attempt": 1}
                   for i, (x, ref) in enumerate([(c, "devel"), (e, "v1.0"), (g, "devel")], 1)]
        cohorts = [dict(engine_sha=x, tag="devel", paired_docs=1, all_worker_environments_paired_docs=3,
                        run_id=i, attempt=2) for i, x in enumerate((c, f), 4)]
        report = classify([a, b, c, d, e, f, "9"*40], records, list(reversed(cohorts)))
        self.assertEqual([r["state"] for r in report["commits"]],
                         ["pending", "pending", "archived", "skipped", "archived", "archived"])
        self.assertEqual(report["oldest_archived_devel"], f)
        self.assertEqual(report["off_first_parent_devel"], [g])
        runs = report["commits"][2]["runs"]
        self.assertEqual([(r["scope"], r["attempt"]) for r in runs], [("smoke", 1), ("corpus", 2)])
        self.assertEqual(runs[1]["paired_paths"], 3)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            publish(out, report)
            self.assertEqual(json.loads((out/"devel-history.json").read_bytes()), report)
            html = (out/"devel-history.html").read_text()
            self.assertIn("actions/runs/4/attempts/2", html)
            self.assertIn(f'id="sha-{d}"', html)
            self.assertIn("index.html#history", html)

    def test_unrelated_and_absent_devel_history_do_not_invent_skipped_commits(self):
        for records in ([], [dict(upstream_sha="c"*40, source_ref="devel", status="partial", run_id=2, attempt=1)]):
            report = classify(["a"*40, "b"*40], records, [])
            self.assertIsNone(report["oldest_archived_devel"])
            self.assertEqual([r["state"] for r in report["commits"]], ["pending"])
