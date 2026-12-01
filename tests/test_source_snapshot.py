import unittest
from unittest.mock import patch

from corpus_inventory import source_snapshot


class SourceSnapshotTests(unittest.TestCase):
    def test_snapshot_pins_explicit_commit_and_retains_duplicate_paths(self):
        revision, tree, blob = "a" * 40, "b" * 40, "c" * 40
        files = {"samples/b.hwpx": (blob, "100644"), "samples/a.hwpx": (blob, "100644")}
        with patch("corpus_inventory.git", side_effect=[b"commit\n", (tree + "\n").encode()]) as git:
            with patch("corpus_inventory.sources", return_value=files) as sources:
                result = source_snapshot("/repo", revision)
        git.assert_any_call("/repo", "cat-file", "-t", revision)
        sources.assert_called_once_with("/repo", revision)
        self.assertEqual((result["source_revision"], result["source_tree"]), (revision, tree))
        self.assertEqual((result["source_paths"], result["unique_blobs"]), (2, 1))
        self.assertEqual([row["path"] for row in result["rows"]], ["samples/a.hwpx", "samples/b.hwpx"])
        self.assertEqual([row["paths_with_same_blob"] for row in result["rows"]], [2, 2])

    def test_rejects_moving_refs_and_non_commit_objects(self):
        with self.assertRaises(ValueError):
            source_snapshot("/repo", "devel")
        with patch("corpus_inventory.git", return_value=b"tree\n"):
            with self.assertRaises(ValueError):
                source_snapshot("/repo", "a" * 40)
