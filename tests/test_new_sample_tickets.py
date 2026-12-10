import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import new_sample_tickets as tickets


class BatchTickets(unittest.TestCase):
    @patch("new_sample_tickets.inspect_save_layout")
    @patch("new_sample_tickets.git", return_value=b"document")
    def test_only_untracked_requests_with_known_profiles(self, read, inspect):
        sha = hashlib.sha256(b"document").hexdigest()
        row = {"path": "samples/a.hwp", "decision": "needs_print",
               "source_sha256": sha, "source_blob": "a" * 40}
        inspect.side_effect = [{"saved_layout": "2022"}, {"saved_layout": "2024"},
                               {"saved_layout": None, "layout_review": "missing_save_version"}]
        rows = [row, {**row, "path": "samples/b.hwp"}, {**row, "path": "samples/c.hwp"},
                {**row, "path": "samples/d.hwp"}, {**row, "decision": "reuse"},
                {**row, "decision": "hold", "reason": "indexed_reference_unverified"}]
        batch, counts, review = tickets.requests_for({"changes": rows}, Path("."),
                                                     {("samples/d.hwp", sha)})
        self.assertEqual([r["engine"] for r in batch], ["2020", "2024"])
        self.assertEqual(read.call_count, 3)
        self.assertEqual(counts["dashboard_reference"], 1)
        self.assertEqual([r["reason"] for r in review],
                         ["missing_save_version", "indexed_reference_unverified"])

    def test_durable_batches(self):
        rows = [{"path": "samples/한`글" + str(i), "data": "x" * 350} for i in range(340)]
        bodies = list(tickets.ticket_bodies("a" * 40, rows))
        self.assertGreater(len(bodies), 1)
        self.assertTrue(all(len(body.encode()) < 65536 for body in bodies))
        parsed = [json.loads(body.split("```json\n")[1].split("\n```")[0]) for body in bodies]
        self.assertEqual(rows, [r for chunk in parsed for r in chunk["requests"]])
        again = list(tickets.ticket_bodies("b" * 40, rows))
        self.assertEqual([b.splitlines()[0] for b in bodies], [b.splitlines()[0] for b in again])

    @patch.dict("os.environ", GITHUB_REPOSITORY="owner/repo")
    @patch("new_sample_tickets.gh")
    def test_repeat_and_retire(self, gh):
        body, = tickets.ticket_bodies("a" * 40, [{"path": "samples/a.hwp"}])
        issue = {"title": tickets.TITLE + "1", "user": {"login": "github-actions[bot]"},
                 "number": 4, "state": "open", "body": body}
        gh.return_value = json.dumps([[issue]]).encode()
        tickets.publish([body])
        self.assertEqual(gh.call_count, 1)
        tickets.publish([])
        self.assertEqual(gh.call_args.kwargs["payload"], {"state": "closed"})
        issue["state"] = "closed"
        gh.return_value = json.dumps([[issue]]).encode()
        tickets.publish([body])
        self.assertEqual(gh.call_args.kwargs["payload"], {"state": "open", "body": body})
