import hashlib
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from corpus_inventory import REV
from print_source_plan import source_plan


class PrintSourcePlanTests(unittest.TestCase):
    def setUp(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("version.xml", '<HCFVersion appVersion="13, 0, 0, 4200 WIN32LE"/>')
        data = stream.getvalue()
        self.blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        self.read = Mock(return_value=data)
        names = ["samples/a.hwpx", "samples/b.hwpx"]
        self.tree = dict(zip(names, [(self.blob, "100644"), (self.blob, "100755")]))
        self.rows = [{"path": name, "source_blob": self.blob,
                      "source_sha256": hashlib.sha256(data).hexdigest(),
                      "pdf_candidates": []} for name in names]
        self.report = {"source_revision": REV, "reference_revision": "c" * 40,
                       "acquisition": {"paths": 3800, "counts": {"check_local_print_preflight": 2},
                                       "queue": {"check_local_print_preflight": self.rows}}}

    def test_alias_paths_remain_independent_with_one_byte_read(self):
        plan = source_plan(self.report, self.tree, self.read)
        self.read.assert_called_once_with(self.blob)
        self.assertEqual((plan["inventory_paths"], plan["queued_paths"], plan["unique_sources"]),
                         (3800, 2, 1))
        self.assertEqual(plan["paths_by_saved_layout"], {"2024": 2})
        self.assertEqual([r["path"] for r in plan["sources"][0]["paths"]], list(self.tree))

    def test_unreadable_save_metadata_retains_the_path(self):
        data = b"unrecognized"
        self.read.return_value = data
        for row in self.rows:
            row["source_sha256"] = hashlib.sha256(data).hexdigest()
        self.assertEqual(source_plan(self.report, self.tree, self.read)["paths_by_saved_layout"],
                         {"undetermined": 2})

    def test_stale_hash_and_duplicate_path_rejected(self):
        self.rows[1]["source_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "differs"):
            source_plan(self.report, self.tree, self.read)
        self.rows[1] = self.rows[0]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            source_plan(self.report, self.tree, self.read)
