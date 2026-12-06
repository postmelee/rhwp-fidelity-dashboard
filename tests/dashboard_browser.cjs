"use strict";
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const {verifyCorpusPrintRows, verifyCoverageLinks} = require("./corpus_rows.cjs");

const base = process.env.DASHBOARD_PREVIEW_URL || "http://127.0.0.1:8001/";
const failedRun = "44694231379-1";
const completeRun = "43756652815-1";

async function expectTab(page, id) {
    await page.locator("#tab-" + id + '[aria-selected="true"]').waitFor();
    assert.equal(await page.locator("main > section:visible").count(), 1);
    assert.ok(await page.locator("#" + id).isVisible());
}

async function test(browser) {
    const page = await browser.newPage({viewport: {width: 360, height: 800}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("https://api.github.com/**/track-cohort.yml/runs?*", route => route.fulfill({
        json: {workflow_runs: [[126, "topic", "pull_request", "in_progress"], [125, "main", "push", "pending"],
            [124, "main", "push", "queued"], [127, "main", "workflow_dispatch", "in_progress"],
            [128, "main", "schedule", "in_progress"]].map(([id, head_branch, event, status]) => ({
            id, head_branch, event, status, run_attempt: 1, head_repository: {full_name: "postmelee/rhwp-fidelity-dashboard"}
        }))}
    }));
    await page.route("https://api.github.com/**/receipt-cohort.yml/runs?*", route => route.fulfill({
        json: {workflow_runs: [{id: 123, run_attempt: 2, status: "in_progress", conclusion: null,
            head_repository: {full_name: "postmelee/rhwp-fidelity-dashboard"}}]}
    }));
    await page.route("https://api.github.com/**/runs/124/attempts/1/jobs?*", route => route.fulfill({
        json: {total_count: 3, jobs: [
            {name: "distributed / worker (expanded-0)", status: "in_progress", conclusion: null},
            {name: "distributed / worker (pilot-0)", status: "completed", conclusion: "success"},
            {name: "distributed / build", status: "completed", conclusion: "success"}
        ]}
    }));
    const engine = "a".repeat(40);
    await page.route("https://api.github.com/**/runs/127/attempts/1/jobs?*", route => route.fulfill({
        json: {total_count: 2, jobs: [
            {id: 1007, name: "plan", status: "completed", steps: [
                {name: "Plan shards for devel at " + engine, conclusion: "success"}
            ]},
            {name: "distributed / build", status: "in_progress"}
        ]}
    }));
    await page.route("https://api.github.com/**/runs/128/attempts/1/jobs?*", route => route.fulfill({
        json: {total_count: 2, jobs: [
            {id: 1008, name: "plan", status: "completed", steps: []},
            {name: "measure", status: "in_progress"}
        ]}
    }));
    await page.goto(base);
    await page.locator("#receipt-run-state").getByRole("link", {name: "Receipt suite in progress · 123"}).waitFor();
    const live = page.locator("#receipt-run-state");
    assert.match(await live.innerText(), /Corpus workflow pending · 125/);
    assert.match(await live.innerText(), /Corpus measurement · 124 · 1\/2 shard jobs succeeded · 1 running/);
    assert.match(await live.getByRole("link").first().getAttribute("href"), /124\/attempts\/1$/);
    assert.match(await live.innerText(), /Building Native and WASM renderers · 127/);
    assert.equal(await live.getByRole("link", {name: "devel · aaaaaaaa"}).getAttribute("href"),
        "https://github.com/edwardkim/rhwp/commit/" + engine);
    assert.match(await live.innerText(), /Measuring receipt pairs · 128/);
    assert.equal(await live.getByRole("link", {name: "Measurement plan"}).getAttribute("href"),
        "https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/128/job/1008");
    assert.doesNotMatch(await live.innerText(), /126/);
    await expectTab(page, "overview");
    assert.match(await page.locator("#overview").innerText(), /4 approved documents · 4 target pages/);
    assert.match(await page.locator("#overview").innerText(), /v0\.9\.1 · Unmeasured/);
    const picker = page.locator("#release-picker");
    await picker.selectOption({label: "v0.9.0 · c9095c5f"});
    const selected = page.locator(".release-view:visible");
    assert.equal(await selected.locator("dt", {hasText: "Paired pages / target"}).locator("+ dd").innerText(), "4/4");
    assert.match(await selected.innerText(), /CanvasKit unmeasured/);
    assert.match(await selected.innerText(), /Render Diff unlinked/);
    const largest = selected.locator("tbody tr:first-child td");
    assert.deepEqual(await largest.allTextContents(), ["pic-crop-01.hwp","1","94.65178","99.99756","+5.34578"]);
    await page.reload();
    assert.match(await selected.innerText(), /v0\.9\.0 · Smoke complete/);
    const v090 = await picker.inputValue();
    await page.locator("#tab-renderers").click();
    assert.equal(await picker.inputValue(), v090);
    assert.equal(await page.locator("#renderers details:visible").count(), 1);
    assert.match(await page.locator("#renderers").innerText(), /94.65178/);
    await page.locator("#tab-documents").click();
    await page.reload();
    assert.equal(await picker.inputValue(), v090);
    assert.equal(await page.locator("#documents details:visible").count(), 1);
    assert.match(await page.locator("#documents").innerText(), /pic-crop-01.hwp/);
    await picker.selectOption({index: 0});
    assert.match(await page.locator("#documents").innerText(), /Unmeasured/);
    await page.goBack();
    assert.equal(await picker.inputValue(), v090);
    await page.locator("#tab-overview").click();
    assert.equal(await selected.locator("dt", {hasText: "Both ≥90% / paired pages"}).locator("+ dd").innerText(), "4/4");
    assert.ok(await selected.getByRole("heading", {name: "Hancom page-count agreement"}).isVisible());
    assert.ok(await selected.getByRole("heading", {name: "Lowest page silhouette vs Hancom (%)"}).isVisible());
    await picker.selectOption({index: 0});
    assert.equal(await selected.locator("table").count(), 0);
    await page.locator("#tab-overview").focus();
    await page.keyboard.press("ArrowRight");
    await expectTab(page, "renderers");
    assert.equal(await page.evaluate(() => document.activeElement.id), "tab-renderers");
    await page.keyboard.press("End");
    await expectTab(page, "methods");
    await page.keyboard.press("Home");
    await expectTab(page, "overview");
    await page.keyboard.press("ArrowLeft");
    await expectTab(page, "methods");
    assert.ok(new URL(page.url()).hash.startsWith("#methods?release="));
    await page.goBack();
    await expectTab(page, "overview");
    await page.goForward();
    await expectTab(page, "methods");

    await page.goto(base + "#run-" + failedRun);
    await expectTab(page, "history");
    const failed = page.locator("#run-" + failedRun);
    assert.equal(await failed.getAttribute("open"), "");
    assert.match(await failed.innerText(), /Checkout contract failed/);
    assert.match(await failed.innerText(), /Pages publish job failed/);
    await page.locator("#filter").selectOption("complete");
    assert.ok(!(await failed.isVisible()));
    assert.match(await page.locator("#filter-result").innerText(), /0\/16/);
    await page.locator("#all-history").check();
    assert.match(await page.locator("#filter-result").innerText(), /3\/16/);
    await page.evaluate(id => { location.hash = "#run-" + id; }, completeRun);
    await page.locator("#run-" + completeRun + "[open]").waitFor();
    const complete = page.locator("#run-" + completeRun);
    assert.match(await complete.innerText(), /Measurement complete/);
    assert.match(await complete.innerText(), /Published/);
    await complete.getByRole("link", {name: "Renderer comparison"}).click();
    await expectTab(page, "renderers");
    const comparison = page.locator("#compare-" + completeRun);
    assert.equal(await comparison.getAttribute("open"), "");
    assert.equal(await page.evaluate(() => document.activeElement.tagName), "SUMMARY");
    const numeric = await (await page.request.get(base + "records/" + completeRun + ".json")).json();
    const snapshot = await (await page.request.get(base + "summary.json")).json();
    assert.deepEqual(snapshot.last_complete, numeric);
    const inventory = snapshot.corpus_inventory;
    assert.equal(inventory.source_paths, 3800);
    assert.equal(inventory.unique_blobs, 3651);
    assert.equal(inventory.receipt_verified_sources, 34);
    const overview = page.locator("#overview");
    assert.match(await overview.textContent(), /3,800/);
    assert.match(await overview.textContent(), /3,651/);
    const metrics = comparison.getByRole("table", {name: "Backend coverage and silhouette"});
    assert.deepEqual(await metrics.locator("thead th button").allTextContents(), ["Metric", "WASM Canvas2D", "Native Skia"]);
    await comparison.getByRole("link", {name: "Document and page details"}).click();
    const table = page.locator("#document-" + completeRun + " table");
    const scoreHeader = table.getByRole("button", {name: "Canvas2D vs Hancom (%)", exact: true});
    await scoreHeader.click();
    assert.equal(await scoreHeader.locator("..").getAttribute("aria-sort"), "ascending");
    const cells = await table.locator("tbody tr:first-child td").allTextContents();
    assert.equal(cells[0], "pic-crop-01.hwp");
    assert.equal(Number(cells[2]), Math.min(...numeric.measurement.backends.wasm.documents.map(d => d.scores[0].raw)));
    assert.equal(Number(cells[4]), +(Number(cells[3]) - Number(cells[2])).toFixed(5));
    for (const width of [320, 360, 1024]) {
        await page.setViewportSize({width, height: 800});
        for (const id of ["overview", "renderers", "documents", "history", "methods"]) {
            await page.locator("#tab-" + id).click();
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            for (const region of await page.locator(".scroll:visible").all()) {
                assert.ok(await region.evaluate(node => node.scrollWidth <= node.clientWidth));
            }
        }
    }
    await page.goto(base + "#document-" + failedRun);
    await expectTab(page, "documents");
    assert.match(await page.locator("#document-" + failedRun).innerText(), /unavailable/);
    assert.deepEqual(errors, []);

    await page.goto(base + "#history");
    await page.getByRole("link", {name: "Historical page preview · PR #9042", exact: true}).click();
    const earlyReview = page.locator("#reference-page-1");
    assert.match(await earlyReview.innerText(), /Partial result · page-count mismatch/);
    assert.match(await earlyReview.innerText(), /26\.64%/);
    const printEvidence = earlyReview.getByRole("link", {name: "Open Hancom Print PNG at upstream"});
    assert.match(await printEvidence.getAttribute("href"), /\/blob\/2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0\/.*empty-header-print-p001\.png$/);
    await page.goBack();
    await page.getByRole("link", {name: /Historical PR #9024/}).click();
    await page.waitForURL(base + "pr-9024.html", {waitUntil: "domcontentloaded"});
    const pageRows = page.locator("tbody tr");
    await pageRows.nth(762).waitFor({state: "attached"});
    assert.equal(await pageRows.count(), 763);
    assert.deepEqual(await pageRows.filter({has: page.getByRole("cell", {name: "18", exact: true})}).locator("td").allTextContents(),
        ["18", "96.35", "100.00", "-3.65"]);
    await page.setViewportSize({width: 320, height: 720});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));

    await page.goto(base + "corpus-index.html");
    await page.getByText("1–50 of 3800", {exact: true}).waitFor();
    await page.getByRole("button", {name: "Next", exact: true}).click();
    await page.getByText("51–100 of 3800", {exact: true}).waitFor();
    await page.locator("#query").fill("samples/issue8573/empty-host-split-table.hwp");
    await page.getByText("1–1 of 1", {exact: true}).waitFor();
    assert.equal(await page.locator("tbody tr").count(), 1);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth
        ? [...document.querySelectorAll("main *")].filter(node => node.getBoundingClientRect().right > innerWidth)
            .map(node => node.tagName + "#" + node.id).slice(0, 12)
        : []);
    assert.deepEqual(overflow, []);

    await page.goto(base);
    const coverage = page.locator("#overview .coverage-main:visible");
    assert.equal(await coverage.getByRole("progressbar").getAttribute("max"), "3800");
    assert.equal(await coverage.getByRole("progressbar").getAttribute("value"), "34");
    assert.match(await coverage.innerText(), /0\.89%/);
    await page.getByRole("link", {name: /Latest archived devel/}).click();
    await expectTab(page, "overview");
    assert.match(await picker.locator("option:checked").textContent(), /devel · 1a27faac/);
    assert.match(await coverage.innerText(), /0\.95%/);
    await page.reload();
    assert.equal(await coverage.getByRole("progressbar").getAttribute("value"), "36");
    const scope = page.locator("#overview .surface:visible").first();
    assert.equal(await scope.getByRole("link", {name: "Browse corpus paths"}).getAttribute("href"),
        "corpus-index.html?run=44967062895-1");
    const rendererRows = scope.locator("tbody tr");
    assert.deepEqual((await rendererRows.nth(0).locator("td").allTextContents()).slice(0, 3), ["Native Skia", "36", "50"]);
    assert.deepEqual((await rendererRows.nth(1).locator("td").allTextContents()).slice(0, 3), ["WASM Canvas2D", "41", "763"]);
    const develRevision = await picker.inputValue();
    await scope.getByRole("link", {name: "Browse corpus paths"}).click();
    await page.locator("#query").fill("registered-4382eabadb86cde5");
    await page.getByText("1–1 of 1", {exact: true}).waitFor();
    const develRows = await (await page.request.get(base + "measured-paths/44967062895-1.json")).json();
    const registered = Object.values(develRows).find(row => row.id === "registered-4382eabadb86cde5");
    const selectedPdf = page.locator('tbody td[data-label="Selected run PDF"]');
    assert.match(await selectedPdf.getAttribute("title"), new RegExp(registered.run_print_pair.pdf_sha256));

    const revisionReturn = page.getByRole("link", {name: "Documents & pages", exact: true});
    await revisionReturn.click();
    await expectTab(page, "documents");
    assert.equal(await picker.inputValue(), develRevision);

    await page.goto(base + "cohort-44967062895-1.html");
    await revisionReturn.focus();
    await page.keyboard.press("Enter");
    await expectTab(page, "documents");
    assert.equal(await picker.inputValue(), develRevision);
    await page.reload();
    await expectTab(page, "documents");
    assert.equal(await picker.inputValue(), develRevision);

    const cohortKey = "44766813207-1";
    const cohortUrl = base + "cohort-" + cohortKey + ".html";
    const receiptRecord = await (await page.request.get(base + "cohorts/" + cohortKey + ".json")).json();
    const doc = receiptRecord.docs[0];
    const fragment = "#page-" + doc.id + "-1";
    const selection = page.locator("#page-handoff");
    const copy = selection.getByRole("button", {name: "Copy reproduction details"});
    const input = selection.getByRole("textbox", {name: "Reproduction details"});
    await page.goto(cohortUrl);
    assert.equal(await selection.isVisible(), false);
    await page.getByRole("link", {name: "Reproduce " + doc.id + ", reference page 1", exact: true}).click();
    await page.waitForURL(cohortUrl + fragment);
    await page.waitForFunction(() => !document.getElementById("copy-page-handoff").disabled);
    const selectedPage = JSON.parse(await input.inputValue());
    const pilot = receiptRecord.stages.pilot;
    assert.equal(selectedPage.page_permalink, cohortUrl + fragment);
    for (const backend of ["native", "wasm"]) {
        const command = selectedPage.replay.commands[backend];
        assert.ok(command.includes(`--run ${receiptRecord.run_id}-${receiptRecord.attempt} --document ${doc.id} --page 1 --backend ${backend}`));
    }
    assert.equal(selectedPage.hancom_reference_page, 1);
    assert.equal(selectedPage.source_path_sha256, doc.path_sha256);
    assert.equal(selectedPage.hancom_pdf_sha256, doc.pdf_sha256);
    assert.equal(selectedPage.measurement.producer_sha, pilot.producer_sha);
    assert.equal(selectedPage.backends["Native Skia"].tsv_sha256, pilot.artifacts["native/" + doc.id].tsv_sha256);
    assert.equal(selectedPage.backends["WASM Canvas2D"].silhouette_percent,
        pilot.measurement.backends.wasm.documents[0].scores.find(item => item.page === 1).raw);
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {
        configurable: true, value: {writeText: async value => { window.copiedReproduction = value; }},
    }));
    await copy.click();
    await selection.getByRole("status").getByText("Reproduction details copied.", {exact: true}).waitFor();
    assert.equal(await page.evaluate(() => window.copiedReproduction), await input.inputValue());
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {
        configurable: true, value: {writeText: async () => { throw new Error("Clipboard unavailable"); }},
    }));
    await copy.click();
    assert.ok(await input.evaluate(element => element.selectionEnd === element.value.length));
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("copy-page-handoff").disabled);
    assert.deepEqual(JSON.parse(await input.inputValue()), selectedPage);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.goBack();
    assert.equal(await selection.isVisible(), false);
    assert.deepEqual(errors, []);

    await page.goto(base + "#overview");
    const currentReady = snapshot.print_readiness;
    const readyCard = page.locator("#overview .coverage-card:visible").filter({hasText: "Print references ready now"});
    assert.equal(await readyCard.locator("strong").innerText(), currentReady.ready_paths.toLocaleString("en-US"));
    const measured = page.locator("#overview .coverage-main:visible progress");
    assert.ok(Number(await measured.getAttribute("value")) > 0);
    const surface = page.locator("#overview .surface[data-preferred]:visible").first();
    const cardCounts = await readyCard.locator("small a").allTextContents();
    const countAtEnd = label => Number(label.match(/[0-9,]+$/)[0].replaceAll(",", ""));
    await verifyCoverageLinks(page, surface, {
        outside: countAtEnd(cardCounts[0]), incomplete: countAtEnd(cardCounts[1]),
        awaiting: currentReady.paths_without_admitted_print_pair,
    });
    await page.goto(base + "#overview");
    await picker.selectOption({label: "v0.9.0 · c9095c5f"});
    assert.equal(await readyCard.locator("strong").innerText(), currentReady.ready_paths.toLocaleString("en-US"));
    assert.equal(Number(await measured.getAttribute("value")), 0);

    const index = await (await page.request.get(base + "corpus-index.json")).json();
    await page.goto(base + "corpus-index.html");
    await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
    await verifyCorpusPrintRows(page, index);

    // Simulate a run that already covers every admitted Print reference.
    const covered = {...index, rows: index.rows.map(row => row.run_print_pair ? row :
        {...row, current_print_pair: null, current_document_id: null})};
    const inventoryRoute = route => route.fulfill({json: covered});
    await page.route("**/corpus-index.json", inventoryRoute);
    await page.goto(base + "corpus-index.html");
    await page.getByText("1–50 of " + index.rows.length, {exact: true}).waitFor();
    await verifyCorpusPrintRows(page, covered);
    await page.unroute("**/corpus-index.json", inventoryRoute);

    const cloud = await (await page.request.get(base + "cloud-print-measurements.json")).json();
    assert.ok(cloud.cases.length >= 2);
    for (const revision of new Set(cloud.cases.map(row => row.engine_sha))) {
        await page.goto(base + "cloud-print.html#revision-" + revision);
        assert.equal(await page.locator("#revision-" + revision).count(), 1);
    }
    const links = page.getByRole("navigation", {name: "Direct links to measured pages"});
    assert.equal(await links.getByRole("link").count(), cloud.cases.reduce((sum, row) => sum + row.print.pages, 0));
    const lastPage = links.getByRole("link").last();
    const pageAnchor = await lastPage.getAttribute("href");
    await lastPage.focus();
    await Promise.all([
        page.waitForURL(url => url.hash === pageAnchor),
        page.keyboard.press("Enter"),
    ]);
    assert.equal(new URL(page.url()).hash, pageAnchor);
    await page.reload();
    assert.equal(await page.locator(pageAnchor).count(), 1);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));

    const noScript = await browser.newPage({javaScriptEnabled: false});
    await noScript.goto(base + "#methods");
    assert.ok(await noScript.locator("#overview").isVisible());
    assert.ok(await noScript.locator("#methods").isVisible());
    await noScript.goto(cohortUrl + fragment);
    assert.equal(await noScript.locator(fragment).count(), 1);
    console.log("Browser smoke passed: tabs, keyboard, history, deep links, mobile, sorting, numeric JSON and no-JS.");
}

(async () => {
    const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, args: ["--no-sandbox"]});
    try {
        await test(browser);
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
