"""Publish approved numeric measurements from the Cloud Print intake."""

import csv
from html import escape
from pathlib import PurePosixPath
import re
from urllib.parse import quote

from archived_hwpx_job import ARCHIVE_KIND, REPORTS
import archived_coanchored_hwp
import archived_form_title_hwp
import archived_next10_hwp
import archived_reviewed_image_original_prints
import archived_no_lineseg_hwp
import archived_integration_prints
import archived_worklife_original_print
import reviewed_print_aliases
import archived_equation_saved_prints
import archived_font_and_layout_controls
import archived_october05_prints
import archived_october08_prints
import archived_october19_prints
import archived_issue7620_cellbreak_prints
import archived_pr7704_reflow_prints
import archived_preservation_control_prints
import archived_regression_2024_prints
import archived_leading_tracking_print
import archived_independent_layout_diagnostics
import archived_equation_exam_original_prints
import archived_november_authored_table_prints
import archived_november_page_layout_prints
import archived_october_method0_originals
import archived_origin_marker_print
import archived_rowbreak_desktop_print
import archived_pr7468_original_prints
import archived_issue7445_picture_original_prints
import archived_8136_7593_original_prints
import archived_8153_8438_7445_original_prints
import archived_7653_7655_6551_original_prints
import archived_5734_6776_original_prints
import archived_7618_7998_original_prints
import archived_7619_square_original_prints
import archived_9081_microsoft_original_prints
import archived_8976_9064_9065_desktop_prints
import archived_7611_masked_vpos_print
import archived_7727_edited_save_print
import archived_8658_9201_original_prints
import archived_9167_footnote_prints
import archived_8165_rebase_original_prints
import archived_8642_report838_original
import archived_3307_outline_original
import archived_7617_boundary_hwpx
import archived_hml_exambank_saved_prints
import archived_7642_border_pattern_independent_prints
import archived_6029_icao_original_print
import archived_8364_caption_original_prints
import archived_7344_reviewed_original_prints
import archived_8955_line_break_original_prints
import archived_7216_7232_9060_original_prints
import archived_7218_7234_8282_original_prints
import archived_task2097_original_print
import archived_december_terminal_prints
import archived_issue10041_original_prints
import archived_pr9071_margin_prints
import archived_task1749_prints
import archived_legacy_chart_prints
import archived_semanticist_20261015
import archived_next10_edited_hwp
import archived_number_shapes_hwp
import archived_7642_shapes
import archived_page_border_hwp
import archived_picture_controls
import archived_scattered_table_hwp
import archived_topology_hwp
from archived_job_tables import (
    COLOR_PRINT_REPORT, ISSUE665_PRINT, LEGACY_HWP3_PRINT, ORIGINAL_PAPER_PRINT, SAVED_INPUT_REPORTS,
    SAEMANGEUM_PRINT_INPUT, SAEMANGEUM_PRINT_PR, SAEMANGEUM_PRINT_REPORT,
    inert_hwp5_report, issue665_print_case,
    adapter_print_report, attested_desktop_print_report, bitmap_palette_print_report, caption_ladder_print_report, caret_axis_print_report,
    control_7600_print_report, form_defaults_print_report, giant_cell_print_report, HATCH_REVIEW_MODE, hatch_review_print_report,
    line_seg_marker_print_report, newsletter_image_print_report,
    manual_form_print_report, manual_hwp3_print_report,
    manual_multiline_print_report, nested_boundary_print_report, nested_source_print_report,
    numbering_print_report, original_italic_print_report, page_and_table_print_report,
    partial_table_print_report, paste_print_report, point_supplier_print_report, reflowed_cell_print_report, residual_2024_hwpx_print_report,
    spacing_ladder_print_report, successor_spacing_print_report,
    SAMPLE16_ALIAS_POLICY, sample16_print_alias, sample16_print_report, square_wrap_print_report,
    title_page_print_report, transform_print_report, wrapping_print_report,
)
from archived_split_print import split_print_preprocess
from cohort_site import page
from core import BACKENDS, HASH, PROTOCOL, SHA, digest, exact, integer, match, read_json, write_json
from corpus_inventory import ROOTS
from diagnostic_print_contract import RASTER_INPUTS, WMF_INPUTS
from indexed_print import BUILD, DRIVER_2024, MODES, relative
from pdf_export_provenance import pdf_export_origin
from preview_presentation import table
from recovered_print_tables import MICROSOFT_ONE_UP, TITLE_DESKTOP


SAVED_BYTE_REPORTS = {COLOR_PRINT_REPORT, LEGACY_HWP3_PRINT, *SAVED_INPUT_REPORTS}


CANVAS_FAILURES = {
    "canvas_metric_invalid_style": "Canvas metrics: InvalidStyle",
    "canvas_image_decode_failed": "Canvas image decoding failed",
}
REVIEWED_ALIAS_ARCHIVES = {"reviewed-desktop-download-v1", "reviewed-desktop-saved-table-v1"}


def frozen_source(case, sources):
    source = relative(case["source"], {".hwp", ".hwpx"}, ROOTS)
    lookup = sources.get(source)
    if (not lookup or lookup["state"].startswith("new_") or lookup["git_blob"] != match(SHA, case["source_blob"])
            or lookup["source_sha256"] != match(HASH, case["source_sha256"])):
        raise ValueError("Cloud Print source does not match the frozen inventory")
    return source


def read_observations(rows, sources):
    if type(rows) is not list:
        raise ValueError("Expected a list of incomplete Cloud Print observations")
    seen = set()
    for row in rows:
        exact(row, "source source_blob source_sha256 pdf_sha256 receipt_sha256 engine_sha pdf_pages compat evidence native wasm")
        source = frozen_source(row, sources)
        key = (source, match(SHA, row["engine_sha"]), match(HASH, row["pdf_sha256"]))
        if key in seen:
            raise ValueError("Duplicate Cloud Print observation")
        seen.add(key)
        match(HASH, row["receipt_sha256"])
        pages = integer(row["pdf_pages"], 100000)
        if not pages or row["compat"] not in ("2022", "2024"):
            raise ValueError("Invalid Print observation conditions")
        evidence = exact(row["evidence"], "native_sha256 wasm_sha256 javascript_sha256")
        for value in evidence.values():
            match(HASH, value)
        outcomes = set()
        for backend in BACKENDS:
            result = row[backend]
            sampled = isinstance(result, dict) and "compared_pages" in result
            fields = "outcome rendered_pages scores manifest_sha256"
            exact(result, fields + (" compared_pages" if sampled else ""))
            match(HASH, result["manifest_sha256"])
            outcome = result["outcome"]
            if outcome not in ("complete", "page_count_mismatch") and outcome not in CANVAS_FAILURES:
                raise ValueError("Unknown Print observation outcome")
            outcomes.add(outcome)
            scores = result["scores"]
            if type(scores) is not list:
                raise ValueError("Expected ordinal comparison scores")
            if outcome in CANVAS_FAILURES:
                if backend != "wasm" or result["rendered_pages"] is not None or scores or sampled:
                    raise ValueError("Invalid Canvas2D failure observation")
                continue
            rendered = integer(result["rendered_pages"], 100000)
            expected = "complete" if rendered == pages else "page_count_mismatch"
            common = min(rendered, pages)
            if sampled:
                compared = result["compared_pages"]
                valid_scope = (outcome == "page_count_mismatch" and type(compared) is list
                               and len(compared) == len(scores) and 0 < len(compared) < common
                               and all(type(p) is int and 0 < p <= common for p in compared)
                               and sorted(set(compared)) == compared)
            else:
                valid_scope = len(scores) == common
            if outcome != expected or not valid_scope:
                raise ValueError("Observed page count and comparison scope disagree")
            for score in scores:
                integer(score, 10000)
        if outcomes == {"complete"}:
            raise ValueError("A paired comparison belongs in the completed measurements")


def read_measurements(corpus, inventory):
    packet = read_json(corpus / "cloud-print-measurements.json")
    optional = " observations" if isinstance(packet, dict) and "observations" in packet else ""
    exact(packet, "inventory_revision cases" + optional)
    if match(SHA, packet["inventory_revision"]) != inventory["source_revision"]:
        raise ValueError("Cloud Print measurements refer to a different inventory")
    with (corpus / "print-acquisition.tsv").open(encoding="utf-8", newline="") as stream:
        sources = {row["path"]: row for row in csv.DictReader(stream, delimiter="\t")}
    if type(packet["cases"]) is not list:
        raise ValueError("Expected a list of Cloud Print measurements")

    identities = set()
    archived_prints = None
    tracked = None
    for case in packet["cases"]:
        fields = "source source_blob source_sha256 pdf_sha256 receipt_sha256 print engine_sha measurement"
        optional = "".join(f" {field}" for field in ("evidence", "receipt_origin", "reused_print_from") if field in case)
        exact(case, fields + optional)
        source = frozen_source(case, sources)
        if pdf_export_origin(digest(source.encode()), case["source_sha256"], case["pdf_sha256"]):
            raise ValueError("PDF Save As export cannot be published as Cloud Print")
        key = (source, match(HASH, case["pdf_sha256"]), match(SHA, case["engine_sha"]))
        if key in identities:
            raise ValueError("Duplicate Cloud Print measurement")
        identities.add(key)
        match(HASH, case["receipt_sha256"])
        archived_fixture = False
        receipt_path = ""
        reuse = relative(case["reused_print_from"], {".hwp", ".hwpx"}, ROOTS) if "reused_print_from" in case else None
        reviewed_alias = reviewed_print_aliases.matches(source, reuse, case["source_sha256"], case["pdf_sha256"])
        archive_source = reuse if reviewed_alias else source
        if "receipt_origin" in case:
            origin = exact(case["receipt_origin"], "revision path")
            match(SHA, origin["revision"])
            receipt_path = relative(origin["path"], {".json", ".md"}, ("mydocs", "tools/oracle_public", "tests/fixtures", "samples", "pdf"))
            if (reuse is None and receipt_path.startswith(("samples/", "pdf/"))
                    and not (receipt_path.endswith(".md") or receipt_path in REPORTS
                             or archived_issue7620_cellbreak_prints.matches(receipt_path, source))):
                raise ValueError("Print reports in samples or PDF directories must use a registered Markdown archive")
            if receipt_path.startswith("tests/fixtures/") and receipt_path.endswith(".json"):
                frozen_revision = origin["revision"] == packet["inventory_revision"]
                archived_fixture = frozen_revision and PurePosixPath(receipt_path) == PurePosixPath(source).with_name("hancom-evidence.json")
                paper = receipt_path == ORIGINAL_PAPER_PRINT and inert_hwp5_report(receipt_path, source)
                if not frozen_revision or (not archived_fixture and not paper and receipt_path not in REPORTS):
                    raise ValueError("Fixture receipt must be pinned beside its frozen source")
        printed = exact(case["print"], "engine hancom_version mode method input_preprocess pages")
        measurement = exact(case["measurement"], "protocol compat native wasm")
        engine = match(re.compile(r"2020|2022|2024"), printed["engine"])
        attested_desktop = attested_desktop_print_report(receipt_path, source)
        integration_print = archived_integration_prints.matches(receipt_path, source)
        task1749_print = archived_task1749_prints.matches(receipt_path, source)
        layout_archive = next((archive for archive in (archived_reviewed_image_original_prints,
                                                     archived_october05_prints, archived_october08_prints,
                                                     archived_october19_prints, archived_pr9071_margin_prints,
                                                     archived_issue7620_cellbreak_prints, archived_font_and_layout_controls,
                                                     archived_pr7704_reflow_prints, archived_equation_saved_prints,
                                                     archived_worklife_original_print,
                                                     archived_preservation_control_prints, archived_regression_2024_prints,
                                                     archived_leading_tracking_print, archived_independent_layout_diagnostics,
                                                     archived_equation_exam_original_prints,
                                                     archived_november_authored_table_prints,
                                                     archived_november_page_layout_prints,
                                                     archived_october_method0_originals,
                                                     archived_origin_marker_print,
                                                     archived_8136_7593_original_prints,
                                                     archived_8153_8438_7445_original_prints,
                                                     archived_7653_7655_6551_original_prints,
                                                     archived_5734_6776_original_prints,
                                                     archived_7618_7998_original_prints,
                                                     archived_7619_square_original_prints,
                                                     archived_9081_microsoft_original_prints,
                                                     archived_8976_9064_9065_desktop_prints,
                                                     archived_7611_masked_vpos_print,
                                                     archived_7727_edited_save_print,
                                                     archived_8658_9201_original_prints,
                                                     archived_9167_footnote_prints,
                                                     archived_8165_rebase_original_prints,
                                                     archived_8642_report838_original,
                                                     archived_3307_outline_original,
                                                     archived_7617_boundary_hwpx,
                                                     archived_hml_exambank_saved_prints,
                                                     archived_7642_border_pattern_independent_prints,
                                                     archived_6029_icao_original_print,
                                                     archived_8364_caption_original_prints,
                                                     archived_7344_reviewed_original_prints,
                                                     archived_8955_line_break_original_prints,
                                                     archived_7216_7232_9060_original_prints,
                                                     archived_7218_7234_8282_original_prints,
                                                     archived_issue7445_picture_original_prints,
                                                     archived_pr7468_original_prints,
                                                     archived_rowbreak_desktop_print,
                                                     archived_task2097_original_print,
                                                     archived_december_terminal_prints,
                                                     archived_issue10041_original_prints)
                             if archive.matches(receipt_path, archive_source)), None)
        number_shapes = engine == "2022" and archived_number_shapes_hwp.matches(receipt_path, source)
        archived_2020 = engine == "2020" and (archived_no_lineseg_hwp.matches(receipt_path, source)
                                              or archived_semanticist_20261015.matches(receipt_path, source)
                                              or archived_legacy_chart_prints.matches(receipt_path, archive_source))
        manual_2022 = (number_shapes or manual_multiline_print_report(receipt_path, source) or reflowed_cell_print_report(receipt_path, source)
                       or (engine == "2022" and attested_desktop))
        if engine == "2022" and not manual_2022 and layout_archive is None:
            raise ValueError("Hancom 2022 requires a registered Print archive")
        major, mode = MODES.get(engine, ("12", "not recorded"))
        modes = {mode, DRIVER_2024} if engine == "2024" else {mode}
        version_pattern = BUILD
        if integration_print or task1749_print:
            required_engine, recorded_version = (archived_integration_prints.ARCHIVE[source][2:] if integration_print
                                                 else ("2020", archived_task1749_prints.UNKNOWN))
            if engine != required_engine:
                raise ValueError("Print product differs from the archived input and PDF")
            version_pattern = re.compile(re.escape(recorded_version))
        elif layout_archive is not None:
            recorded_version, recorded_mode, recorded_method = layout_archive.print_conditions(archive_source)
            required_engine = (layout_archive.print_engine(archive_source)
                               if layout_archive in (archived_8165_rebase_original_prints, archived_8642_report838_original, archived_3307_outline_original, archived_7617_boundary_hwpx, archived_hml_exambank_saved_prints, archived_7642_border_pattern_independent_prints, archived_6029_icao_original_print, archived_8364_caption_original_prints, archived_7344_reviewed_original_prints, archived_8955_line_break_original_prints, archived_7216_7232_9060_original_prints, archived_7218_7234_8282_original_prints, archived_8658_9201_original_prints, archived_7611_masked_vpos_print, archived_8976_9064_9065_desktop_prints, archived_9081_microsoft_original_prints, archived_7619_square_original_prints, archived_7618_7998_original_prints, archived_5734_6776_original_prints, archived_7653_7655_6551_original_prints, archived_8153_8438_7445_original_prints, archived_8136_7593_original_prints, archived_reviewed_image_original_prints, archived_font_and_layout_controls,
                                                     archived_equation_saved_prints,
                                                     archived_preservation_control_prints, archived_regression_2024_prints,
                                                     archived_leading_tracking_print, archived_independent_layout_diagnostics,
                                                     archived_equation_exam_original_prints,
                                                     archived_november_authored_table_prints,
                                                     archived_november_page_layout_prints,
                                                     archived_rowbreak_desktop_print,
                                                     archived_issue10041_original_prints) else "2020")
            if (engine, printed["mode"], printed["method"], type(printed["method"])) != (
                    required_engine, recorded_mode, recorded_method, type(recorded_method)):
                raise ValueError("Print conditions differ from the original layout archive")
            version_pattern = re.compile(re.escape(recorded_version))
        elif archived_2020:
            version_pattern = re.compile(re.escape(archived_no_lineseg_hwp.UNRECORDED))
        elif number_shapes:
            version_pattern = re.compile(re.escape(archived_number_shapes_hwp.RELEASE))
        version = match(version_pattern, printed["hancom_version"])
        pages = integer(printed["pages"], 100000)
        standard = printed["mode"] in modes and (archived_2020 or version.split(".", 1)[0] == major)
        # The archived service used its 2020 profile for the installed Hancom 2022 build.
        service_profile_2022 = (engine == "2020" and version == "12.0.0.4605"
                                and printed["mode"] == "frame_print_to_pdf_ex_one_up")
        table_record = False
        method_verified = type(printed["method"]) is int and printed["method"] == 0
        saved_byte_report = ((source.endswith(".hwp") and receipt_path in SAVED_BYTE_REPORTS)
                             or nested_boundary_print_report(receipt_path, source)
                             or nested_source_print_report(receipt_path, source)
                             or square_wrap_print_report(receipt_path, source)
                             or page_and_table_print_report(receipt_path, source)
                             or caret_axis_print_report(receipt_path, source)
                             or point_supplier_print_report(receipt_path, source)
                             or partial_table_print_report(receipt_path, source)
                             or attested_desktop
                             or integration_print
                             or task1749_print
                             or layout_archive is not None
                             or caption_ladder_print_report(receipt_path, source)
                             or bitmap_palette_print_report(receipt_path, source)
                             or numbering_print_report(receipt_path, source)
                             or transform_print_report(receipt_path, source)
                             or paste_print_report(receipt_path, source)
                             or manual_form_print_report(receipt_path, source)
                             or manual_2022
                             or manual_hwp3_print_report(receipt_path, source)
                             or spacing_ladder_print_report(receipt_path, source)
                             or wrapping_print_report(receipt_path, source)
                             or (receipt_path == ISSUE665_PRINT and issue665_print_case(source) is not None))
        hatch_review = hatch_review_print_report(receipt_path, source)
        twin_print = (archived_next10_hwp.matches(receipt_path, source) or archived_form_title_hwp.matches(receipt_path, source)
                      or archived_topology_hwp.matches(receipt_path, source))
        scattered_table = archived_scattered_table_hwp.matches(receipt_path, source)
        page_border = archived_page_border_hwp.matches(receipt_path, source)
        archived_shape = archived_7642_shapes.matches(receipt_path, source)
        picture_control = archived_picture_controls.matches(receipt_path, source)
        edited_next10 = archived_next10_edited_hwp.matches(receipt_path, source)
        twin_hwp = (receipt_path, source) == (archived_coanchored_hwp.REPORT, archived_coanchored_hwp.INPUT)
        blank_scripts_report = (twin_hwp or inert_hwp5_report(receipt_path, source) or title_page_print_report(receipt_path, source)
                                or adapter_print_report(receipt_path, source)
                                or successor_spacing_print_report(receipt_path, source)
                                or giant_cell_print_report(receipt_path, source)
                                or line_seg_marker_print_report(receipt_path, source)
                                or form_defaults_print_report(receipt_path, source)
                                or newsletter_image_print_report(receipt_path, source))
        split_preprocess = split_print_preprocess(receipt_path, source)
        if layout_archive is archived_equation_saved_prints:
            split_preprocess = archived_equation_saved_prints.print_preprocess(source)
        elif layout_archive is archived_7618_7998_original_prints:
            split_preprocess = archived_7618_7998_original_prints.print_preprocess(source)
        elif layout_archive is archived_8153_8438_7445_original_prints:
            split_preprocess = archived_8153_8438_7445_original_prints.print_preprocess(source)
        elif layout_archive in (archived_hml_exambank_saved_prints, archived_7642_border_pattern_independent_prints, archived_6029_icao_original_print, archived_8364_caption_original_prints, archived_7344_reviewed_original_prints, archived_8955_line_break_original_prints, archived_7216_7232_9060_original_prints, archived_7218_7234_8282_original_prints):
            split_preprocess = layout_archive.UNRECORDED
        elif layout_archive is archived_9167_footnote_prints:
            split_preprocess = archived_9167_footnote_prints.PREPROCESS
        elif layout_archive is archived_8658_9201_original_prints:
            split_preprocess = archived_8658_9201_original_prints.preprocessing(archive_source)
        elif layout_archive is archived_7727_edited_save_print:
            split_preprocess = archived_7727_edited_save_print.PREPROCESS
        elif layout_archive in (archived_leading_tracking_print, archived_december_terminal_prints):
            split_preprocess = "none"
        desktop_table = (saved_byte_report or blank_scripts_report or twin_print or scattered_table or page_border or archived_shape or picture_control or edited_next10 or archived_2020 or split_preprocess is not None
                         or residual_2024_hwpx_print_report(receipt_path, source)
                         or sample16_print_report(receipt_path, source)
                         or original_italic_print_report(receipt_path, source)
                         or control_7600_print_report(receipt_path, source) or hatch_review)
        original_wmf = receipt_path == RASTER_INPUTS and source in WMF_INPUTS
        preprocessing = split_preprocess or ("not recorded" if saved_byte_report or hatch_review or original_wmf or twin_print or scattered_table or page_border or archived_shape or picture_control or edited_next10 or archived_2020
                                             else "scripts_disabled" if blank_scripts_report else "none")
        registered_archive = receipt_path.endswith(".md") or receipt_path in REPORTS or desktop_table
        desktop_title_print = receipt_path == TITLE_DESKTOP and printed["mode"] == MICROSOFT_ONE_UP
        if ((reuse is None or reviewed_alias) and registered_archive
                and (standard or service_profile_2022 or desktop_title_print or layout_archive is not None
                or (hatch_review and printed["mode"] == HATCH_REVIEW_MODE)
                or printed["mode"] in ("not recorded", "one-up"))):
            if archived_prints is None:
                from track_cohort import tracked_config
                archived_prints = {row["input"]: row for row in tracked_config(
                    config_path=corpus / "receipt-cohort.json")["documents"]
                    if row.get("reference_archive") in {"archived-desktop-job-table-v1", ARCHIVE_KIND}}
            record = archived_prints.get(archive_source, {})
            fields = ("reference_revision", "reference_evidence", "reference_evidence_sha256", "source_sha256",
                      "pdf_sha256", "hancom", "hancom_version", "print_mode", "input_preprocess", "pages", "compat")
            table_record = tuple(record.get(field) for field in fields) == (
                origin["revision"], receipt_path, case["receipt_sha256"], case["source_sha256"], case["pdf_sha256"],
                engine, version, printed["mode"], printed["input_preprocess"], pages, measurement["compat"]
            ) and record.get("print_method", 0) == printed["method"]
            if desktop_table and record.get("reference_archive") != "archived-desktop-job-table-v1":
                table_record = False
            if not desktop_table and receipt_path in REPORTS and record.get("reference_archive") != ARCHIVE_KIND:
                table_record = False
            method_verified |= table_record and printed["method"] == "not recorded"
        if reuse is not None:
            if tracked is None:
                from track_cohort import tracked_config
                config = tracked_config(config_path=corpus / "receipt-cohort.json")
                if config["corpus_sha"] != packet["inventory_revision"]:
                    raise ValueError("Tracked Print sources refer to a different inventory")
                tracked = {row["input"]: row for row in config["documents"]}
            alias, donor = tracked.get(source, {}), tracked.get(reuse, {})
            keys = ("source_sha256", "pdf_sha256", "reference_revision", "reference_evidence",
                    "reference_evidence_sha256", "hancom", "hancom_version", "pages", "compat")
            expected = (case["source_sha256"], case["pdf_sha256"], case.get("receipt_origin", {}).get("revision"),
                        receipt_path, case["receipt_sha256"], engine, version, pages, measurement["compat"])
            hwp_reuse = (reuse.endswith(".hwp") and alias.get("reference_alias_policy") == "self-contained-hwp-v1"
                         and donor.get("reference_archive") in REVIEWED_ALIAS_ARCHIVES
                         and standard and printed["input_preprocess"] == "not recorded")
            hwpx_reuse = (source.endswith(".hwpx") and residual_2024_hwpx_print_report(receipt_path, reuse)
                          and PurePosixPath(source).name == PurePosixPath(reuse).name
                          and alias.get("reference_alias_policy") == "self-contained-hwpx-v1"
                          and donor.get("reference_archive") == "archived-desktop-job-table-v1"
                          and tuple(printed[name] for name in ("engine", "hancom_version", "mode", "input_preprocess"))
                          == ("2024", "13.0.0.4225", "one-up", "none")
                          and all(row.get("print_method") == 0 and row.get("print_mode") == "one-up"
                                  and row.get("input_preprocess") == "none" for row in (alias, donor)))
            sample16_reuse = (alias.get("reference_alias_policy") == SAMPLE16_ALIAS_POLICY
                              and sample16_print_alias(receipt_path, source, reuse, case["source_sha256"])
                              and donor.get("reference_archive") == "archived-desktop-job-table-v1"
                              and (engine, version, pages, printed["mode"], printed["input_preprocess"])
                              == ("2024", "13.0.0.3901", 64, "one-up", "none")
                              and all(row.get("print_method") == 0 and row.get("print_mode") == "one-up"
                                      and row.get("input_preprocess") == "none" for row in (alias, donor)))
            if (reuse == source or not donor or donor.get("reference_alias_of") is not None
                    or alias.get("reference_alias_of") != donor["id"]
                    or not (hwp_reuse or hwpx_reuse or sample16_reuse
                            or (reviewed_alias and alias.get("reference_alias_policy") == reviewed_print_aliases.POLICY))
                    or not all(tuple(row.get(field) for field in keys) == expected for row in (alias, donor))
                    or not method_verified or not pages or "evidence" not in case):
                raise ValueError("Unverified reused Print conditions")
            frozen_source(dict(case, source=reuse), sources)
        elif (not pages or not (table_record if registered_archive else standard or (archived_fixture and service_profile_2022))
              or not method_verified
              or printed["input_preprocess"] != preprocessing
              or (desktop_table or original_wmf) and "evidence" not in case):
            raise ValueError("Unverified independent Print conditions")

        if measurement["protocol"] != PROTOCOL or measurement["compat"] not in ("2022", "2024"):
            raise ValueError("Invalid measurement conditions")
        for backend in BACKENDS:
            scores = measurement[backend]
            if type(scores) is not list or len(scores) != pages:
                raise ValueError("Missing complete Cloud Print page coverage")
            for score in scores:
                integer(score, 10000)
        if "evidence" in case:
            fields = "build_sha256 native_sha256 wasm_sha256 javascript_sha256 environment_sha256 tsv_sha256"
            with_manifests = reuse is not None or desktop_table or original_wmf
            evidence = exact(case["evidence"], fields + (" manifest_sha256" if with_manifests else ""))
            tsv = exact(evidence["tsv_sha256"], "native wasm")
            manifests = exact(evidence["manifest_sha256"], "native wasm") if with_manifests else {}
            for value in (evidence["build_sha256"], evidence["native_sha256"], evidence["wasm_sha256"], evidence["javascript_sha256"],
                          evidence["environment_sha256"], *tsv.values(), *manifests.values()):
                match(HASH, value)
    read_observations(packet.get("observations", []), sources)
    return packet


def observed_scope(result, pdf_pages):
    rendered = result["rendered_pages"]
    compared = len(result["scores"])
    if result["outcome"] in CANVAS_FAILURES:
        return "Unavailable", "None", CANVAS_FAILURES[result["outcome"]]
    if "compared_pages" in result:
        delta = abs(rendered - pdf_pages)
        difference = "fewer" if rendered < pdf_pages else "extra"
        return (rendered, ", ".join(str(page) for page in result["compared_pages"]),
                f"Sampled comparison · {delta} {difference} rendered {'page' if delta == 1 else 'pages'}")
    if rendered == pdf_pages:
        return rendered, f"1–{compared}" if compared > 1 else str(compared), "All pages compared"
    first, last = min(rendered, pdf_pages) + 1, max(rendered, pdf_pages)
    unmatched = f"page {first}" if first == last else f"pages {first}–{last}"
    note = f"Missing rendered {unmatched}" if rendered < pdf_pages else f"Extra rendered {unmatched}"
    common = f"1–{compared}" if compared > 1 else ("1" if compared else "None")
    return rendered, common, note


def build_observations(rows):
    if not rows:
        return ""
    sections = ['<h2 id="incomplete">Incomplete comparisons</h2>']
    for row in rows:
        source = row["source"]
        sha = row["engine_sha"]
        anchor = f'observed-{sha[:12]}-{digest(source.encode())[:16]}-{row["pdf_sha256"][:12]}'
        pages = row["pdf_pages"]
        counts = [[label, *observed_scope(row[backend], pages)]
                  for backend, label in (("native", "Native Skia"), ("wasm", "WASM Canvas2D"))]
        sampled_pages = sorted({number for backend in BACKENDS for number in row[backend].get("compared_pages", [])})
        score_title = "Sampled page scores"
        if row["wasm"]["outcome"] == "canvas_image_decode_failed":
            sampled_pages = list(range(1, len(row["native"]["scores"]) + 1))
            score_title = "Available page scores"
        details = ""
        if sampled_pages:
            by_page = {}
            for backend in BACKENDS:
                result = row[backend]
                numbers = result.get("compared_pages", range(1, len(result["scores"]) + 1))
                by_page[backend] = dict(zip(numbers, result["scores"], strict=True))
            scores = [[number, *(f"{by_page[backend][number] / 100:.2f}%"
                                 if number in by_page[backend] else "Unavailable" for backend in BACKENDS)]
                      for number in sampled_pages]
            details = table(score_title, ["Page", "Native Skia", "WASM Canvas2D"], scores,
                            row_ids=[f"{anchor}-page-{number}" for number in sampled_pages])
        sections.append(
            f'<h3 class="cloud-print-case-title" id="{anchor}">{escape(source)}</h3>'
            f'<p>rhwp <code>{sha}</code> · Print reference {pages} {"page" if pages == 1 else "pages"} · '
            f'Layout {row["compat"]} · 96 DPI</p>'
            + table("Compared by page number", ["Backend", "Rendered pages", "Compared pages", "Result"], counts)
            + details
        )
    return '<section aria-labelledby="incomplete">' + "".join(sections) + "</section>"


def build(corpus, out, inventory, *, packet=None):
    if packet is None:
        packet = read_measurements(corpus, inventory)
    write_json(out / "cloud-print-measurements.json", packet)
    sections = []
    revisions = set()
    for case in packet["cases"]:
        printed, measurement = case["print"], case["measurement"]
        sha = case["engine_sha"]
        anchor = f'case-{sha[:12]}-{digest(case["source"].encode())[:16]}-{case["pdf_sha256"][:12]}'
        if sha not in revisions:
            sections.append(f'<h2 id="revision-{sha}">rhwp <code>{sha}</code></h2>')
            revisions.add(sha)
        rows = []
        page_ids = []
        for number, (native, wasm) in enumerate(zip(measurement["native"], measurement["wasm"], strict=True), 1):
            page_ids.append(f'{anchor}-page-{number}')
            rows.append([number, f"{native / 100:.2f}%", f"{wasm / 100:.2f}%"])
        page_links = " · ".join(f'<a href="#{page_id}">{number}</a>' for number, page_id in enumerate(page_ids, 1))
        build_note = f'<p>Cloud build SHA-256 <code>{case["evidence"]["build_sha256"]}</code></p>' if "evidence" in case else ""
        archive_note = ""
        print_app = f'Hancom {printed["hancom_version"]}'
        if "receipt_origin" in case:
            origin = case["receipt_origin"]
            url = f'https://github.com/edwardkim/rhwp/blob/{origin["revision"]}/{quote(origin["path"])}'
            archive_note = f'<p><a href="{escape(url)}">Archived Print evidence</a></p>'
            if (origin["path"], case["source"]) == (SAEMANGEUM_PRINT_REPORT, SAEMANGEUM_PRINT_INPUT):
                author_url = f"https://github.com/edwardkim/rhwp/pull/{SAEMANGEUM_PRINT_PR}"
                archive_note = (f'<p>Print method and preprocessing unrecorded. '
                                f'<a href="{author_url}">Operator’s Print statement</a> · '
                                f'<a href="{escape(url)}">Archived source and PDF hashes</a></p>')
            elif origin["path"] == LEGACY_HWP3_PRINT:
                archive_note = (f'<p>Original HWP 3.0 with 13 embedded pictures. Preprocessing was not recorded. '
                                f'<a href="{escape(url)}">Archived Print evidence</a></p>')
            elif (origin["path"], case["source"]) == (archived_coanchored_hwp.REPORT, archived_coanchored_hwp.INPUT):
                archive_note = (f'<p>The two original Hancom Prints have identical text and page rasters at 96 and 192 DPI. '
                                f'<a href="{escape(url)}">Archived HWP and HWPX jobs</a></p>')
            elif (archived_next10_hwp.matches(origin["path"], case["source"])
                  or archived_form_title_hwp.matches(origin["path"], case["source"])
                  or archived_topology_hwp.matches(origin["path"], case["source"])):
                archive_note = (f'<p>The HWP and HWPX were printed separately and their page rasters match at 96 and 192 DPI. '
                                f'Preprocessing unrecorded. <a href="{escape(url)}">Archived input and PDF hashes</a></p>')
            elif archived_7642_shapes.matches(origin["path"], case["source"]):
                archive_note = (f'<p>The entire A4 Print contains the isolated fixture artwork and text. '
                                f'Preprocessing unrecorded. <a href="{escape(url)}">Archived Print job</a></p>')
            elif (archived_integration_prints.matches(origin["path"], case["source"])
                  or archived_task1749_prints.matches(origin["path"], case["source"])):
                if printed["hancom_version"] == archived_integration_prints.UNKNOWN:
                    print_app = f'Hancom {printed["engine"]}'
                archive_note = (f'<p>Print method and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and Print hashes</a></p>')
            elif archived_task2097_original_print.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020 profile"
                archive_note = ('<p>Independent Print of the original HWPX. The retained PDF identifies '
                                'the Hwp 2022 Creator family. The installed build is unrecorded. '
                                f'<a href="{escape(url)}">Reviewed input and Print hashes</a></p>')
            elif archived_rowbreak_desktop_print.matches(origin["path"], case["source"]):
                print_app = "Hancom 2024"
                archive_note = ('<p>Independent Print of the original row-break HWP. '
                                f'<a href="{escape(url)}">Reviewed input and Print hashes</a></p>')
            elif archived_origin_marker_print.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020"
                archive_note = ('<p>Independent desktop Print of the original origin-marker control. '
                                f'<a href="{escape(url)}">Reviewed input and Print record</a></p>')
            elif archived_october_method0_originals.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020"
                archive_note = ('<p>Independent Print of the original table fixture. '
                                f'<a href="{escape(url)}">Archived Print job and input and PDF hashes</a></p>')
            elif archived_november_page_layout_prints.matches(origin["path"], case["source"]):
                print_app = f'Hancom {printed["engine"]}'
                archive_note = ('<p>Independent Print of the exact archived page-layout source. '
                                f'<a href="{escape(url)}">Original source and Print association</a></p>')
            elif archived_november_authored_table_prints.matches(origin["path"], case["source"]):
                print_app = f'Hancom {printed["engine"]}'
                archive_note = ('<p>Independent Print of the original authored table control. '
                                f'<a href="{escape(url)}">Archived input and Print association</a></p>')
            elif archived_equation_exam_original_prints.matches(origin["path"], case["source"]):
                print_app = f'Hancom {printed["engine"]}'
                archive_note = ('<p>Independent Print of the exact archived exam source. Installed build, driver settings and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived independent Print evidence</a></p>')
            elif archived_independent_layout_diagnostics.matches(origin["path"], case["source"]):
                print_app = f'Hancom {printed["engine"]}'
                archive_note = ('<p>Independent Print from the exact layout control. '
                                f'<a href="{escape(url)}">Archived Print process and input evidence</a></p>')
            elif archived_leading_tracking_print.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020"
                archive_note = ('<p>Independent Print of the unchanged spacing control. Installed build and driver settings unrecorded. '
                                f'<a href="{escape(url)}">Archived Print job and input and PDF hashes</a></p>')
            elif archived_regression_2024_prints.matches(origin["path"], case["source"]):
                print_app = "Hancom 2024"
                archive_note = (f'<p>One-up Print from the unchanged original. Print method 0. Installed build and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived Print job and input and PDF hashes</a></p>')
            elif archived_preservation_control_prints.matches(origin["path"], case["source"]):
                print_app = f'Hancom {printed["engine"]}'
                archive_note = ('<p>Independent Print of the exact archived layout control. Installed build, Print method, '
                                f'mode and preprocessing unrecorded. <a href="{escape(url)}">Archived input and Print hashes</a></p>')
            elif archived_equation_saved_prints.matches(origin["path"], case["source"]):
                method = "Print method unrecorded." if printed["method"] == "not recorded" else "Print method 0."
                mode = "Print mode unrecorded." if printed["mode"] == "not recorded" else "One-up Print."
                prep = "Preprocessing unrecorded." if printed["input_preprocess"] == "not recorded" else "No input preprocessing."
                archive_note = (f'<p>Print from the exact saved input. {method} {mode} {prep} '
                                f'<a href="{escape(url)}">Archived Print evidence</a></p>')
            elif archived_font_and_layout_controls.matches(origin["path"], case["source"]):
                mode = ("Print mode unrecorded." if printed["mode"] == archived_font_and_layout_controls.UNKNOWN
                        else "One-up Print.")
                archive_note = (f'<p>Print method 0. {mode} Preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and Print hashes</a></p>')
            elif (archived_october05_prints.matches(origin["path"], case["source"])
                  or archived_october08_prints.matches(origin["path"], case["source"])
                  or archived_october19_prints.matches(origin["path"], case["source"])
                  or archived_issue7620_cellbreak_prints.matches(origin["path"], case["source"])):
                if printed["hancom_version"] == archived_october05_prints.UNKNOWN:
                    print_app = "Hancom 2020"
                method = ("Method 0, one-up Print." if printed["method"] == 0 else "Print method and mode unrecorded.")
                archive_note = (f'<p>{method} Preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and Print hashes</a></p>')
            elif archived_pr7704_reflow_prints.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020"
                archive_note = ('<p>Original portrait and landscape sheets. Installed build, Print method, '
                                f'mode and preprocessing unrecorded. <a href="{escape(url)}">Archived original and Print hashes</a></p>')
            elif archived_pr9071_margin_prints.matches(origin["path"], case["source"]):
                archive_note = (f'<p>One-up desktop Print. Print method and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived original and Print hashes</a></p>')
            elif (archived_semanticist_20261015.matches(origin["path"], case["source"])
                  or archived_legacy_chart_prints.matches(origin["path"], case["source"])):
                print_app = "Hancom 2020"
                archive_note = (f'<p>The original archive records a one-up desktop Print. '
                                f'Installed patch and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and Print hashes</a></p>')
            elif archived_no_lineseg_hwp.matches(origin["path"], case["source"]):
                print_app = "Hancom 2020"
                archive_note = (f'<p>The full Print preserves the text and embedded pictures in the original fixture. '
                                f'Installed patch and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived Print job and hashes</a></p>')
            elif archived_number_shapes_hwp.matches(origin["path"], case["source"]):
                archive_note = (f'<p>The archived Print records Hangul 12.30 and the original physical pages. '
                                f'Print patch, method, and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and PDF hashes</a></p>')
            elif archived_next10_edited_hwp.matches(origin["path"], case["source"]):
                detail = ("The linked picture bullet is absent from the printed paragraph. "
                          if case["source"] == archived_next10_edited_hwp.BULLET else "Includes every page of the original Print. ")
                archive_note = (f'<p>{detail}Preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived input and PDF hashes</a></p>')
            elif archived_picture_controls.matches(origin["path"], case["source"]):
                archive_note = (f'<p>The original A4 page contains the two embedded pictures in the fixture. '
                                f'Preprocessing unrecorded. <a href="{escape(url)}">Archived input and PDF hashes</a></p>')
            elif archived_page_border_hwp.matches(origin["path"], case["source"]):
                archive_note = (f'<p>The entire A4 Print contains the fixture text and its four-sided border. '
                                f'Preprocessing unrecorded. <a href="{escape(url)}">Archived Print job</a></p>')
            elif archived_scattered_table_hwp.matches(origin["path"], case["source"]):
                archive_note = (f'<p>The frozen HWP and its PDF were committed together. The archived review identifies this PDF '
                                f'as the independent Print. Method and preprocessing unrecorded. '
                                f'<a href="{escape(url)}">Archived Print statement</a></p>')
            elif inert_hwp5_report(origin["path"], case["source"]):
                archive_note = (f'<p>The original has blank scripts and embedded resources. The recorded Print disabled scripts. '
                                f'<a href="{escape(url)}">Archived Print evidence</a></p>')
            elif case["source"].endswith(".hwp") and origin["path"] in SAVED_BYTE_REPORTS:
                archive_note = (f'<p>Same saved input, with blank scripts and no external resources. Preprocessing was not recorded. '
                                f'<a href="{escape(url)}">Archived Print evidence</a></p>')
            if "reused_print_from" in case:
                archive_note = (f'<p>Reused independent Print from <code>{escape(case["reused_print_from"])}</code>. '
                                f'<a href="{escape(url)}">Archived Print evidence</a></p>')
        if printed["mode"] == "not recorded":
            manual = printed["engine"] == "2022" or ("receipt_origin" in case and attested_desktop_print_report(
                case["receipt_origin"]["path"], case["source"]))
            print_profile = ("manual Print" if manual else "Print") + " · mode not recorded"
        else:
            driver = ("Microsoft Print to PDF" if printed["mode"] == MICROSOFT_ONE_UP
                      else f'service profile {printed["engine"]}')
            print_profile = f"{driver} · one-up Print"
        sections.append(
            f'<h3 class="cloud-print-case-title" id="{anchor}">{escape(case["source"])}</h3>'
            f'<p>rhwp <code>{sha}</code> · '
            f'{print_app} · {print_profile} · '
            f'Layout {measurement["compat"]} · 96 DPI</p>'
            f'{build_note}{archive_note}'
            f'<nav aria-label="Direct links to measured pages">{page_links}</nav>'
            + table("Raw silhouette match", ["Page", "Native Skia", "WASM Canvas2D"], rows, row_ids=page_ids)
        )
    links = '<p><a href="cloud-print-measurements.json">Numeric records and source, PDF and receipt hashes</a></p>'
    if packet.get("observations"):
        links += '<p><a href="#incomplete">Incomplete comparisons</a></p>'
    (out / "cloud-print.html").write_text(page("Cloud Print measurements", links + "".join(sections)
                                            + build_observations(packet.get("observations", [])),
                                            section="history", section_label="Run history"), encoding="utf-8")
    return f'<p><a href="cloud-print.html">Cloud Print measurements · {len(packet["cases"])} recorded</a></p>'
