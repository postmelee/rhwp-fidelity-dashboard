"use strict";
const assert = require("node:assert/strict");

async function verifyCorpusPrintRows(page, index, scope = null) {
    const defaultKey = index.run_id == null ? "" : index.run_id + "-" + index.attempt;
    assert.equal(await page.locator("#run").inputValue(), scope?.key ?? defaultKey);
    const samples = new Map();
    for (const entry of index.rows) {
        const observed = scope ? scope.scores[entry.path_sha256] : entry;
        const current = entry.current_print_pair;
        const measured = observed?.run_print_pair;
        const status = observed?.status ?? "Unmeasured";
        const kind = [Boolean(current), Boolean(measured), status, observed?.run_print_pair_difference].join("/");
        if (!samples.has(kind)) samples.set(kind, {entry, current, measured, observed, status});
    }
    // A later run can cover every admitted Print pair. Exercise the states present in
    // the selected run, and use a separate older scope to cover reference-only paths.
    assert.ok(samples.size, "Corpus contains no source paths");
    for (const {entry, current, measured, observed, status} of samples.values()) {
        await page.locator("#query").fill(entry.path_sha256);
        await page.getByText("1–1 of 1", {exact: true}).waitFor();
        const row = page.locator("tbody tr");
        const cell = label => row.locator('td[data-label="' + label + '"]');
        const statusCell = cell("Run status");
        assert.equal((await statusCell.innerText()).split("\n")[0], status);
        for (const [backend, counts] of Object.entries(observed?.page_count_mismatches ?? {})) {
            const label = backend === "native" ? "Native Skia" : "Canvas2D";
            const detail = statusCell.locator("div").filter({hasText: label});
            assert.ok((await detail.innerText()).includes(label + " " + counts.rendered + " / Hancom " + counts.pdf));
            if (counts.first_unscored != null) {
                assert.equal(await detail.getByRole("link").getAttribute("href"),
                    "cohort-" + (scope?.key ?? defaultKey) + ".html#page-" + observed.id + "-" + counts.first_unscored);
            }
        }
        const currentCell = cell("Current Print reference");
        if (current) {
            assert.equal(await currentCell.innerText(), "Ready · " + current.pdf_sha256.slice(0, 12));
            assert.match(await currentCell.getAttribute("title"), new RegExp(current.pdf_sha256));
        } else {
            assert.equal(await currentCell.innerText(), index.current_print_available ? "Awaiting admission" : "Unavailable");
        }
        const selected = cell("Selected run PDF");
        if (measured) {
            const prefix = {different_source: "Different source · ", different_print_pair: "Different Print pair · ",
                pdf_save_as: "PDF Save As · "};
            assert.equal(await selected.innerText(),
                (prefix[observed.run_print_pair_difference] || "") + measured.pdf_sha256.slice(0, 12));
            assert.match(await selected.getAttribute("title"), new RegExp(measured.pdf_sha256));
        } else {
            assert.equal(await selected.innerText(), "—");
        }
        for (const [backend, label] of [["native", "Native Skia"], ["wasm", "Canvas2D"]]) {
            const score = observed?.page_median_percent[backend];
            assert.equal(await cell(label + " median (%)").innerText(), score?.toFixed(5) ?? "Unmeasured");
        }
    }
}

async function verifyCoverageLinks(page, section, expected) {
    const links = [];
    for (const [coverage, total] of Object.entries(expected)) {
        const link = section.locator('a[href*="coverage=' + coverage + '"]');
        links.push({coverage, total, href: new URL(await link.getAttribute("href"), page.url()).href});
    }
    for (const {coverage, total, href} of links) {
        await page.goto(href);
        const run = new URL(href).searchParams.get("run");
        const text = total ? "1–" + Math.min(50, total) + " of " + total : "0 paths";
        await page.getByText(text, {exact: true}).waitFor();
        if (run) assert.equal(await page.locator("#run").inputValue(), run);
        assert.equal(await page.locator("#coverage").inputValue(), coverage);
        if (coverage === "incomplete" && total > 0) {
            const first = page.locator("tbody tr").first().locator("td").first().getByRole("link");
            assert.equal(await first.getAttribute("href"), "cohort-" + run + ".html#page-" + await first.innerText() + "-1");
        }
        await page.reload();
        await page.getByText(text, {exact: true}).waitFor();
    }
}

module.exports = {verifyCorpusPrintRows, verifyCoverageLinks};
