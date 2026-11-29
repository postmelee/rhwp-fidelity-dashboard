"use strict";
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const {verifyCorpusPrintRows} = require("./corpus_rows.cjs");
const base = "https://postmelee.github.io/rhwp-fidelity-dashboard/";
async function run() {
    const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, args: ["--no-sandbox"]});
    try {
        const page = await browser.newPage({viewport: {width: 360, height: 800}});
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        const runs = await (await page.request.get(base + "cohort-runs.json")).json();
        const index = await (await page.request.get(base + "corpus-index.json")).json();
        const snapshot = await (await page.request.get(base + "summary.json")).json();
        const ready = snapshot.print_readiness;
        assert.equal(ready.source_revision, index.source_revision);
        assert.equal(ready.ready_paths + ready.paths_without_admitted_print_pair, index.rows.length);
        const integer = new Intl.NumberFormat("en-US");
        await page.goto(base + "#overview");
        const selected = page.locator("#overview .surface[data-preferred]:visible").first();
        const readyCard = selected.locator(".coverage-card").filter({hasText: "Print references ready now"});
        assert.equal(await readyCard.locator("strong").innerText(), integer.format(ready.ready_paths));
        const measuredCard = selected.locator(".coverage-main");
        const observedPathCount = Number(await measuredCard.locator("progress").getAttribute("value"));
        const link = measuredCard.locator('a[href^="cohort-"]');
        if (await link.count()) {
            const href = await link.getAttribute("href");
            const selectedRun = runs.find(run => href === "cohort-" + run.run_id + "-" + run.attempt + ".html");
            assert.equal(observedPathCount, selectedRun.paired_docs);
            assert.match(await readyCard.innerText(), new RegExp(integer.format(
                ready.ready_paths - selectedRun.current_ready_paths_paired_here) + " ready paths"));
        } else {
            assert.equal(observedPathCount, 0);
        }
        await page.goto(base + "corpus-index.html");
        await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
        await verifyCorpusPrintRows(page, index);
        for (const scope of [index.runs[0], index.runs.at(-1)].filter(Boolean)) {
            await page.goto(base + "corpus-index.html?run=" + scope.key);
            await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
            assert.equal(await page.locator("#run").inputValue(), scope.key);
            const values = await (await page.request.get(base + "measured-paths/" + scope.key + ".json")).json();
            const observed = Object.values(values).find(row => row.status === "Paired");
            if (observed) {
                await page.locator("#query").fill(observed.id);
                await page.getByText("1–1 of 1", {exact: true}).waitFor();
                const row = page.locator("tbody tr");
                assert.equal(await row.locator("td").first().textContent(), observed.id);
                assert.equal(await row.locator("td").nth(5).innerText(), observed.page_median_percent.native.toFixed(5));
                assert.equal(await row.locator("td").nth(6).innerText(), observed.page_median_percent.wasm.toFixed(5));
            }
        }
        for (const run of runs.slice(-1)) {
            const record = await (await page.request.get(base + run.record)).json();
            const key = run.run_id + "-" + run.attempt;
            await page.goto(base + "cohort-" + key + ".html");
            await page.getByText(run.target_pages + " reference pages shown", {exact: true}).waitFor();
            await page.locator("#query").fill(record.docs[0].id);
            await page.getByText(record.docs[0].pages + " reference pages shown", {exact: true}).waitFor();
            await page.locator("#order").selectOption("page");
            const pilot = record.stages.pilot;
            if (pilot) {
                for (const [i, b] of ["native", "wasm"].entries()) {
                    const first = pilot.measurement.backends[b].documents.find(d => d.id === record.docs[0].id);
                    const score = first?.scores.find(s => s.page === 1)?.raw;
                    if (score != null) assert.equal(await page.locator("main .scroll:last-child tbody tr:visible").first()
                        .locator("td").nth(2 + i).innerText(), score.toFixed(5));
                }
            }
            await page.locator("#problems").check();
            await page.setViewportSize({width: 320, height: 720});
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        }
        assert.deepEqual(errors, []);
    } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
