"""Publish the upstream source inventory separately from the fixed measurement corpus."""
import html
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from cohort_site import page
from core import canonical, digest, write_json
from corpus_inventory import REV, git, source_snapshot


def public_rows(snapshot):
    return {digest(row["path"].encode()): [row["blob"], row["git_mode"]]
            for row in snapshot["rows"]}


def publish(repo, out, revisions):
    baseline = public_rows(source_snapshot(repo, REV))
    entries = []
    table_rows = []
    for revision, labels in revisions.items():
        snapshot = source_snapshot(repo, revision)
        current = public_rows(snapshot)
        payload = canonical({"schema_version": 1, "paths": current})
        filename = "source-inventories/" + digest(payload) + ".json"
        destination = out / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            destination.write_bytes(payload)
        entry = {"revision": revision, "tree": snapshot["source_tree"],
                 "labels": sorted(labels), "paths": len(current), "unique_blobs": snapshot["unique_blobs"],
                 "inventory": filename, "added": len(current.keys() - baseline.keys()),
                 "removed": len(baseline.keys() - current.keys()),
                 "changed": sum(baseline[path] != current[path] for path in current.keys() & baseline.keys())}
        entries.append(entry)
        table_rows.append(
            f'<tr><td>{html.escape(", ".join(entry["labels"]))}</td>'
            f'<td><a href="https://github.com/edwardkim/rhwp/tree/{revision}">{revision[:12]}</a></td>'
            + "".join(f'<td>{entry[key]:,}</td>' for key in ("paths", "unique_blobs", "added", "changed", "removed"))
            + f'<td><a href="{filename}">Path IDs and blobs</a></td></tr>')
    write_json(out / "source-inventories.json", {"schema_version": 1, "baseline": REV, "revisions": entries})
    body = ('<p>Added, changed and removed paths are relative to the fixed measurement corpus. '
            'A changed path has a different Git blob or mode. Coverage uses the corpus selected for the run.</p>'
            '<div class="scroll"><table class="page-grid"><caption>Upstream HWP and HWPX sources</caption><thead><tr>'
            + "".join(f'<th scope="col">{label}</th>' for label in
                      ("Track", "Commit", "Paths", "Distinct blobs", "Added", "Changed", "Removed", "Inventory"))
            + '</tr></thead><tbody>' + "".join(table_rows) + '</tbody></table></div>'
            '<p><a href="source-inventories.json">Revision index JSON</a> · '
            '<a href="corpus-index.html">Measurement coverage</a></p>')
    (out / "source-inventories.html").write_text(page("Source inventory history", body))


def build(repo, out, records, cohorts):
    revisions = defaultdict(set)
    revisions[REV].add("Fixed measurement corpus")
    for record in records:
        revisions[record["upstream_sha"]].add(record["source_ref"])
    for cohort in cohorts:
        revisions[cohort["engine_sha"]].add(cohort["tag"])
    if any(not re.fullmatch(r"[0-9a-f]{40}", revision) for revision in revisions):
        raise ValueError("Expected full upstream commit identities")
    # Fetch the current branch and the exact observed engine commits in one inventory request without file blobs.
    subprocess.run(["git", "-C", str(repo), "fetch", "--depth=1", "--no-tags", "--filter=blob:none",
                    "origin", "+refs/heads/devel:refs/remotes/origin/devel", *revisions], check=True)
    head = git(repo, "rev-parse", "refs/remotes/origin/devel^{commit}").decode().strip()
    revisions[head].add("Current devel")
    ordered = dict.fromkeys([REV, head, *revisions])
    publish(repo, Path(out), {revision: revisions[revision] for revision in ordered})
    from devel_history import build as build_devel_history
    build_devel_history(repo, out, head, records, cohorts)
