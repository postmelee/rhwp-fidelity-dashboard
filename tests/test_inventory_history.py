import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inventory_history import REV, publish


def snapshot(files):
    return {"rows": [{"path": path, "blob": blob, "git_mode": mode} for path, blob, mode in files],
            "unique_blobs": len({blob for _, blob, _ in files}), "source_tree": "f" * 40}


class InventoryHistoryTests(unittest.TestCase):
    def test_aliases_and_per_path_changes_survive_content_deduplication(self):
        regular = "100644"
        blob = "1" * 40
        source = [("samples/a.hwp", blob, regular), ("samples/b.hwp", blob, regular)]
        next_source = [("samples/b.hwp", blob, "100755"), ("samples/c.hwpx", blob, regular)]
        later, same = "a" * 40, "b" * 40
        inventories = {REV: snapshot(source), later: snapshot(next_source), same: snapshot(next_source)}
        with tempfile.TemporaryDirectory() as tmp, patch(
                "inventory_history.source_snapshot", side_effect=lambda repo, rev: inventories[rev]):
            out = Path(tmp)
            publish(tmp, out, {REV: {"Fixed measurement corpus"}, later: {"devel"}, same: {"v1.0"}})
            initial, second, third = json.loads((out / "source-inventories.json").read_bytes())["revisions"]
            self.assertEqual((initial["paths"], initial["unique_blobs"]), (2, 1))
            self.assertEqual((second["added"], second["changed"], second["removed"]), (1, 1, 1))
            self.assertEqual(second["inventory"], third["inventory"])
            self.assertNotEqual(initial["inventory"], second["inventory"])
            raw = (out / second["inventory"]).read_bytes()
            self.assertEqual(Path(second["inventory"]).stem, hashlib.sha256(raw).hexdigest())
            path_id = hashlib.sha256(b"samples/b.hwp").hexdigest()
            self.assertEqual(json.loads(raw)["paths"][path_id], [blob, "100755"])
