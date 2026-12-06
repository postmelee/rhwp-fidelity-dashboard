from collections import defaultdict
from pathlib import Path, PurePosixPath
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from archived_hwpx_job import (ALPHA_INPUTS, ALPHA_ORACLE, ARCHIVE_KIND, CELL_PICTURE, LEGAL, LEGAL_INPUT, PALETTE, SIDECARS,
                               TEXTBOX_ORIGINAL, TITLE_EDITS, TITLE_EDIT_STEMS, TOPOLOGY_PRINTS, records,
                               verify_archived_hwpx_job, verify_textbox_reuse)
from archived_job_tables import MANUAL_MULTILINE_INPUTS, MANUAL_MULTILINE_PRINT
from cloud_print_site import build, read_measurements
from cohort_site import add_revision_coverage, additional_cloud_coverage
from core import PROTOCOL, digest, write_json
from diagnostic_print_contract import raster_records


class CloudPrintSite(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.corpus = Path(temporary.name)
        self.inventory = {"source_revision": "1" * 40}
        self.source = "samples/review.hwpx"
        (self.corpus / "print-acquisition.tsv").write_text(
            "path\tgit_blob\tsource_sha256\tstate\n"
            f"{self.source}\t{'2' * 40}\t{'3' * 64}\tcheck_local_print_preflight\n",
            encoding="utf-8",
        )
        self.case = {
            "source": self.source, "source_blob": "2" * 40, "source_sha256": "3" * 64,
            "pdf_sha256": "4" * 64, "receipt_sha256": "5" * 64, "engine_sha": "6" * 40,
            "print": {"engine": "2020", "hancom_version": "11.0.0.9172", "method": 0,
                      "mode": "hancom2020_pdf_driver_one_up", "input_preprocess": "none", "pages": 1},
            "measurement": {"protocol": PROTOCOL, "compat": "2022", "native": [9977], "wasm": [9981]},
        }

    def save(self):
        write_json(self.corpus / "cloud-print-measurements.json",
                   {"inventory_revision": self.inventory["source_revision"], "cases": [self.case]})

    def test_publishes_numeric_record_and_page(self):
        self.save()
        out = self.corpus / "out"
        self.assertIn("cloud-print.html", build(self.corpus, out, self.inventory))
        page = (out / "cloud-print.html").read_text()
        self.assertIn("99.81%", page)
        self.assertEqual({p.name for p in out.iterdir()}, {"cloud-print.html", "cloud-print-measurements.json"})

    def test_rejects_preprocessed_print_and_incomplete_backend(self):
        checks = ((self.case["print"], "input_preprocess", "scripts_disabled"),
                  (self.case["measurement"], "wasm", []),
                  (self.case, "source_blob", "7" * 40),
                  (self.case, "private_path", "/local/original.hwpx"))
        for target, key, invalid in checks:
            with self.subTest(field=key):
                before = target.copy()
                target[key] = invalid
                self.save()
                with self.assertRaises(ValueError):
                    read_measurements(self.corpus, self.inventory)
                target.clear()
                target.update(before)

    def test_reused_print_is_bound_to_frozen_donor_and_exact_receipt(self):
        source, donor = "samples/renamed.hwp", "samples/printed.hwp"
        revision = self.inventory["source_revision"]
        evidence = "mydocs/print-jobs.json"
        self.case.update(source=source, reused_print_from=donor, receipt_origin={"revision": revision, "path": evidence})
        self.case["print"].update(hancom_version="11.0.0.9136", input_preprocess="not recorded")
        self.case["evidence"] = {k: "a" * 64 for k in ("build_sha256", "native_sha256", "wasm_sha256",
                                                       "javascript_sha256", "environment_sha256")}
        for key in ("tsv_sha256", "manifest_sha256"):
            self.case["evidence"][key] = {backend: "b" * 64 for backend in ("native", "wasm")}
        with (self.corpus / "print-acquisition.tsv").open("a") as stream:
            for path in (source, donor):
                stream.write(f"{path}\t{'2' * 40}\t{'3' * 64}\tready\n")
        original = {"id": "original", "input": donor, "source_sha256": "3" * 64,
                    "pdf_sha256": "4" * 64, "reference_evidence_sha256": "5" * 64,
                    "reference_revision": revision, "reference_evidence": evidence,
                    "reference_archive": "reviewed-desktop-download-v1", "hancom": "2020",
                    "hancom_version": "11.0.0.9136", "pages": 1, "compat": "2022"}
        alias = dict(original, id="alias", input=source, reference_alias_of="original",
                     reference_alias_policy="self-contained-hwp-v1")
        write_json(self.corpus / "receipt-cohort.json", {"corpus_sha": revision, "documents": [original]})
        write_json(self.corpus / "track-additions.json", {"corpus_sha": revision, "registry": "registry.json",
                                                         "documents": [alias]})
        self.save()
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        self.assertIn("Reused independent Print from <code>samples/printed.hwp</code>",
                      (out / "cloud-print.html").read_text())
        for field, value in (("reused_print_from", "samples/unknown.hwp"), ("receipt_sha256", "d" * 64)):
            with self.subTest(field=field):
                before = self.case[field]
                self.case[field] = value
                self.save()
                with self.assertRaisesRegex(ValueError, "Unverified reused Print"):
                    read_measurements(self.corpus, self.inventory)
                self.case[field] = before

    def test_partial_and_failed_observations_are_published_without_measurement_credit(self):
        row = {name: self.case[name] for name in ("source", "source_blob", "source_sha256",
                                                  "pdf_sha256", "receipt_sha256", "engine_sha")}
        native = dict(outcome="page_count_mismatch", rendered_pages=3, scores=[9800, 9900], manifest_sha256="a"*64)
        wasm = dict(outcome="canvas_metric_invalid_style", rendered_pages=None, scores=[], manifest_sha256="b"*64)
        row.update(pdf_pages=2, compat="2022", native=native, wasm=wasm,
                   evidence={name: "c"*64 for name in ("native_sha256", "wasm_sha256", "javascript_sha256")})
        packet = {"inventory_revision": self.inventory["source_revision"], "cases": [], "observations": [row]}
        write_json(self.corpus / "cloud-print-measurements.json", packet)
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        html = (out / "cloud-print.html").read_text()
        for marker in ("Incomplete comparisons", "Extra rendered page 3", "Canvas metrics: InvalidStyle", "1–2"):
            self.assertIn(marker, html)
        accepted = read_measurements(self.corpus, self.inventory)
        self.assertEqual(accepted["cases"], [])
        native["scores"] = [9900]
        write_json(self.corpus / "cloud-print-measurements.json", packet)
        with self.assertRaisesRegex(ValueError, "comparison scope disagree"):
            read_measurements(self.corpus, self.inventory)

    def test_sparse_page_count_observation_displays_only_the_measured_page(self):
        row = {name: self.case[name] for name in ("source", "source_blob", "source_sha256",
                                                  "pdf_sha256", "receipt_sha256", "engine_sha")}
        sample = dict(outcome="page_count_mismatch", rendered_pages=161, scores=[9987],
                      compared_pages=[1], manifest_sha256="a"*64)
        row.update(pdf_pages=162, compat="2022", native=sample, wasm=dict(sample, scores=[9991]),
                   evidence={name: "c"*64 for name in ("native_sha256", "wasm_sha256", "javascript_sha256")})
        packet = {"inventory_revision": self.inventory["source_revision"], "cases": [], "observations": [row]}
        write_json(self.corpus / "cloud-print-measurements.json", packet)
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        html = (out / "cloud-print.html").read_text()
        for marker in ("Sampled page scores", "99.87%", "99.91%", "1 fewer rendered page"):
            self.assertIn(marker, html)
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [])
        for pages in ([0], [162], [1, 1]):
            sample["compared_pages"] = pages
            write_json(self.corpus / "cloud-print-measurements.json", packet)
            with self.subTest(pages=pages), self.assertRaisesRegex(ValueError, "comparison scope disagree"):
                read_measurements(self.corpus, self.inventory)

    def test_canvas_decode_failure_keeps_native_page_scores_out_of_paired_coverage(self):
        row = {name: self.case[name] for name in ("source", "source_blob", "source_sha256",
                                                  "pdf_sha256", "receipt_sha256", "engine_sha")}
        row.update(pdf_pages=2, compat="2022",
                   native=dict(outcome="complete", rendered_pages=2, scores=[502, 505], manifest_sha256="a" * 64),
                   wasm=dict(outcome="canvas_image_decode_failed", rendered_pages=None, scores=[], manifest_sha256="b" * 64),
                   evidence={name: "c" * 64 for name in ("native_sha256", "wasm_sha256", "javascript_sha256")})
        packet = {"inventory_revision": self.inventory["source_revision"], "cases": [], "observations": [row]}
        write_json(self.corpus / "cloud-print-measurements.json", packet)
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        html = (out / "cloud-print.html").read_text()
        for marker in ("Canvas image decoding failed", "Available page scores", "5.02%", "5.05%"):
            self.assertIn(marker, html)
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [])

    def test_publishes_frozen_fixture_with_pinned_archived_print_evidence(self):
        source = "mydocs/pr/assets/first-party/control.hwpx"
        intake = self.corpus / "print-acquisition.tsv"
        intake.write_text(intake.read_text().replace(self.source, source))
        self.case["source"] = source
        self.case["print"] = {**self.case["print"], "engine": "2024", "hancom_version": "13.0.0.3901",
                              "mode": "frame_print_to_pdf_ex_one_up"}
        self.case["receipt_origin"] = {"revision": "a" * 40, "path": "mydocs/pr/assets/first-party/Print record.json"}
        self.save()
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        self.assertIn(f'/blob/{"a" * 40}/mydocs/pr/assets/first-party/Print%20record.json',
                      (out / "cloud-print.html").read_text())
        self.case["receipt_origin"]["path"] = "mydocs/../../private.json"
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)

    def test_unrecorded_mode_requires_an_exact_registered_archive(self):
        revision = self.inventory["source_revision"]
        note = "mydocs/pr/archived-geometry.md"
        registered = dict(id="archive-one", input=self.source, source_sha256=self.case["source_sha256"],
                          pdf_sha256=self.case["pdf_sha256"], pages=1, compat="2022", hancom="2020",
                          hancom_version="11.0.0.9172", input_preprocess="none", print_mode="not recorded",
                          reference_archive="archived-desktop-job-table-v1", reference_revision=revision,
                          reference_evidence=note, reference_evidence_sha256=self.case["receipt_sha256"])
        write_json(self.corpus / "receipt-cohort.json", dict(corpus_sha=revision, documents=[]))
        write_json(self.corpus / "track-additions.json", dict(corpus_sha=revision, registry="registry.json",
                                                            documents=[registered]))
        self.case["print"]["mode"] = "not recorded"
        self.case["receipt_origin"] = dict(revision=revision, path=note)
        self.save()
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])
        for target, field, value in ((self.case, "pdf_sha256", "8"*64),
                                     (self.case["receipt_origin"], "path", "mydocs/pr/other.md"),
                                     (self.case["print"], "mode", "hancom2020_pdf_driver_one_up"),
                                     (self.case["measurement"], "compat", "2024")):
            old = target[field]
            target[field] = value
            self.save()
            with self.subTest(field=field), self.assertRaises(ValueError):
                read_measurements(self.corpus, self.inventory)
            target[field] = old
        self.case["print"].update(mode="one-up", method="not recorded")
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)
        registered.update(print_mode="one-up", print_method="not recorded")
        write_json(self.corpus / "track-additions.json", dict(corpus_sha=revision, registry="registry.json",
                                                            documents=[registered]))
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])
        self.case["print"].update(hancom_version="12.0.0.4605", mode="frame_print_to_pdf_ex_one_up")
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)
        registered.update(hancom_version="12.0.0.4605", print_mode="frame_print_to_pdf_ex_one_up")
        write_json(self.corpus / "track-additions.json", dict(corpus_sha=revision, registry="registry.json",
                                                            documents=[registered]))
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])

    def test_print_note_in_pdf_directory_requires_registration(self):
        revision = self.inventory["source_revision"]
        note = "pdf/verification/print-provenance.md"
        self.case["receipt_origin"] = {"revision": revision, "path": note}
        write_json(self.corpus / "receipt-cohort.json", dict(corpus_sha=revision, documents=[]))
        additions = self.corpus / "track-additions.json"
        write_json(additions, dict(corpus_sha=revision, registry="registry.json", documents=[]))
        self.save()
        with self.assertRaisesRegex(ValueError, "Unverified independent Print conditions"):
            read_measurements(self.corpus, self.inventory)
        print_conditions = self.case["print"]
        registered = dict(id="archive-note", input=self.source, source_sha256=self.case["source_sha256"],
                          pdf_sha256=self.case["pdf_sha256"], pages=1, compat="2022", hancom="2020",
                          hancom_version=print_conditions["hancom_version"], input_preprocess="none",
                          print_mode=print_conditions["mode"], reference_archive="archived-desktop-job-table-v1",
                          reference_revision=revision, reference_evidence=note,
                          reference_evidence_sha256=self.case["receipt_sha256"])
        write_json(additions, dict(corpus_sha=revision, registry="registry.json", documents=[registered]))
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])

    def test_archived_hwpx_job_requires_matching_registered_json_record(self):
        revision = self.inventory["source_revision"]
        note = min(SIDECARS)
        self.case["receipt_origin"] = {"revision": revision, "path": note}
        print_conditions = self.case["print"]
        registered = dict(id="archive-job", input=self.source, source_sha256=self.case["source_sha256"],
                          pdf_sha256=self.case["pdf_sha256"], pages=1, compat="2022", hancom="2020",
                          hancom_version=print_conditions["hancom_version"], input_preprocess="none",
                          print_mode=print_conditions["mode"], reference_archive=ARCHIVE_KIND,
                          reference_revision=revision, reference_evidence=note,
                          reference_evidence_sha256=self.case["receipt_sha256"])
        write_json(self.corpus / "receipt-cohort.json", dict(corpus_sha=revision, documents=[]))
        additions = self.corpus / "track-additions.json"
        packet = dict(corpus_sha=revision, registry="registry.json", documents=[registered])
        write_json(additions, packet)
        self.save()
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])
        for field, value in (("pdf_sha256", "a" * 64), ("reference_archive", "archived-desktop-job-table-v1")):
            with self.subTest(field=field):
                write_json(additions, dict(packet, documents=[dict(registered, **{field: value})]))
                with self.assertRaisesRegex(ValueError, "Unverified independent Print conditions"):
                    read_measurements(self.corpus, self.inventory)
        self.case["receipt_origin"]["path"] = CELL_PICTURE
        self.save()
        with self.assertRaisesRegex(ValueError, "Unverified independent Print conditions"):
            read_measurements(self.corpus, self.inventory)
        write_json(additions, dict(packet, documents=[dict(registered, reference_evidence=CELL_PICTURE)]))
        self.assertEqual(read_measurements(self.corpus, self.inventory)["cases"], [self.case])

    def test_title_edits_use_their_own_unprocessed_print_jobs(self):
        def companion(_):
            return ("독립 PDF는 정확히 그 저장 바이트를 한컴 2024 `PrintMethod=0`, "
                    "`frame_print_to_pdf_ex_one_up`으로 인쇄했다.").encode()

        hashed = []
        receipts = []
        for number, stem in enumerate(TITLE_EDIT_STEMS, 1):
            source = f"tests/fixtures/pr8144/{stem}.hwpx"
            pdf = f"pdf/title_page_start/maintainer/{stem}-2024.pdf"
            input_sha, pdf_sha = str(number) * 64, str(number + 3) * 64
            hashed.extend((dict(path=source, sha256=input_sha, bytes=30), dict(path=pdf, sha256=pdf_sha, bytes=42)))
            driver = dict(job_id=f"0000000{number}-abcd-abcd-abcd-0123456789ab", status="success", target="pdf",
                          input_preprocess="none", output_filename=PurePosixPath(pdf).name, sha256=pdf_sha, size=42)
            receipts.append(dict(path=pdf, sha256=pdf_sha, job=driver))
        evidence = dict(validation_files=hashed, hancom_outputs=receipts)
        rows = list(records(TITLE_EDITS, evidence, companion))
        self.assertEqual([row[:4] for row in rows], [(hashed[i]["path"], hashed[i + 1]["path"],
                                                    hashed[i]["sha256"], hashed[i + 1]["sha256"])
                                                   for i in range(0, len(hashed), 2)])
        driver = receipts[0]["job"]
        driver["input_preprocess"] = "scripts_disabled"
        with self.assertRaisesRegex(ValueError, "differs from the saved PDF"):
            list(records(TITLE_EDITS, evidence, companion))
        driver["input_preprocess"] = "none"
        driver["output_filename"] = receipts[1]["job"]["output_filename"]
        with self.assertRaisesRegex(ValueError, "differs from the saved PDF"):
            list(records(TITLE_EDITS, evidence, companion))

    def test_alpha_oracle_rejects_sibling_pdf_and_changed_input_claim(self):
        note = ("넓은/좁은 입력을 내용 변경 없이 한컴 Office 2020 11.0.0.9136의 "
                "Print(method 0, `hancom2020_pdf_driver_one_up`)로 출력했다.")
        oracle = ("Independent Hancom Office2020 Print, method0, driveroneup; "
                  "PDF frames and explicit Mask sizes extracted from original PDF objects; no source/layout edits")
        cases = [dict(input=source, pdf=pdf, input_sha256="1" * 64, pdf_sha256="2" * 64)
                 for source, pdf in ALPHA_INPUTS.items()]
        report = dict(oracle=oracle, cases=cases)
        self.assertEqual([row[:5] for row in records(ALPHA_ORACLE, report, lambda _: note.encode())],
                         [(row["input"], row["pdf"], "1" * 64, "2" * 64, None) for row in cases])
        with self.assertRaisesRegex(ValueError, "Print conditions differ"):
            list(records(ALPHA_ORACLE, dict(report, oracle=oracle.replace("no source/layout edits", "edited")),
                         lambda _: note.encode()))
        cases[0]["pdf"] = cases[1]["pdf"]
        with self.assertRaisesRegex(ValueError, "different fixture"):
            list(records(ALPHA_ORACLE, report, lambda _: note.encode()))

    def test_topology_records_keep_distinct_prints_for_identical_inputs(self):
        parent = PurePosixPath(TOPOLOGY_PRINTS).parent
        shared = "1" * 64
        generated = [dict(input=f"edited/{name}.hwpx", sha256=shared, reproducedSha256=shared, identical=True)
                     for name in ("into", "split")]
        prints = [dict(printedInput=str(parent / f"edited/{name}.hwpx"), printedInputSha256=shared,
                       pdf=str(parent / f"print/{name}.pdf"), sha256=digit * 64, pageCount=1, bytes=42,
                       source="automated Hancom Print", engine="2020", hancomVersion="11.0.0.9136",
                       printMethod=0, outputMode="hancom2020_pdf_driver_one_up")
                  for name, digit in (("into", "2"), ("split", "3"))]
        report = dict(generatedInputs=generated, independentPrints=prints)
        actual = [(source, pdf, pdf_hash, job) for source, pdf, _, pdf_hash, job, _ in records(TOPOLOGY_PRINTS, report)]
        self.assertEqual(actual, [(row["printedInput"], row["pdf"], row["sha256"], None) for row in prints])
        prints[1]["printedInputSha256"] = "4" * 64
        with self.assertRaisesRegex(ValueError, "exact generated input"):
            list(records(TOPOLOGY_PRINTS, report))

    def test_cell_picture_print_requires_unprocessed_pair_on_page_one(self):
        note = ("입력과 PDF는 같은 바이트의 쌍이다. 기준 PDF는 MCP engine 2020, Hancom 11.0.0.9136의 Print 출력이다. "
                "`pdf_print_method=0`, `hancom2020_pdf_driver_one_up`, 입력 전처리 없음으로 출력한 전체 1쪽이다.")
        row = dict(key="no-paper", input="tests/fixtures/pr8061_cell_picture_layer/no-paper.hwpx",
                   pdf="pdf/pr8061_review/no-paper-2020.pdf", input_sha256="3" * 64, pdf_sha256="4" * 64, page=1)
        report = dict(records=[row], expectation_source="Independent Hancom Print PDF image CTM, not RHWP layout or golden raster")
        record, = records(CELL_PICTURE, report, lambda _: note.encode())
        self.assertEqual(record[:5], (row["input"], row["pdf"], "3" * 64, "4" * 64, None))
        self.assertEqual(record[5]["input_preprocess"], "none")
        row["page"] = 2
        with self.assertRaisesRegex(ValueError, "different fixture"):
            list(records(CELL_PICTURE, report, lambda _: note.encode()))

    def test_palette_uses_the_2020_receipt_for_the_2022_layout(self):
        row = dict(input=self.source, input_sha256="3" * 64, pages=1)
        report = {"conversions": [dict(row, pdf=f"pdf/control-{engine}.pdf", pdf_sha256=sha * 64,
                                       job_id=engine, print_execution={"engine": engine})
                                  for engine, sha in (("2020", "a"), ("2024", "b"))]}
        found = list(records(PALETTE, report))
        self.assertEqual(found, [(self.source, "pdf/control-2020.pdf", "3" * 64, "a" * 64, "2020",
                                  {"engine": "2020", "pdf_page_count": 1})])

    def test_legal_archive_binds_only_the_six_page_2020_receipt(self):
        receipt = dict(engine="2020", pdf_page_count=6, job_id="law")
        row = dict(key="issue7905", input=LEGAL_INPUT, input_sha256="3" * 64, pdf="pdf/law.pdf",
                   pdf_sha256="a" * 64, pages=6, bytes=1900, receipt=receipt)
        references = [row, dict(row, key="other"), dict(row, pages=5), dict(row, input=self.source),
                      dict(row, receipt=dict(receipt, engine="2024"))]
        self.assertEqual(list(records(LEGAL, {"references": references})),
                         [(LEGAL_INPUT, "pdf/law.pdf", "3" * 64, "a" * 64, "law", dict(receipt, bytes=1900))])

    def test_raster_archive_requires_a_digest_binding_and_matching_job(self):
        import json

        original = {"path": "samples/issue8160/example.hwpx", "sha256": "a" * 64}
        files = [original]
        bindings = []
        for year, sha, mode in (("2024", "c", "frame_print_to_pdf_ex_one_up"),
                                ("2020", "b", "hancom2020_pdf_driver_one_up")):
            files.append(dict(path=f"pdf/issue8160/example-{year}.pdf", sha256=sha * 64, bytes=1700,
                              mcp=dict(job_id=year, status="succeeded", engine=year,
                                       result=dict(input_format="hwpx", format="pdf", bytes=1700, pdf_output_mode=mode))))
            bindings.append(dict(input_sha256=original["sha256"], pdf_sha256=sha * 64, job_id=year,
                                 engine=year, print_mode=mode))
        evidence = dict(files=files)
        companions = {"print-raster-transfer-contract.json": dict(independent_specimens=bindings),
                      "print-raster-frame-contract.json": dict(independent_comparisons=[]),
                      "wmf-gdi-text-contract.json": dict(independent_source_sha256="x", independent_pdf_sha256="y",
                                                       mcp_job_id="unused", engine="2020", pdf_output_mode="unused")}
        def read(path):
            return json.dumps(companions[PurePosixPath(path).name]).encode()

        self.assertEqual([row[1] for row in raster_records(evidence, read)], ["pdf/issue8160/example-2020.pdf"])
        bindings[-1]["job_id"] = "wrong job"
        with self.assertRaisesRegex(ValueError, "does not match its source binding"):
            list(raster_records(evidence, read))

    def test_textbox_reuse_checks_origin_and_print_conditions(self):
        import json

        pdf = "pdf/box.pdf"
        original = dict(input=self.source, pdf=pdf, input_sha256=digest(b"source"), pdf_sha256=digest(b"pdf"),
                        job_id="textbox", status="succeeded", terminal=True, engine="2024", hancom_version="13.0.0.3901",
                        pdf_print_method=0, pdf_output_mode="frame_print_to_pdf_ex_one_up")
        alias = dict(original, input="samples/copy.hwpx", pdf="pdf/copy.pdf", reused_input=self.source, reused_pdf=pdf,
                     reused_independent_print=True, same_input_sha256_verified=True)
        files = {TEXTBOX_ORIGINAL: json.dumps([original]).encode(), self.source: b"source", pdf: b"pdf"}
        read = lambda revision, filename: files[filename]
        verify_textbox_reuse(alias, "1" * 40, read)
        for change in (dict(job_id="unrelated"), dict(pdf_print_method=1), dict(same_input_sha256_verified=False)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Archived textbox alias"):
                verify_textbox_reuse(dict(alias, **change), "1" * 40, read)
        files[self.source] = b"different source"
        with self.assertRaisesRegex(ValueError, "asset_hash_mismatch"):
            verify_textbox_reuse(alias, "1" * 40, read)

    def test_archived_print_rejects_boolean_declared_method(self):
        import json

        source, pdf = self.source, "pdf/box.pdf"
        original = dict(input=source, pdf=pdf, input_sha256=digest(b"source"), pdf_sha256=digest(b"pdf"),
                        job_id="01234567-0123-4567-abcd-0123456789ab", status="succeeded", terminal=True,
                        engine="2024", hancom_version="13.0.0.3901", pdf_print_method=0,
                        pdf_output_mode="frame_print_to_pdf_ex_one_up")
        raw = json.dumps([original]).encode()
        document = dict(input=source, pdf=pdf, source_sha256=original["input_sha256"],
                        pdf_sha256=original["pdf_sha256"], job_id=original["job_id"],
                        reference_evidence=TEXTBOX_ORIGINAL, reference_evidence_sha256=digest(raw),
                        reference_revision="1" * 40, input_preprocess="none", hancom="2024",
                        hancom_version=original["hancom_version"], print_mode=original["pdf_output_mode"],
                        print_method=False, compat="2024")
        with self.assertRaisesRegex(ValueError, "driver or layout conditions differ"):
            verify_archived_hwpx_job(document, raw, lambda revision, path: b"")

    def test_overview_counts_only_disjoint_paths_from_matching_engine_and_inventory(self):
        self.save()
        packet = read_measurements(self.corpus, self.inventory)
        record = {"engine_sha": self.case["engine_sha"], "protocol": PROTOCOL, "docs": [],
                  "corpus_sha": self.inventory["source_revision"]}
        packet["cases"].append({**self.case, "pdf_sha256": "8" * 64})
        self.assertEqual(additional_cloud_coverage(record, packet),
                         {"separate_cloud_print_paired_docs": 1, "separate_cloud_print_paired_pages": 1})
        for change in ({"engine_sha": "7" * 40}, {"corpus_sha": "8" * 40}, {"protocol": "other"},
                       {"docs": [{"path_sha256": digest(self.source.encode())}]}):
            self.assertEqual(additional_cloud_coverage({**record, **change}, packet), {})

    def test_archived_hancom_2022_keeps_the_recorded_service_profile(self):
        source = "tests/fixtures/table/example.hwp"
        intake = self.corpus / "print-acquisition.tsv"
        intake.write_text(intake.read_text().replace(self.source, source))
        self.case["source"] = source
        self.case["print"].update(hancom_version="12.0.0.4605", mode="frame_print_to_pdf_ex_one_up")
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)
        self.case["receipt_origin"] = {"revision": self.inventory["source_revision"],
                                      "path": "tests/fixtures/table/hancom-evidence.json"}
        self.save()
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        self.assertIn("Hancom 12.0.0.4605 · service profile 2020", (out / "cloud-print.html").read_text())
        self.case["receipt_origin"]["path"] = "tests/fixtures/other/hancom-evidence.json"
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)

    def test_manual_hancom_2022_keeps_its_product_and_unrecorded_mode(self):
        source = min(MANUAL_MULTILINE_INPUTS)
        revision = self.inventory["source_revision"]
        intake = self.corpus / "print-acquisition.tsv"
        intake.write_text(intake.read_text().replace(self.source, source))
        self.case["source"] = source
        self.case["print"].update(engine="2022", hancom_version="12.0.0.4605", method="not recorded",
                                  mode="not recorded", input_preprocess="not recorded")
        self.save()
        with self.assertRaises(ValueError):
            read_measurements(self.corpus, self.inventory)
        note = MANUAL_MULTILINE_PRINT
        self.case["receipt_origin"] = dict(revision=revision, path=note)
        evidence = {key: "8" * 64 for key in ("build_sha256", "native_sha256", "wasm_sha256",
                                              "javascript_sha256", "environment_sha256")}
        self.case["evidence"] = dict(evidence, tsv_sha256=dict.fromkeys(("native", "wasm"), "9" * 64),
                                     manifest_sha256=dict.fromkeys(("native", "wasm"), "a" * 64))
        registered = dict(id="manual-form-2022", input=source, source_sha256=self.case["source_sha256"],
                          pdf_sha256=self.case["pdf_sha256"], pages=1, compat="2022", hancom="2022",
                          hancom_version="12.0.0.4605", input_preprocess="not recorded", print_mode="not recorded",
                          print_method="not recorded", reference_archive="archived-desktop-job-table-v1",
                          reference_revision=revision, reference_evidence=note,
                          reference_evidence_sha256=self.case["receipt_sha256"])
        write_json(self.corpus / "receipt-cohort.json", dict(corpus_sha=revision, documents=[]))
        write_json(self.corpus / "track-additions.json", dict(corpus_sha=revision, registry="registry.json",
                                                            documents=[registered]))
        self.save()
        out = self.corpus / "out"
        build(self.corpus, out, self.inventory)
        html = (out / "cloud-print.html").read_text()
        self.assertIn("Hancom 12.0.0.4605 · manual Print · mode not recorded", html)
        self.assertNotIn("service profile 2022", html)

    def test_revision_counts_each_proven_path_once_across_environments(self):
        engine, inventory = self.case["engine_sha"], self.inventory["source_revision"]
        build_hash = "a" * 64
        qualified = {**self.case, "evidence": {"build_sha256": build_hash},
                     "source": "samples/disjoint.hwpx", "print": {"pages": 3}}
        archive = [{"engine_sha": engine, "corpus_sha": inventory, "protocol": PROTOCOL,
                    "all_worker_environments_paired_docs": 1}]
        paired = defaultdict(lambda: defaultdict(set))
        selected = paired[engine, inventory, PROTOCOL]
        selected[digest(self.source.encode())].add((self.case["source_sha256"], 1))
        packet = {"inventory_revision": inventory, "cases": [qualified, {**qualified, "source": self.source,
                                                                          "print": {"pages": 1}},
                                                               {**self.case, "source": "samples/legacy.hwpx"}]}
        add_revision_coverage(archive, paired, packet, inventory)
        self.assertEqual(archive[0]["unique_paired_docs"], 2)
        self.assertEqual(archive[0]["unique_paired_pages"], 4)
        self.assertEqual(archive[0]["all_worker_environments_paired_docs"], 1)
