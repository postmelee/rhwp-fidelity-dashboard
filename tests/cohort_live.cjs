"use strict";
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const {verifyCorpusPrintRows, verifyCoverageLinks} = require("./corpus_rows.cjs");
const base = process.env.DASHBOARD_PREVIEW_URL || "https://postmelee.github.io/rhwp-fidelity-dashboard/";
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
        assert.equal(index.rows.length, snapshot.corpus_inventory.source_paths);
        assert.equal(new Set(index.rows.map(row => row.path_sha256)).size, index.rows.length);
        assert.equal(index.rows.filter(row => row.current_print_pair).length, ready.ready_paths);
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
            assert.equal(observedPathCount, selectedRun.all_worker_environments_paired_docs ?? selectedRun.paired_docs);
            const targeted = selectedRun.current_ready_paths_targeted_here;
            const paired = selectedRun.all_worker_environments_current_ready_paths_paired_here ?? selectedRun.current_ready_paths_paired_here;
            const counts = await readyCard.locator("small").allTextContents();
            assert.ok(counts.includes("Ready paths outside this run’s input set: " + integer.format(ready.ready_paths - targeted)));
            assert.ok(counts.includes("Targeted paths without complete paired results: " + integer.format(targeted - paired)));
            await verifyCoverageLinks(page, selected, {
                outside: ready.ready_paths - targeted,
                incomplete: targeted - paired,
                awaiting: ready.paths_without_admitted_print_pair,
            });
        } else {
            assert.equal(observedPathCount, 0);
        }
        const cloud = await (await page.request.get(base + "cloud-print-measurements.json")).json();
        for (const sha of new Set(cloud.cases.filter(row => row.evidence).map(row => row.engine_sha))) {
            if (!runs.some(run => run.engine_sha === sha && run.separate_cloud_print_paired_docs)) continue;
            await page.goto(base + "#overview?release=" + sha);
            const surface = page.locator(`#overview .surface[data-release="${sha}"]:visible`);
            const archived = surface.locator(".coverage-main");
            const href = await archived.locator('a[href^="cohort-"]').getAttribute("href");
            const chosen = runs.find(run => href === `cohort-${run.run_id}-${run.attempt}.html`);
            const original = chosen.all_worker_environments_paired_docs ?? chosen.paired_docs;
            assert.equal(Number(await archived.getByRole("progressbar").getAttribute("value")), original);
            if (chosen.unique_paired_docs !== undefined) {
                const unique = surface.locator(".coverage-unique");
                const total = snapshot.corpus_inventory.source_paths;
                assert.equal(await unique.locator("strong").innerText(),
                    `${integer.format(chosen.unique_paired_docs)} / ${integer.format(total)} (${(100 * chosen.unique_paired_docs / total).toFixed(2)}%)`);
                assert.match(await unique.locator("small").innerText(), new RegExp(integer.format(chosen.unique_paired_pages)));
            }
            if (chosen.separate_cloud_print_paired_docs) {
                await surface.getByRole("link", {name: "Cloud Print on this revision"}).click();
            } else {
                await page.goto(base + "cloud-print.html#revision-" + sha);
            }
            await page.waitForLoadState("load");
            assert.equal(await page.locator("#revision-" + sha).count(), 1);
            const link = page.getByRole("navigation", {name: "Direct links to measured pages"})
                .locator(`a[href^="#case-${sha.slice(0, 12)}-"]`).last();
            const fragment = await link.getAttribute("href");
            await link.focus();
            await page.keyboard.press("Enter");
            await page.waitForURL(url => url.hash === fragment);
            await page.reload();
            assert.equal(new URL(page.url()).hash, fragment);
            assert.equal(await page.locator(fragment).count(), 1);
        }
        if (cloud.observations?.length) {
            await page.goto(base + "cloud-print.html");
            await page.getByRole("link", {name: "Incomplete comparisons"}).focus();
            await page.keyboard.press("Enter");
            await page.waitForURL(url => url.hash === "#incomplete");
            await page.reload();
            assert.equal(new URL(page.url()).hash, "#incomplete");
            assert.equal(await page.locator("#incomplete").count(), 1);
            const observations = page.getByRole("region", {name: "Incomplete comparisons"});
            for (const row of cloud.observations) {
                assert.ok(await observations.getByRole("heading", {name: row.source, exact: true}).count());
            }
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        }
        await page.goto(base + "corpus-index.html");
        await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
        await verifyCorpusPrintRows(page, index);
        for (const scope of [index.runs[0], index.runs.at(-1)].filter(Boolean)) {
            await page.goto(base + "corpus-index.html?run=" + scope.key);
            await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
            const scores = await (await page.request.get(base + "measured-paths/" + scope.key + ".json")).json();
            await verifyCorpusPrintRows(page, index, {key: scope.key, scores});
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
