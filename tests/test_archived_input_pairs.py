import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from archived_input_pairs import add_input_pairs
from registered_print_queue import acquisition_plan


class ArchivedInputPairs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for path, data in (("doc.hwp", b"source"), ("ref.pdf", b"pdf"), ("alt.pdf", b"other")):
            (self.root / path).write_bytes(data)
        self.sha = hashlib.sha256(b"source").hexdigest()
        self.pdf = hashlib.sha256(b"pdf").hexdigest()
        self.task = dict(path="doc.hwp", source_sha256=self.sha, source_blob="blob",
                         oracle_state="outside_resolver_scope", pdf_candidates=[])
        self.work = {"tasks": [self.task], "paths": 1}
        self.header = "key\tbackend\tinput\tinputSha256\tpdf\tpdfSha256\tpages\n"
        self.native = f"k\tnative\tdoc.hwp\t{self.sha}\tref.pdf\t{self.pdf}\t1\n"
        self.role_header = "key\trole\tbytes\tsha256\trepository_path\n"
        self.input_row = f"k\tinput\t6\t{self.sha}\tdoc.hwp\n"
        self.pdf_row = f"k\tpdf\t3\t{self.pdf}\tref.pdf\n"

    def run_tables(self, tables, sources=None, pdfs=None):
        for name, content in tables.items():
            (self.root / name).write_text(content, encoding="utf-8")
        self.task.pop("archived_input_leads", None)
        add_input_pairs(self.root, self.work, tables, {"doc.hwp"} if sources is None else sources,
                        {"ref.pdf", "alt.pdf"} if pdfs is None else pdfs)
        return self.task.get("archived_input_leads", [])

    def test_roles_and_repeated_backend_rows_are_one_bound_pair(self):
        vertical = self.role_header + self.input_row + self.pdf_row
        row = self.header + self.native + self.native.replace("native", "wasm")
        lead, = self.run_tables({"a.tsv": vertical, "b.tsv": row})
        self.assertEqual(lead, {"pdf": "ref.pdf", "pdf_sha256": self.pdf,
                                "recorded_pages": 1, "tables": ["a.tsv", "b.tsv"]})
        queue = acquisition_plan(self.work, [])
        self.assertEqual(queue["counts"]["ready"], 0)
        entry, = queue["queue"]["review_paired_files"]
        self.assertEqual(entry["archived_input_leads"], [lead])
        self.assertNotIn("recorded_pages", self.run_tables({"a.tsv": vertical})[0])

    def test_missing_fields_duplicate_roles_and_nonmatching_files(self):
        for table in (
            self.role_header + self.input_row + self.pdf_row + self.pdf_row,
            self.role_header + self.input_row + self.pdf_row.replace("\t3\t", "\t4\t"),
            self.role_header + self.input_row.replace("\t6\t", "\t1\t") + self.pdf_row,
            self.header + self.native.replace(self.sha, self.pdf),
            self.header + self.native.replace(self.pdf, self.sha),
            self.header + self.native.replace("doc.hwp", "/private/doc.hwp"),
            self.header + self.native.replace("doc.hwp", "ref.pdf"),
            self.header + self.native.replace("ref.pdf", "../ref.pdf"),
            "key\tinput\treference_pdf\tpages\nk\tdoc.hwp\tref.pdf\t1\n",
        ):
            with self.subTest(table=table):
                self.assertEqual(self.run_tables({"a.tsv": table}), [])
        row = {"a.tsv": self.header + self.native}
        self.assertEqual(self.run_tables(row, sources=set()), [])
        self.assertEqual(self.run_tables(row, pdfs=set()), [])
        (self.root / "doc.hwp").write_bytes(b"source changed after inventory")
        self.assertEqual(self.run_tables(row), [])

    def test_competing_references_and_conflicting_page_counts_are_held(self):
        alt = self.native.replace("ref.pdf", "alt.pdf").replace(self.pdf, hashlib.sha256(b"other").hexdigest())
        for second in (alt, self.native.replace("\t1\n", "\t2\n")):
            self.assertEqual(self.run_tables({"a.tsv": self.header + self.native + second}), [])
            self.assertEqual(self.run_tables({"a.tsv": self.header + self.native,
                                              "b.tsv": self.header + second}), [])
            self.assertEqual(self.run_tables({"a.tsv": self.header + self.native + second,
                                              "b.tsv": self.header + self.native}), [])
        self.task["paired_file_leads"] = [{"pdf_sha256": "different"}]
        self.assertEqual(self.run_tables({"a.tsv": self.header + self.native}), [])

    def test_alternate_exact_path_contracts(self):
        for header, row in (
            ("key input inputSha256 reference referenceSha256 pages", f"k doc.hwp {self.sha} ref.pdf {self.pdf} 1"),
            ("key input_repository_path input_sha256 reference_repository_path reference_sha256",
             f"k doc.hwp {self.sha} ref.pdf {self.pdf}"),
            ("key input input_sha256 input_bytes reference_pdf reference_pdf_sha256 reference_pdf_bytes reference_pages",
             f"k doc.hwp {self.sha} 6 ref.pdf {self.pdf} 3 1"),
        ):
            with self.subTest(header=header):
                table = header.replace(" ", "\t") + "\n" + row.replace(" ", "\t") + "\n"
                self.assertEqual(len(self.run_tables({"a.tsv": table})), 1)
        table = ("문서\t종류\t경로\t실측_SHA256\t바이트\t커밋_포함\n"
                 f"k\tinput\tdoc.hwp\t{self.sha}\t6\t커밋과 일치\n"
                 f"k\tpdf\tref.pdf\t{self.pdf}\t3\t커밋과 일치\n")
        self.assertEqual(len(self.run_tables({"a.tsv": table})), 1)
        self.assertEqual(self.run_tables({"a.tsv": table.replace("커밋과 일치", "미포함", 1)}), [])
