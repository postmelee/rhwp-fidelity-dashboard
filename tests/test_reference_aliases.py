from hashlib import sha256
from io import BytesIO
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from receipt_cohort import verify_reference_aliases
from registered_print_queue import alias_evidence, reviewed_print_note


class PrintReferenceAliasTests(unittest.TestCase):
    def test_queue_compares_each_candidate_name_before_suggesting_an_alias(self):
        path = "samples/target.hwp"
        candidate = {"path": path, "source_sha256": "a" * 64, "source_blob": "b" * 40,
                     "pdf_candidates": []}
        queue = {"queue": {"review_same_bytes_reference": [candidate]}}
        renamed = {"input": "archive/original.hwp", "source_sha256": "a" * 64,
                   "pdf": "pdf/original.pdf", "pdf_sha256": "c" * 64, "pages": 1, "hancom": "2020"}
        same = dict(renamed, input="archive/target.hwp")
        work = {"tasks": [candidate, dict(candidate, path=renamed["input"]),
                          dict(candidate, path=same["input"])]}
        def result(*references):
            return alias_evidence(work, queue, references)[0]

        row = result(renamed)
        self.assertEqual(row["status"], "different_basename")
        self.assertFalse(row["references"][0]["same_basename"])
        row = result(renamed, same)
        self.assertEqual(row["status"], "single_reference")
        self.assertEqual([r["same_basename"] for r in row["references"]], [False, True])
        self.assertEqual(result(renamed, dict(same, pdf_sha256="d" * 64))["status"], "conflicting_recipes")
        candidate["pdf_candidates"] = [{"path": "pdf/other.pdf"}]
        self.assertEqual(result(renamed)["status"], "existing_pdf_review")

    def test_only_identical_input_and_print_recipe_can_share_reference(self):
        original = {"id": "registered-original", "input": "samples/source.hwp",
                    "source_sha256": "a" * 64, "pdf_sha256": "b" * 64, "pages": 2,
                    "compat": "2022", "reference_evidence": "tests/receipt.json"}
        alias = dict(original, id="alias-copy", input="mydocs/source.hwp",
                     reference_alias_of=original["id"])
        verify_reference_aliases({"documents": [original, alias]})
        for field, value in (("source_sha256", "0" * 64), ("pdf_sha256", "1" * 64),
                             ("compat", "2024"), ("pages", 3), ("input", "mydocs/other.hwp"),
                             ("reference_alias_of", "unregistered")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_reference_aliases({"documents": [original, dict(alias, **{field: value})]})


    def test_different_hwpx_basename_requires_the_same_closed_package(self):
        def package(section, extra=None):
            data = BytesIO()
            with ZipFile(data, "w") as archive:
                archive.writestr("mimetype", "application/hwp+zip")
                archive.writestr("Contents/content.hpf", '<package href="Contents/section0.xml"/>')
                archive.writestr("Contents/header.xml", "<header/>")
                archive.writestr("Contents/section0.xml", section)
                if extra:
                    archive.writestr(extra, "unexpected")
            return data.getvalue()

        def configuration(data):
            original = {"id": "original", "input": "samples/printed.hwpx",
                        "source_sha256": sha256(data).hexdigest(),
                        "pdf_sha256": "b" * 64, "compat": "2022", "pages": 1}
            alias = dict(original, id="copy", input="samples/different.hwpx",
                         reference_alias_of="original", reference_alias_policy="self-contained-hwpx-v1")
            return {"corpus_sha": "c" * 40, "documents": [original, alias]}

        good = package("<section/>")
        verify_reference_aliases(configuration(good), read=lambda _rev, _path: good)
        with self.assertRaisesRegex(ValueError, "asset_hash_mismatch"):
            verify_reference_aliases(configuration(good), read=lambda _rev, path:
                                     b"changed" if path.endswith("different.hwpx") else good)
        for data, failure in (
            (package('<section href="https://example.com/image.png"/>'), "external resource"),
            (package('<section><fieldBegin type="PATH"/></section>'), "dynamic print dependency"),
            (package("<section/>", extra="Scripts/sourceScripts"), "Unsupported HWPX alias package"),
        ):
            with self.subTest(failure=failure), self.assertRaisesRegex(ValueError, failure):
                verify_reference_aliases(configuration(data), read=lambda _rev, _path: data)



class ReviewedPrintNotesTests(unittest.TestCase):
    def test_source_notes_are_scoped_to_their_registered_revision(self):
        registered = {"sample": "samples/a.hwp", "source_sha256": "a" * 64}
        original = {"registered": registered, "note": "old.json", "markers": ["old Print"],
                    "hancom": "2020", "compat": "2022"}
        reviewed = {"revision": "new", "entries": [
            dict(original, revision="old"),
            dict(original, note="new.json", markers=["new Print"], hancom="2024"),
        ]}
        read = Mock(side_effect=[b"old Print", b"new Print", b"changed"])
        with patch("registered_print_queue.read_json", return_value=reviewed):
            self.assertEqual(reviewed_print_note("old", registered, read)[:2], ("2020", "2022"))
            self.assertEqual(reviewed_print_note("new", registered, read)[:2], ("2024", "2022"))
            self.assertIsNone(reviewed_print_note("other", registered, read))
            self.assertIsNone(reviewed_print_note("new", dict(registered, source_sha256="b" * 64), read))
            with self.assertRaisesRegex(ValueError, "Reviewed Print details changed"):
                reviewed_print_note("new", registered, read)
        self.assertEqual(read.call_count, 3)
