"""Publish approved numeric measurements from the Cloud Print intake."""

import csv
from html import escape
from pathlib import PurePosixPath
import re

from cohort_site import page
from core import BACKENDS, HASH, PROTOCOL, SHA, exact, integer, match, read_json, write_json
from preview_presentation import table


def read_measurements(corpus, inventory):
    packet = exact(read_json(corpus / "cloud-print-measurements.json"), "inventory_revision cases")
    if match(SHA, packet["inventory_revision"]) != inventory["source_revision"]:
        raise ValueError("Cloud Print measurements refer to a different inventory")
    with (corpus / "print-acquisition.tsv").open(encoding="utf-8", newline="") as stream:
        sources = {row["path"]: row for row in csv.DictReader(stream, delimiter="\t")}
    if type(packet["cases"]) is not list:
        raise ValueError("Expected a list of Cloud Print measurements")

    identities = set()
    for case in packet["cases"]:
        exact(case, "source source_blob source_sha256 pdf_sha256 receipt_sha256 print engine_sha measurement")
        source = case["source"]
        lookup = sources.get(source) if isinstance(source, str) else None
        if (not lookup or not source.startswith("samples/") or ".." in PurePosixPath(source).parts
                or lookup["state"].startswith("new_") or lookup["git_blob"] != match(SHA, case["source_blob"])
                or lookup["source_sha256"] != match(HASH, case["source_sha256"])):
            raise ValueError("Cloud Print source does not match the frozen inventory")
        key = (source, match(HASH, case["pdf_sha256"]), match(SHA, case["engine_sha"]))
        if key in identities:
            raise ValueError("Duplicate Cloud Print measurement")
        identities.add(key)
        match(HASH, case["receipt_sha256"])
        printed = exact(case["print"], "engine hancom_version mode method input_preprocess pages")
        engine = match(re.compile(r"2020|2024"), printed["engine"])
        match(re.compile(r"[0-9]+(?:\.[0-9]+){3}"), printed["hancom_version"])
        pages = integer(printed["pages"], 100000)
        if (not pages or printed["mode"] != f"hancom{engine}_pdf_driver_one_up"
                or integer(printed["method"]) != 0 or printed["input_preprocess"] != "none"):
            raise ValueError("Unverified independent Print conditions")

        measurement = exact(case["measurement"], "protocol compat native wasm")
        if measurement["protocol"] != PROTOCOL or measurement["compat"] not in ("2022", "2024"):
            raise ValueError("Invalid measurement conditions")
        for backend in BACKENDS:
            scores = measurement[backend]
            if type(scores) is not list or len(scores) != pages:
                raise ValueError("Missing complete Cloud Print page coverage")
            for score in scores:
                integer(score, 10000)
    return packet


def build(corpus, out, inventory):
    packet = read_measurements(corpus, inventory)
    write_json(out / "cloud-print-measurements.json", packet)
    sections = []
    for case in packet["cases"]:
        printed, measurement = case["print"], case["measurement"]
        rows = [[str(index), f"{native / 100:.2f}%", f"{wasm / 100:.2f}%"]
                for index, (native, wasm) in enumerate(zip(measurement["native"], measurement["wasm"], strict=True), 1)]
        sections.append(
            f'<h2>{escape(case["source"])}</h2><p>rhwp <code>{case["engine_sha"]}</code> · '
            f'Hancom {printed["engine"]} {printed["hancom_version"]} · one-up Print · '
            f'Layout {measurement["compat"]} · 96 DPI</p>'
            + table("Raw silhouette match", ["Page", "Native Skia", "WASM Canvas2D"], rows)
        )
    links = '<p><a href="cloud-print-measurements.json">Numeric records and source, PDF and receipt hashes</a></p>'
    (out / "cloud-print.html").write_text(page("Cloud Print measurements", links + "".join(sections),
                                            section="history", section_label="Run history"), encoding="utf-8")
    return f'<p><a href="cloud-print.html">Cloud Print measurements · {len(packet["cases"])} recorded</a></p>'
