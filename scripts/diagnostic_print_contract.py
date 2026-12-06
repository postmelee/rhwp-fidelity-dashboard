"""Join archived diagnostic Print job records to explicit source/PDF digests."""

import json


RASTER_ROOT = "mydocs/pr/assets/issue_8160/"
RASTER_INPUTS = RASTER_ROOT + "independent-inputs.json"
STORED_TITLE = "mydocs/pr/assets/issue_1549/stored_title_contract/preservation.json"
ITALIC_CONTRACT = "synthetic-italic-print-contract.json"
ITALIC_SOURCE = "samples/issue8160/synthetic-italic-independent.hwpx"


def synthetic_italic_record(evidence, read):
    contract = json.loads(read(RASTER_ROOT + ITALIC_CONTRACT))
    italic_print = contract["engines"]["2024"]
    source = ITALIC_SOURCE
    pdf = "pdf/issue8160/synthetic-italic-independent-2024.pdf"
    source_row, = [row for row in evidence["files"] if row["path"] == source]
    output, = [row for row in evidence["files"] if row["path"] == pdf]
    job = output["mcp"]
    result = job["result"]
    if (source_row["sha256"] != contract["input_sha256"] or output["sha256"] != italic_print["pdf_sha256"]
            or ITALIC_CONTRACT not in output["proofs"] or job["job_id"] != italic_print["job_id"]
            or (job["status"], job["engine"], result["input_format"], result["format"], result["bytes"])
            != ("succeeded", "2024", "hwpx", "pdf", output["bytes"])):
        raise ValueError("Archived synthetic italic Print does not match its source binding")
    return source, pdf, source_row["sha256"], output["sha256"], job["job_id"], dict(result, engine=job["engine"])


def raster_records(evidence, read):
    source_rows = [row for row in evidence["files"]
                   if row["path"].startswith("samples/issue8160/") and row["path"].endswith(".hwpx")]
    output_rows = [row for row in evidence["files"]
                   if row["path"].startswith("pdf/issue8160/") and row["path"].endswith(".pdf") and "mcp" in row]
    sources = {row["sha256"]: row["path"] for row in source_rows}
    outputs = {row["sha256"]: row for row in output_rows}
    if len(sources) != len(source_rows) or len(outputs) != len(output_rows):
        raise ValueError("Archived diagnostic Print manifest has ambiguous file digests")
    transfer = json.loads(read(RASTER_ROOT + "print-raster-transfer-contract.json"))["independent_specimens"]
    frames = json.loads(read(RASTER_ROOT + "print-raster-frame-contract.json"))["independent_comparisons"]
    wmf = json.loads(read(RASTER_ROOT + "wmf-gdi-text-contract.json"))
    direct = {(r["input_sha256"], r["pdf_sha256"]): (r["job_id"], r["engine"], r["print_mode"]) for r in transfer}
    direct[(wmf["independent_source_sha256"], wmf["independent_pdf_sha256"])] = (
        wmf["mcp_job_id"], wmf["engine"], wmf["pdf_output_mode"])
    pairs = set(direct) | {(r["source_input_sha256"], r["pdf_sha256"]) for r in frames}
    preferred = {}
    for source_sha, pdf_sha in sorted(pairs):
        if source_sha not in sources or pdf_sha not in outputs:
            continue
        output = outputs[pdf_sha]
        job = output["mcp"]
        result = job["result"]
        engine = str(job["engine"])
        if (job["status"] != "succeeded" or engine not in {"2020", "2024"}
                or result["input_format"] != "hwpx" or result["format"] != "pdf"
                or result["bytes"] != output["bytes"]):
            raise ValueError("Archived diagnostic PDF is missing its completed original HWPX job")
        if (record := direct.get((source_sha, pdf_sha))) is not None:
            if (job["job_id"], engine, result["pdf_output_mode"]) != (record[0], str(record[1]), record[2]):
                raise ValueError("Archived diagnostic PDF does not match its source binding")
        driver = dict(result, engine=engine)
        row = sources[source_sha], output["path"], source_sha, pdf_sha, job["job_id"], driver
        previous = preferred.get(source_sha)
        # Use the archived 2020 edition where the reference also exists for a 2022 layout.
        if previous and previous[5]["engine"] == engine:
            raise ValueError("Competing diagnostic PDFs for one source and Print edition")
        if previous is None or engine < previous[5]["engine"]:
            preferred[source_sha] = row
    yield from preferred.values()
