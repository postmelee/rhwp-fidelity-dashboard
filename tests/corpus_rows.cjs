"use strict";
const assert = require("node:assert/strict");

async function verifyCorpusPrintRows(page, index) {
    const rows = index.rows;
    const readyWithoutRun = rows.find(row => row.current_print_pair && !row.run_print_pair);
    const withoutPair = rows.find(row => !row.current_print_pair && !row.run_print_pair);
    const previouslyPaired = rows.find(row => row.current_print_pair && row.run_print_pair && row.status === "Paired");
    for (const entry of [readyWithoutRun, withoutPair, previouslyPaired]) {
        assert.ok(entry);
        await page.locator("#query").fill(entry.path_sha256);
        await page.getByText("1–1 of 1", {exact: true}).waitFor();
        const row = page.locator("tbody tr");
        const current = row.locator('td[data-label="Current Print reference"]');
        const selected = row.locator('td[data-label="Selected run PDF"]');
        if (entry.current_print_pair) {
            const match = entry.current_print_pair.pdf_sha256;
            assert.equal(await current.innerText(), "Ready · " + match.slice(0, 12));
            assert.match(await current.getAttribute("title"), new RegExp(match));
        } else {
            assert.equal(await current.innerText(), "Awaiting admission");
        }
        const score = row.locator('td[data-label="Native Skia median (%)"]');
        if (entry.run_print_pair) {
            const archived = entry.run_print_pair.pdf_sha256;
            assert.match(await selected.innerText(), new RegExp(archived.slice(0, 12)));
            assert.match(await selected.getAttribute("title"), new RegExp(archived));
            assert.equal(await score.innerText(), entry.page_median_percent.native.toFixed(5));
        } else {
            assert.equal(await row.locator('td[data-label="Run status"]').innerText(), "Unmeasured");
            assert.equal(await selected.innerText(), "—");
            assert.equal(await score.innerText(), "Unmeasured");
        }
    }
}

module.exports = {verifyCorpusPrintRows};
