import hashlib
import json
from collections import defaultdict
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from oracle_queue import add_print_table_leads, worklist
from registered_print_queue import acquisition_plan


class WorklistTests(unittest.TestCase):
    def test_archived_case_jobs_remain_review_leads_without_a_print_method(self):
        from archived_print_leads import add_archive_leads

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ref.pdf").write_bytes(b"ref")
            digest = hashlib.sha256(b"ref").hexdigest()
            source_sha = hashlib.sha256(b"source").hexdigest()
            job = "6209c614-1048-4ea3-9a0b-8777ceb34685"
            case = dict(input="a.hwpx", input_sha256=source_sha, pdf="ref.pdf", pdf_sha256=digest, mcp_job=job,
                        semantic_validation={"input": "a.hwpx", "hancom_pdf_pages": 1})
            header = dict(engine="2020", input_and_pdf_server_client_local_hashes_verified=True)
            archive = "print-provenance.json"

            def scan(rows, oracle=header):
                (root / archive).write_text(json.dumps(dict(cases=rows, oracle=oracle)))
                task = dict(path="a.hwpx", source_sha256=source_sha)
                add_archive_leads(root, {"tasks": [task]}, [archive], {"ref.pdf"})
                return task

            good = scan([case])
            lead, = good["paired_file_leads"]
            self.assertEqual((lead["job_id"], lead["tables"], lead["pdf_sha256"]), (job, [archive], digest))
            self.assertEqual(lead["recorded_pages"], 1)
            self.assertNotIn("pdf_print_method", lead)
            self.assertNotIn("print_table_leads", good)
            for rows in ([case, case], [dict(case, input="other.hwpx")], [dict(case, input_sha256=digest)],
                         [dict(case, pdf_sha256=source_sha)], [dict(case, mcp_job="invalid")],
                         [dict(case, semantic_validation={})],
                         [dict(case, semantic_validation={"input": "other.hwpx", "hancom_pdf_pages": 1})]):
                self.assertNotIn("paired_file_leads", scan(rows))
            self.assertNotIn("paired_file_leads", scan([case], {}))

    def test_archived_sweep_keeps_only_exact_original_and_job_candidates(self):
        from archived_print_leads import SWEEP_JOB_HEADER, add_visual_sweep_job_leads

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, pdf, guide = "samples/doc.hwpx", "kept.pdf", "review.md"
            (root / pdf).write_bytes(b"pdf")
            source_hash = hashlib.sha256(b"original").hexdigest()
            pdf_hash = hashlib.sha256(b"pdf").hexdigest()
            job = "6209c614-1048-4ea3-9a0b-8777ceb34685"
            task = {"path": source, "source_sha256": source_hash, "oracle_state": "needs_print_review",
                    "source_blob": "blob", "pdf_candidates": []}
            row = (f"| #12 | `{source}` `{source_hash}` | 2020 | "
                   f"`{pdf}` `{pdf_hash}` | `{job}` / 2 |")

            def scan(*rows):
                item = task.copy()
                report = {"paths": 1, "tasks": [item]}
                (root / guide).write_text("# Review\n\n" + SWEEP_JOB_HEADER + "\n" + "\n".join(rows))
                add_visual_sweep_job_leads(root, report, [guide], {pdf})
                return acquisition_plan(report, [])["queue"]

            queue = scan(row)
            lead, = queue["review_paired_files"][0]["reproduction_leads"]
            self.assertEqual((lead["job_id"], lead["recorded_engine"], lead["recorded_pages"]),
                             (job, "2020", 2))
            self.assertFalse(queue["ready"])
            self.assertFalse(scan(row, row)["review_paired_files"])
            for invalid in (row.replace(source, "private original"), row.replace(source_hash, pdf_hash),
                            row.replace(pdf_hash, source_hash), row.replace("/ 2", "/ logical 4, physical 2")):
                self.assertFalse(scan(invalid)["review_paired_files"])

    def test_archived_download_requires_same_job_held_pdf_and_exact_sweep_path(self):
        from archived_print_leads import add_downloaded_pdf_leads

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = "samples/chart.hwpx"
            pdf = "chart-2020.pdf"
            (root / pdf).write_bytes(b"ref")
            sha = hashlib.sha256(b"ref").hexdigest()
            job = "6209c614-1048-4ea3-9a0b-8777ceb34685"
            server = dict(job_id=job, status="success", engine="2020", target="pdf",
                          input_filename="chart.hwpx", output_filename=pdf, size=3, sha256=sha)
            receipt = dict(server, server=server.copy())
            result = dict(job_id=job, status="success", engine="2020", format="pdf", bytes=3)
            status = dict(job_id=job, terminal=True, status="succeeded", target="pdf",
                          engine="2020", result=result, output_bytes=3)
            summary = [{"hwp": original, "pdf": pdf}]

            def lookup():
                payload = {"pr_mcp2020_download.json": receipt, "pr_mcp2020_status.json": status,
                           "pr_visual_sweep_summary.json": summary}
                for name, value in payload.items():
                    (root / name).write_text(json.dumps(value))
                row = {"path": original}
                alias = {"path": "samples/other/chart.hwpx"}
                add_downloaded_pdf_leads(root, {"tasks": [row, alias]}, set(payload), {pdf})
                self.assertNotIn("reproduction_leads", alias)
                return row.get("reproduction_leads", [])

            lead, = lookup()
            self.assertEqual((lead["job_id"], lead["pdf_sha256"], lead["evidence_kind"]),
                             (job, sha, "archived_pdf_download"))
            summary[0]["hwp"] = "/private/chart.hwpx"
            self.assertEqual(lookup(), [])
            summary[0]["hwp"] = original
            result["job_id"] = "ffffffff-0000-4000-8000-ffffffffffff"
            self.assertEqual(lookup(), [])
            result["job_id"] = job
            (root / pdf).write_bytes(b"bad")
            self.assertEqual(lookup(), [])

    def test_linked_print_table_binds_both_digests_to_the_same_row(self):
        from oracle_queue import add_linked_print_tables

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guide = "samples/group/README.md"
            (root / guide).parent.mkdir(parents=True)
            (root / "kept.pdf").write_bytes(b"pdf")
            sha = hashlib.sha256(b"pdf").hexdigest()
            source_sha = hashlib.sha256(b"original").hexdigest()
            task = dict(path="samples/doc.hwp", source_sha256=source_sha)
            alias = dict(task, path="samples/other/doc.hwp")
            header = "| 대상 | 원문 | Print PDF | 원문 SHA-256 | PDF SHA-256 |"
            row = f"| A | [doc](../doc.hwp) | [PDF](../../kept.pdf) | `{source_sha}` | `{sha}` |"
            def check(lines):
                task.pop("reproduction_leads", None)
                (root / guide).write_text("\n".join(lines))
                add_linked_print_tables(root, {"tasks": [task, alias]}, [guide], {"kept.pdf"})
                self.assertNotIn("reproduction_leads", alias)
                return task.get("reproduction_leads", [])

            kept, = check([header, row, row])
            self.assertEqual((kept["pdf"], kept["pdf_sha256"]), ("kept.pdf", sha))
            self.assertFalse(check([header, row.replace(source_sha, sha), row.replace(sha + "` |", source_sha + "` |")]))
            self.assertFalse(check([header, "", row]))
            self.assertFalse(check([header, row.replace("../../kept.pdf", "../../../kept.pdf")]))
            (root / "kept.pdf").write_bytes(b"changed")
            self.assertFalse(check([header, row]))

    def test_visual_ledger_checks_paths_and_pdf_digest_before_routing(self):
        from oracle_queue import add_visual_ledger_leads

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = "kept.pdf"
            raw = b"archived PDF"
            (root / pdf).write_bytes(raw)
            sha = hashlib.sha256(raw).hexdigest()
            good = f"s/a.hwp\t{pdf}\t{sha}\tok\n"
            (root / "archive.tsv").write_text(
                "sample\tpdf\tpdf_sha256\tconvert_status\n" + good * 2
                + f"s/b.hwp\t{pdf}\twrong\tok\n"
                + f"s/c.hwp\t{pdf}\t{sha}\tfailed\n"
                + f"s/d.hwp\t../other.pdf\t{sha}\tok\n"
                + f"other/a.hwp\t{pdf}\t{sha}\tok\n")
            tasks = [dict(path=f"s/{name}.hwp", source_blob=name, source_sha256=name,
                          pdf_candidates=[], oracle_state="needs_print_review") for name in "abcd"]
            report = {"paths": len(tasks), "tasks": tasks}
            add_visual_ledger_leads(root, report, ["archive.tsv"], {pdf})
            plan = acquisition_plan(report, [])
            item, = plan["queue"]["review_existing_pdf"]
            lead, = item["visual_ledger_leads"]
            self.assertEqual((item["path"], lead["pdf_sha256"]), ("s/a.hwp", sha))
            self.assertEqual(plan["counts"]["check_local_print_preflight"], 3)
            self.assertEqual(plan["counts"]["ready"], 0)

    def test_documented_reference_requires_held_pair_and_reviewed_link(self):
        from oracle_queue import add_documented_pdf_leads

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, pdf = "samples/a.hwpx", "refs/alternate-name.pdf"
            (root / "refs").mkdir()
            (root / pdf).write_bytes(b"pdf")
            sha = hashlib.sha256(b"pdf").hexdigest()
            guide = f"`{source}` — [PDF]({pdf}) SHA-256 {sha}".encode()
            (root / "review.md").write_bytes(guide)
            record = {"pr": 1, "source": source, "source_sha256": "abc", "pdf": pdf, "pdf_sha256": sha,
                      "guide": "review.md", "guide_sha256": hashlib.sha256(guide).hexdigest()}

            def run(*records, pdfs=(pdf,), evidence=("review.md", "run_manifest.json")):
                task = {"path": source, "source_sha256": "abc", "source_blob": "blob",
                        "pdf_candidates": [], "oracle_state": "needs_print_review"}
                alias = dict(task, path="samples/alias.hwpx")
                report = {"paths": 2, "tasks": [task, alias]}
                add_documented_pdf_leads(root, report, records, set(pdfs), set(evidence))
                return acquisition_plan(report, [])

            rows = run(record, record)["queue"]
            kept, = rows["review_paired_files"]
            self.assertEqual(kept["path"], source)
            self.assertEqual(len(kept["reproduction_leads"]), 1)
            self.assertEqual([r["path"] for r in rows["check_local_print_preflight"]], ["samples/alias.hwpx"])
            self.assertEqual(rows["ready"], [])
            self.assertEqual(run(record, pdfs=())["counts"]["review_paired_files"], 0)
            self.assertEqual(run(record, evidence=())["counts"]["review_paired_files"], 0)
            for field in ("source_sha256", "guide_sha256", "pdf_sha256"):
                self.assertEqual(run(dict(record, **{field: "changed"}))["counts"]["review_paired_files"], 0)
            (root / pdf).write_bytes(b"changed")
            self.assertEqual(run(record)["counts"]["review_paired_files"], 0)

            (root / pdf).write_bytes(b"pdf")
            guide = f"## a.hwpx\n[reference]({pdf})".encode()
            (root / "review.md").write_bytes(guide)
            record = dict(record, guide_sha256=hashlib.sha256(guide).hexdigest())
            self.assertEqual(run(record)["counts"]["review_paired_files"], 0)
            run_record = dict(record, manifest="run_manifest.json")
            provenance = {"hwp": {"path": source, "sha256": "abc"}, "pdf": {"path": pdf, "sha256": sha}}
            manifest = root / "run_manifest.json"
            manifest.write_text(json.dumps({"provenance": provenance}))
            self.assertEqual(run(run_record)["counts"]["review_paired_files"], 1)
            misplaced = b"## a.hwpx\n[reference](refs/resaved.pdf)"
            (root / "review.md").write_bytes(misplaced)
            changed = dict(run_record, guide_sha256=hashlib.sha256(misplaced).hexdigest())
            self.assertEqual(run(changed)["counts"]["review_paired_files"], 0)
            (root / "review.md").write_bytes(guide)
            provenance["hwp"]["path"] = "samples/resaved.hwpx"
            manifest.write_text(json.dumps({"provenance": provenance}))
            self.assertEqual(run(run_record)["counts"]["review_paired_files"], 0)

    def test_pr7200_restored_input_joins_only_its_final_pdf_and_hash(self):
        from oracle_queue import add_pr7200_reference_leads

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = Path("samples/stored-nested-content-flow")
            fixture = Path("tests/fixtures/pr7200_hancom_recomposed")
            pdf = Path("pdf/pr7200/width-top-recomposed-2020.pdf")
            for directory in (sample, fixture, pdf.parent):
                (root / directory).mkdir(parents=True)
            (root / sample / "README.md").write_text("")
            (root / pdf).write_bytes(b"recomposed")
            source_hash = hashlib.sha256(b"current source").hexdigest()
            pdf_hash = hashlib.sha256(b"recomposed").hexdigest()
            (root / fixture / "README.md").write_text(
                f"| `width-top.hwp` / `{pdf.name}` | `{source_hash}` | `{pdf_hash}` |\n"
            )
            current = {"path": str(sample / "width-top.hwp"), "source_sha256": source_hash}
            alias = dict(current, path=str(fixture / "width-top.hwp"))
            report = {"tasks": [current, alias]}
            add_pr7200_reference_leads(root, report, {str(pdf)})
            self.assertEqual([lead["pdf"] for lead in current.pop("reproduction_leads")], [str(pdf)])
            self.assertNotIn("reproduction_leads", alias)
            current["source_sha256"] = "0" * 64
            add_pr7200_reference_leads(root, report, {str(pdf)})
            self.assertNotIn("reproduction_leads", current)
            current["source_sha256"] = source_hash
            (root / pdf).write_bytes(b"obsolete print")
            add_pr7200_reference_leads(root, report, {str(pdf)})
            self.assertNotIn("reproduction_leads", current)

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

    def test_indexed_candidates_hold_print_and_preserve_untracked_alias(self):
        tasks = [{"path": path, "source_sha256": sha, "source_blob": sha,
                  "pdf_candidates": [], "oracle_state": "needs_print_review"}
                 for path, sha in [("new", "a"), ("alias", "a"), ("pending", "b"), ("tracked", "c")]]
        worklist = {"paths": len(tasks), "tasks": tasks}
        tracked = [{"input": "tracked", "source_sha256": "c"}]
        indexed = [{"input": "new", "source_sha256": "a"}]
        report = acquisition_plan(worklist, tracked, indexed)
        for state, path in [("ready", "tracked"), ("indexed_pending_intake", "new"),
                            ("review_same_bytes_reference", "alias"), ("check_local_print_preflight", "pending")]:
            self.assertEqual([row["path"] for row in report["queue"][state]], [path])
        self.assertEqual(sum(report["counts"].values()), len(tasks))
        self.assertEqual(report["ready_distinct_source_bytes"], 1)
        with self.assertRaisesRegex(ValueError, "Indexed Print"):
            acquisition_plan(worklist, tracked, [dict(indexed[0], source_sha256="wrong")])

    def test_acquisition_retains_deferral_axes_when_a_receipt_is_available(self):
        held = {"axes": ["oracle", "render_page"], "issue": "7729"}
        rows = [{"path": path, "source_sha256": "shared", "source_blob": "blob",
                 "oracle_state": "deferred_oracle", "visual_deferrals": [held], "pdf_candidates": []}
                for path in ("registered.hwp", "alias.hwp")]
        ready = [{"input": "registered.hwp", "source_sha256": "shared"}]
        plan = acquisition_plan({"paths": 2, "tasks": rows}, ready)
        for group in ("ready", "review_same_bytes_reference"):
            item, = plan["queue"][group]
            self.assertEqual(item["visual_deferrals"], [held])
            self.assertEqual(item["oracle_state"], "deferred_oracle")
        with self.assertRaisesRegex(ValueError, "denominator"):
            acquisition_plan({"paths": 2, "tasks": rows + rows[:1]}, ready)

    def test_resolver_candidate_prefers_exact_evidence_and_retains_other_pdfs(self):
        candidates = [{"path": "other.pdf", "audit_status": "candidate"}]
        rows = [
            {"path": "job", "print_table_leads": [{"exact_path": True}]},
            {"path": "alias", "print_table_leads": [{"exact_path": False}]},
            {"path": "pair", "paired_file_leads": [{"pdf": "held.pdf"}]},
            {"path": "repro", "reproduction_leads": [{"pdf": "held.pdf"}]},
            {"path": "both", "paired_file_leads": [{"pdf": "held.pdf"}],
             "print_table_leads": [{"exact_path": False}, {"exact_path": True}]},
            {"path": "invalid", "oracle_state": "review_invalid_receipt",
             "print_table_leads": [{"exact_path": True}]},
        ]
        tasks = [{"source_blob": "blob", "source_sha256": row["path"], "pdf_candidates": candidates,
                  "oracle_state": "review_candidate", **row} for row in rows]
        plan = acquisition_plan({"paths": len(tasks), "tasks": tasks}, [])
        queue = plan["queue"]
        self.assertEqual([r["path"] for r in queue["review_print_table"]], ["both", "job"])
        self.assertEqual([r["path"] for r in queue["review_paired_files"]], ["pair", "repro"])
        self.assertEqual([r["path"] for r in queue["review_existing_pdf"]], ["alias"])
        self.assertEqual([r["path"] for r in queue["review_other"]], ["invalid"])
        self.assertEqual(plan["counts"]["ready"], 0)
        self.assertEqual(sum(plan["counts"].values()), len(tasks))
        self.assertTrue(all(r["pdf_candidates"] == candidates for items in queue.values() for r in items))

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

    def test_reproduction_table_requires_explicit_pair_and_both_hashes(self):
        from oracle_queue import add_reproduction_leads, REPRODUCTION_DIR

        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            directory = repo / REPRODUCTION_DIR
            directory.mkdir(parents=True)
            (repo / "ok.pdf").write_bytes(b"pdf")
            sha = hashlib.sha256(b"pdf").hexdigest()
            (directory / "input-integrity.tsv").write_text(
                "path\tbytes\tsha256\tprs\troles\tHEAD_content\n"
                f"ok.pdf\t3\t{sha}\t321\tpdf\t일치\nx.hwp\t3\thash\t321\tinput\t일치\n")
            row = "| PR #321 | [x](<../../../../x.hwp>) | [pdf](<../../../../ok.pdf>) | 2022 | default |\n"
            (directory / "visual-reproduction.md").write_text(row * 2 + row.replace("#321", "#123"))
            task = dict(path="x.hwp", source_sha256="hash", source_blob="blob", pdf_candidates=[],
                        oracle_state="needs_print_review")
            work = {"paths": 1, "tasks": [task]}
            add_reproduction_leads(repo, work, {"ok.pdf"})
            item, = acquisition_plan(work, [])["queue"]["review_paired_files"]
            lead, = item["reproduction_leads"]
            self.assertEqual((lead["pr"], lead["pdf_sha256"]), (321, sha))
            del task["reproduction_leads"]
            task["source_sha256"] = "changed"
            add_reproduction_leads(repo, work, {"ok.pdf"})
            self.assertNotIn("reproduction_leads", task)
            task["source_sha256"] = "hash"
            (repo / "ok.pdf").write_bytes(b"replacement")
            add_reproduction_leads(repo, work, {"ok.pdf"})
            self.assertNotIn("reproduction_leads", task)

    def test_archived_file_pairs_retain_review_scope_and_source_tables(self):
        from oracle_queue import add_paired_file_leads

        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            (repo / "ref.pdf").write_bytes(b"held")
            sha = hashlib.sha256(b"held").hexdigest()
            head = "input\tinput_sha256\tpdf\tpdf_sha256\tpages\texecuted_input\texecuted_pdf\n"
            row = f"one.hwp\tinput-digest\tref.pdf\t{sha}\t4\tone.hwp\tref.pdf\n"
            (repo / "fixture.tsv").write_text(head + row + row.replace("ref.pdf", "../ref.pdf")
                                             + row.replace(sha, "a"*64) + row.replace("input-digest", "old-source"))
            (repo / "sweep.tsv").write_text(head + row.replace("4\tone.hwp", "4\told/run.hwp"))
            # A sweep can render fewer pages than its reference. Duplicate backend
            # rows identify one held pair and contribute no release scores.
            ref_header = "input\tinput_sha256\tpdf\tpdf_sha256\treference_pages\tcandidate_pages\n"
            ref_row = f"one.hwp\tinput-digest\tref.pdf\t{sha}\t4\t2\n"
            (repo / "reference.tsv").write_text(ref_header + ref_row * 2 + ref_row.replace("\t4\t2", "\t0\t2"))
            task = dict(path="one.hwp", source_blob="blob", source_sha256="input-digest",
                        pdf_candidates=[], oracle_state="needs_print_review")
            work = {"paths": 2, "tasks": [task, dict(task, path="alias.hwp")]}
            add_paired_file_leads(repo, work, ["sweep.tsv", "fixture.tsv", "reference.tsv"], {"ref.pdf"})
            plan = acquisition_plan(work, [])
            self.assertEqual(plan["counts"]["ready"], 0)
            self.assertEqual(plan["counts"]["check_local_print_preflight"], 1)
            item, = plan["queue"]["review_paired_files"]
            lead, = item["paired_file_leads"]
            self.assertEqual(lead, {"pdf": "ref.pdf", "pdf_sha256": sha, "recorded_pages": 4,
                                    "tables": ["fixture.tsv", "reference.tsv", "sweep.tsv"], "relocated_execution_tables": ["sweep.tsv"]})
            task["oracle_state"] = "deferred_oracle"
            self.assertEqual(acquisition_plan(work, [])["counts"]["review_deferral"], 1)
