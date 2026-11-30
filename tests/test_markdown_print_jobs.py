import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archived_print_leads import add_markdown_job_leads


class MarkdownPrintJobsTest(unittest.TestCase):
    def test_preserved_job_binds_both_files_without_admission(self):
        source = "samples/one.hwpx"
        source_hash = "a" * 64
        pdf = "pdf/one.pdf"
        data = b"archived PDF"
        pdf_hash = hashlib.sha256(data).hexdigest()
        job = "00112233-4455-6677-8899-aabbccddeeff"
        header = "| 입력 | input SHA-256 | job | PDF | PDF SHA-256 | bytes |\n"
        row = f"| one.hwpx | `{source_hash}` | `{job}` | `{pdf}` | `{pdf_hash}` | {len(data)} |\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pdf").mkdir()
            (root / pdf).write_bytes(data)

            def scan(body, paths=(source,)):
                tasks = [{"path": p, "source_sha256": source_hash} for p in paths]
                (root / "evidence.md").write_text(body)
                add_markdown_job_leads(root, {"tasks": tasks}, ["evidence.md"], {pdf})
                return [v for task in tasks for v in task.get("reproduction_leads", [])]

            lead, = scan(header + row)
            self.assertEqual((lead["job_id"], lead["pdf_sha256"]), (job, pdf_hash))
            alias = "tests/fixtures/one.hwpx"
            self.assertFalse(scan(header + row, (source, alias)))
            self.assertEqual(len(scan(header + row.replace("one.hwpx", source), (source, alias))), 1)
            for bad in (row, header + row * 2, header + row.replace(source_hash, "b" * 64),
                        header + row.replace(pdf_hash, "0" * 64), header + row.replace(f" {len(data)} |", " 1 |")):
                with self.subTest(bad=bad):
                    self.assertFalse(scan(bad))
