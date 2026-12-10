import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reviewed_print_aliases as aliases


class ReviewedPrintAliasesTests(unittest.TestCase):
    def test_scope_requires_exact_source_donor_and_both_hashes(self):
        for source, (donor, source_sha, pdf_sha) in aliases.PAIRS.items():
            with self.subTest(source=source):
                self.assertTrue(aliases.matches(source, donor, source_sha, pdf_sha))
                self.assertFalse(aliases.matches(source + ".bak", donor, source_sha, pdf_sha))
                self.assertFalse(aliases.matches(source, source, source_sha, pdf_sha))
                self.assertFalse(aliases.matches(source, donor, "0" * 64, pdf_sha))
                self.assertFalse(aliases.matches(source, donor, source_sha, "0" * 64))
