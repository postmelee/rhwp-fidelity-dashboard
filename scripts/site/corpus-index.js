"use strict";
async function start() {
    const response = await fetch("corpus-index.json");
    if (!response.ok) throw new Error("Inventory unavailable");
    const data = await response.json();
    const query = document.getElementById("query");
    const state = document.getElementById("state");
    const count = document.getElementById("count");
    const body = document.querySelector("tbody");
    const labels = Array.from(document.querySelectorAll("th"), node => node.textContent);
    const run = document.getElementById("run");
    for (const entry of [...data.runs].reverse()) {
        run.add(new Option(entry.tag + " · " + entry.sha.slice(0, 12) + " · " + entry.key, entry.key));
    }
    const params = new URL(location.href).searchParams;
    const coverage = document.getElementById("coverage");
    coverage.disabled = !data.current_print_available;
    if (!coverage.disabled && [...coverage.options].some(option => option.value === params.get("coverage"))) {
        coverage.value = params.get("coverage");
    }
    const requested = params.get("run");
    if (requested && !data.runs.some(entry => entry.key === requested)) {
        throw new Error("Unknown measurement run");
    }
    const preferred = data.run_id == null ? null : data.run_id + "-" + data.attempt;
    if (requested || preferred) run.value = requested || preferred;
    let activeRows = [];
    let generation = 0;
    async function selectRun() {
        const current = ++generation;
        const key = run.value;
        const revision = data.runs.find(entry => entry.key === key);
        if (revision) document.getElementById("dashboard-return").hash = "documents?release=" + revision.sha;
        const url = new URL(location.href);
        if (key) url.searchParams.set("run", key);
        history.replaceState(null, "", url);
        count.textContent = "Loading measurement…";
        body.replaceChildren();
        activeRows = [];
        let scores = {};
        if (key) {
            const result = await fetch("measured-paths/" + encodeURIComponent(key) + ".json");
            if (!result.ok) throw new Error("Measurement unavailable");
            scores = await result.json();
        }
        if (current !== generation) return;
        activeRows = data.rows.map(row => ({...row, page_count_mismatches: {}, ...(scores[row.path_sha256] || {
            id: null, page_median_percent: {native: null, wasm: null},
            status: "Unmeasured", run_print_pair: null, run_print_pair_difference: null
        })}));
        const rank = row => 2 * Number(!row.run_print_pair) + Number(!row.current_print_pair);
        activeRows.sort((a, b) => rank(a) - rank(b) ||
            (a.id || a.current_document_id || a.path_sha256).localeCompare(b.id || b.current_document_id || b.path_sha256));
        state.replaceChildren(new Option("All", ""));
        for (const value of [...new Set(activeRows.map(r => r.status))].sort()) state.add(new Option(value, value));
        const selectedStatus = new URL(location.href).searchParams.get("state");
        if (selectedStatus && [...state.options].some(option => option.value === selectedStatus)) {
            state.value = selectedStatus;
        } else if (selectedStatus) {
            const currentUrl = new URL(location.href);
            currentUrl.searchParams.delete("state");
            history.replaceState(null, "", currentUrl);
        }
        offset = 0;
        await render();
    }
    const prev = document.getElementById("prev"), next = document.getElementById("next");
    let offset = 0, revision = 0;
    function matchesCoverage(row) {
        if (!coverage.value) return true;
        if (!row.current_print_pair) return coverage.value === "awaiting";
        if (!row.run_print_pair || row.run_print_pair_difference) return coverage.value === "outside";
        return coverage.value === "incomplete" && row.status !== "Paired";
    }
    async function render() {
        const seq = ++revision;
        const input = query.value.trim();
        let needle = input.toLowerCase();
        if (input.includes("/")) {
            const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
            needle = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
        }
        if (seq !== revision) return;
        const rows = activeRows.filter(r => matchesCoverage(r) && (!state.value || r.status === state.value) &&
            [r.path_sha256, r.blob, r.id || "", r.current_document_id || "", r.root].some(v => v.includes(needle)));
        if (offset >= rows.length) offset = 0;
        body.replaceChildren();
        for (const r of rows.slice(offset, offset + 50)) {
            const tr = body.insertRow();
            const axes = r.visual_deferrals.flatMap(x => x.axes.map(axis => axis + " #" + x.issue)).join(", ");
            const known = r.current_print_pair;
            const measured = r.run_print_pair;
            const currentLabel = known ? "Ready · " + known.pdf_sha256.slice(0, 12) :
                data.current_print_available ? "Awaiting admission" : "Unavailable";
            const difference = {different_source: "Different source · ", different_print_pair: "Different Print pair · ",
                pdf_save_as: "PDF Save As · "};
            const runLabel = measured ? (difference[r.run_print_pair_difference] || "") + measured.pdf_sha256.slice(0, 12) : "—";
            const displayId = r.run_print_pair_difference === "different_source" ? r.current_document_id :
                r.id || r.current_document_id;
            const fields = [displayId || r.path_sha256.slice(0, 16), r.root, r.format,
                r.paths_with_same_blob, r.status, ...["native", "wasm"].map(b => r.page_median_percent[b]?.toFixed(5) ?? "Unmeasured"),
                currentLabel, runLabel, r.resolver_scope, axes || "—"];
            fields.forEach((value, i) => {
                const cell = tr.insertCell();
                cell.dataset.label = labels[i];
                cell.textContent = value;
                if (!i) {
                    cell.title = r.path_sha256;
                    if (r.id && run.value && (!r.run_print_pair_difference || r.run_print_pair_difference === "pdf_save_as")) {
                        const link = document.createElement("a");
                        link.href = "cohort-" + run.value + ".html#page-" + r.id + "-1";
                        link.textContent = value;
                        cell.replaceChildren(link);
                    }
                }
                if (labels[i] === "Run status" && r.status === "Page count mismatch") {
                    for (const [backend, label] of [["native", "Native Skia"], ["wasm", "Canvas2D"]]) {
                        const counts = r.page_count_mismatches?.[backend];
                        if (!counts) continue;
                        const detail = document.createElement("div");
                        detail.textContent = label + " " + counts.rendered + " / Hancom " + counts.pdf;
                        if (counts.first_unscored != null && run.value && r.id) {
                            const link = document.createElement("a");
                            link.href = "cohort-" + run.value + ".html#page-" + r.id + "-" + counts.first_unscored;
                            link.textContent = "First unscored page " + counts.first_unscored;
                            detail.append(" · ", link);
                        }
                        if (counts.ordinal_page_ranges) {
                            const breakdown = document.createElement("details");
                            const summary = document.createElement("summary");
                            summary.textContent = "Page matches by page number";
                            breakdown.append(summary);
                            for (const [key, title] of [["compared", "Compared"], ["unscored_common", "Present in both, unscored"],
                                ["missing_rendered", "Only in Hancom"], ["extra_rendered", "Only in rhwp"]]) {
                                const ranges = counts.ordinal_page_ranges[key];
                                if (!ranges.length && key !== "compared") continue;
                                const line = document.createElement("div");
                                const numbers = ranges.map(([start, end]) => start === end ? start : start + "–" + end);
                                line.textContent = title + " · " + (numbers.join(", ") || "None");
                                breakdown.append(line);
                            }
                            detail.append(breakdown);
                        }
                        cell.append(detail);
                    }
                }
                const pair = i === 7 ? known : i === 8 ? measured : null;
                if (pair) cell.title = "PDF SHA-256 " + pair.pdf_sha256 + " · Source SHA-256 " + pair.source_sha256 +
                    " · " + pair.pages + " reference pages";
            });
        }
        count.textContent = rows.length ? (offset + 1) + "–" + Math.min(offset + 50, rows.length) + " of " + rows.length : "0 paths";
        prev.disabled = offset === 0;
        next.disabled = offset + 50 >= rows.length;
    }
    function reset() { offset = 0; render(); }
    query.addEventListener("input", reset);
    coverage.addEventListener("change", () => {
        const url = new URL(location.href);
        if (coverage.value) url.searchParams.set("coverage", coverage.value);
        else url.searchParams.delete("coverage");
        history.replaceState(null, "", url);
        reset();
    });
    state.addEventListener("change", () => {
        const url = new URL(location.href);
        if (state.value) url.searchParams.set("state", state.value);
        else url.searchParams.delete("state");
        history.replaceState(null, "", url);
        reset();
    });
    prev.onclick = () => { offset -= 50; render(); };
    next.onclick = () => { offset += 50; render(); };
    run.addEventListener("change", () => selectRun().catch(() => { count.textContent = "Measurement unavailable"; }));
    await selectRun();
}
start().catch(() => { document.getElementById("count").textContent = "Inventory unavailable"; });
