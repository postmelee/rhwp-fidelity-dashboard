"use strict";
(async function showMeasurementStatus() {
    const status = document.getElementById("receipt-run-state");
    if (!status) return;
    const repo = "postmelee/rhwp-fidelity-dashboard";
    const api = "https://api.github.com/repos/" + repo + "/actions/";
    const active = new Set(["queued", "in_progress", "waiting", "pending", "requested"]);
    const failed = new Set(["failure", "timed_out", "action_required", "startup_failure"]);

    async function get(path) {
        const response = await fetch(api + path, {credentials: "omit", signal: AbortSignal.timeout(8000)});
        if (!response.ok) throw new Error("Status lookup failed");
        return response.json();
    }
    async function runs(workflow, params) {
        const page = await get("workflows/" + workflow + "/runs?" + params);
        return page.workflow_runs.filter(r => r.head_repository?.full_name === repo &&
            Number.isSafeInteger(r.id) && Number.isSafeInteger(r.run_attempt));
    }
    async function attemptJobs(run) {
        const jobs = [];
        for (let page = 1; ; page++) {
            const batch = await get("runs/" + run.id + "/attempts/" + run.run_attempt +
                "/jobs?per_page=100&page=" + page);
            jobs.push(...batch.jobs);
            if (jobs.length >= batch.total_count || batch.jobs.length < 100) break;
        }
        return jobs;
    }
    function shardProgress(jobs) {
        const workers = jobs.filter(j => /^distributed \/ worker \((pilot|expanded)-\d+\)$/.test(j.name));
        if (!workers.length) return "";
        const passed = workers.filter(j => j.conclusion === "success").length;
        const running = workers.filter(j => j.status === "in_progress").length;
        const stopped = workers.filter(j => j.status === "completed" && j.conclusion !== "success").length;
        return passed + "/" + workers.length + " shard jobs succeeded" +
            (running ? " · " + running + " running" : "") + (stopped ? " · " + stopped + " unsuccessful" : "");
    }
    function measurementLine(run, jobs) {
        const plan = jobs.find(job => job.name === "plan");
        const phase = jobs.find(job => job.status === "in_progress" && (
            job.name === "plan" || job.name === "distributed / build" || job.name === "measure" ||
            job.name === "distributed / assemble" || job.name === "archive" || job.name.startsWith("publish /")
        ));
        const labels = {
            plan: "Preparing receipt plan",
            "distributed / build": "Building Native and WASM renderers",
            measure: "Measuring receipt pairs",
            "distributed / assemble": "Collecting shard results",
            archive: "Archiving measurement results"
        };
        const shards = shardProgress(jobs);
        const label = phase ? (labels[phase.name] || "Publishing measurement results") :
            (shards ? "Corpus measurement" : "Corpus workflow " + run.status.replaceAll("_", " "));
        const node = line(run, label, shards);
        const targetFormat = /^Plan shards for (devel|v[0-9]+(?:\.[0-9]+)+) at ([0-9a-f]{40})$/;
        const target = plan?.steps?.filter(s => s.conclusion === "success")
            .map(s => s.name.match(targetFormat)).find(Boolean);
        if (target) {
            const [, track, sha] = target;
            const link = document.createElement("a");
            link.href = "https://github.com/edwardkim/rhwp/commit/" + sha;
            link.textContent = track + " · " + sha.slice(0, 8);
            node.append(" · ", link);
        } else if (Number.isSafeInteger(plan?.id)) {
            const link = document.createElement("a");
            link.href = "https://github.com/" + repo + "/actions/runs/" + run.id + "/job/" + plan.id;
            link.textContent = "Measurement plan";
            node.append(" · ", link);
        }
        return node;
    }
    function line(run, label, detail = "") {
        const p = document.createElement("p");
        const a = document.createElement("a");
        a.href = "https://github.com/" + repo + "/actions/runs/" + run.id + "/attempts/" + run.run_attempt;
        a.textContent = label + " · " + run.id;
        p.append(a);
        if (detail) p.append(" · " + detail);
        return p;
    }
    async function update() {
        try {
            const [track, receipt] = await Promise.all([
                runs("track-cohort.yml", "branch=main&per_page=100"),
                runs("receipt-cohort.yml", "per_page=20")
            ]);
            const tracked = track.filter(r => r.head_branch === "main" && r.event !== "pull_request");
            const tracking = tracked.filter(r => active.has(r.status))
                .sort((a, b) => Number(a.status === "pending") - Number(b.status === "pending"));
            const rows = await Promise.all(tracking.map(async r => {
                if (r.status === "pending") return line(r, "Corpus workflow pending");
                try { return measurementLine(r, await attemptJobs(r)); }
                catch { return line(r, "Corpus workflow " + r.status.replaceAll("_", " "), "Job details unavailable"); }
            }));
            const fixed = receipt.filter(r => active.has(r.status));
            for (const r of fixed) rows.push(line(r, "Receipt suite " + r.status.replaceAll("_", " ")));
            if (!rows.length) rows.push("No active measurement among recent runs.");
            const lastFailure = [...tracked, ...receipt].filter(r => failed.has(r.conclusion)).sort((a, b) => b.id - a.id)[0];
            if (lastFailure) rows.push(line(lastFailure, "Recent " + lastFailure.conclusion.replaceAll("_", " ")));
            status.replaceChildren(...rows);
        } catch {
            status.textContent = "Live measurement status unavailable. Published coverage is available above.";
        }
    }
    await update();
    setInterval(() => { if (!document.hidden) update(); }, 300000);
})();
