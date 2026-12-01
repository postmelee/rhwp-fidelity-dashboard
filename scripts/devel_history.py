"""Match upstream devel's first-parent history to the dashboard's archived executions."""
from collections import defaultdict
from html import escape
from pathlib import Path
import subprocess
import tempfile

from cohort_site import page
from core import write_json
from corpus_inventory import git


def classify(chain, records, cohorts):
    attempts = defaultdict(list)
    devel_shas = set()
    for kind, runs, sha_key, ref_key in (("smoke", records, "upstream_sha", "source_ref"),
                                         ("corpus", cohorts, "engine_sha", "tag")):
        for run in runs:
            sha, ref = run[sha_key], run[ref_key]
            if ref == "devel":
                devel_shas.add(sha)
            entry = {"scope": kind, "ref": ref, "run_id": run["run_id"], "attempt": run["attempt"]}
            if kind == "corpus":
                entry["paired_paths"] = run.get("all_worker_environments_paired_docs", run["paired_docs"])
            else:
                entry["status"] = run["status"]
            attempts[sha].append(entry)
    observed = [i for i, sha in enumerate(chain) if sha in devel_shas]
    last = max(observed, default=0)
    rows = []
    for i, sha in enumerate(chain[:last + 1]):
        runs = sorted(attempts[sha], key=lambda r: (r["run_id"], r["attempt"], r["scope"]))
        if runs:
            state = "archived"
        elif observed and i > observed[0]:
            state = "skipped"
        else:
            state = "pending"
        rows.append({"sha": sha, "state": state, "runs": runs})
    return {"schema_version": 1, "head": chain[0], "oldest_archived_devel": chain[last] if observed else None, "commits": rows,
            "off_first_parent_devel": sorted(devel_shas - set(chain))}


def publish(out, report):
    write_json(out / "devel-history.json", report)
    labels = {"archived": "Archived attempt", "skipped": "Unmeasured · skipped between runs",
              "pending": "Unmeasured · since latest archived devel"}
    rows = []
    for row in report["commits"]:
        sha = row["sha"]
        runs = []
        for run in row["runs"]:
            run_id, attempt = run["run_id"], run["attempt"]
            result = (f'{run["paired_paths"]} paired paths' if run["scope"] == "corpus" else escape(run["status"]))
            runs.append(f'<a href="https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/{run_id}'
                        f'/attempts/{attempt}">{escape(run["ref"])} · {run["scope"]} · {result}</a>')
        rows.append(f'<tr id="sha-{sha}"><td><a href="https://github.com/edwardkim/rhwp/commit/{sha}">'
                    f'{sha[:12]}</a></td><td>{labels[row["state"]]}</td><td>{"<br>".join(runs) or "—"}</td></tr>')
    skipped = sum(row["state"] == "skipped" for row in report["commits"])
    pending = sum(row["state"] == "pending" for row in report["commits"])
    scope = ("From the oldest archived devel on this lineage through" if report["oldest_archived_devel"]
             else "Observed head before the first archived devel on this lineage")
    body = (f'<p>{len(rows):,} first-parent commits · {skipped:,} unmeasured between archived runs · '
            f'{pending:,} awaiting an archived run.</p><p>{scope} '
            f'<code>{report["head"][:12]}</code>. Each row links only to runs for that SHA. '
            '<a href="devel-history.json">Download commit and run identities</a></p>'
            '<div class="scroll"><table><thead><tr><th>Engine SHA</th><th>Tracking status</th>'
            '<th>Archived executions</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    if report["off_first_parent_devel"]:
        body += '<p>Archived devel revisions outside this first-parent history appear in the JSON export.</p>'
    (out / "devel-history.html").write_text(page("Devel commit history", body, section="history",
                                                  section_label="Execution history"), encoding="utf-8")


def build(repo, out, head, records, cohorts):
    # Inventory clones are shallow. Fetch only commit objects in an isolated graph, preserving their tree filters.
    with tempfile.TemporaryDirectory(prefix="rhwp-devel-history-") as tmp:
        upstream = git(repo, "remote", "get-url", "origin").decode().strip()
        subprocess.run(["git", "init", "--quiet", "--bare", tmp], check=True)
        subprocess.run(["git", "-C", tmp, "-c", "protocol.version=2", "fetch", "--quiet", "--no-tags",
                        "--filter=tree:0", upstream, head], check=True)
        chain = git(tmp, "rev-list", "--first-parent", head).decode().splitlines()
    publish(Path(out), classify(chain, records, cohorts))
