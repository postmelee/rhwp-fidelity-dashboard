"""Publish the actionable portion of a pinned upstream Print plan as batch tickets."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from corpus_inventory import git
from print_source_plan import inspect_save_layout
from track_cohort import tracked_config

TITLE = "새 샘플 기준 PDF 요청 #"
MARKER = "<!-- rhwp-print-queue-v1:"
UPSTREAM = "edwardkim/rhwp"


def requests_for(plan, repo, tracked):
    requests = []
    counts = Counter()
    review = []
    for row in plan["changes"]:
        path = row["path"]
        sha = row.get("source_sha256")
        if row["decision"] != "needs_print":
            counts[row["decision"]] += 1
            if row["decision"] == "hold":
                review.append({"path": path, "reason": row["reason"]})
            continue
        if (path, sha) in tracked:
            counts["dashboard_reference"] += 1
            continue
        raw = git(repo, "cat-file", "blob", row["source_blob"])
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("Source hash disagrees with the Print plan")
        layout = inspect_save_layout(raw, Path(path).suffix.lower())
        if layout["saved_layout"] is None:
            counts[layout["layout_review"]] += 1
            review.append({"path": path, "source_sha256": sha, "reason": layout["layout_review"]})
            continue
        engine = {"2022": "2020", "2024": "2024"}[layout["saved_layout"]]
        key = hashlib.sha256(json.dumps([UPSTREAM, path, sha, engine],
                                       ensure_ascii=True).encode()).hexdigest()
        requests.append({"path": path, "source_sha256": sha, "source_blob": row["source_blob"],
                         "engine": engine, "request_key": key})
    return sorted(requests, key=lambda row: row["path"]), counts, review


def ticket_bodies(revision, requests):
    # Leave space below GitHub's issue body limit, including for escaped UTF-8 paths.
    chunks = []
    chunk = []
    size = 0
    for row in requests:
        line = json.dumps(row, ensure_ascii=True).replace("`", "\\u0060")
        if chunk and size + len(line) > 54000:
            chunks.append(chunk)
            chunk, size = [], 0
        chunk.append(line)
        size += len(line) + 2
    if chunk:
        chunks.append(chunk)
    for lines in chunks:
        entries = ",\n".join(lines)
        fingerprint = hashlib.sha256(entries.encode()).hexdigest()
        yield (f"{MARKER}{fingerprint} -->\n"
               "한컴 Print 일괄 요청 후보입니다. 전송 범위를 확인한 원본만 처리하세요. "
               "작업자는 고정 커밋에서 원본 해시를 확인하고 request_key로 진행 상태를 보존합니다. "
               "등록된 영수증은 다음 조사에서 확인합니다. 진행 메모는 댓글에 남겨 주세요.\n\n"
               f'```json\n{{"schema_version":1,"repository":"{UPSTREAM}",'
               f'"revision":"{revision}","target":"pdf","requests":[\n{entries}\n]}}\n```')


def gh(*args, payload=None):
    return subprocess.check_output(["gh", "api", *args],
                                   input=json.dumps(payload).encode() if payload else None)


def publish(bodies):
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/issues"
    pages = json.loads(gh("--paginate", "--slurp", endpoint + "?state=all&per_page=100"))
    existing = {}
    for page in pages:
        for item in page:
            match = re.fullmatch(re.escape(TITLE) + r"([1-9][0-9]*)", item["title"])
            if (match and "pull_request" not in item and item["user"]["login"] == "github-actions[bot]"
                    and (item["body"] or "").startswith(MARKER)):
                slot = int(match[1])
                if slot in existing:
                    raise ValueError(f"Duplicate managed ticket {slot}")
                existing[slot] = item
    for slot, body in enumerate(bodies, 1):
        item = existing.pop(slot, None)
        if item is None:
            gh("-X", "POST", endpoint, "--input", "-", payload={"title": TITLE + str(slot), "body": body})
        elif item["state"] != "open" or item["body"].splitlines()[0] != body.splitlines()[0]:
            gh("-X", "PATCH", f"{endpoint}/{item['number']}", "--input", "-",
               payload={"state": "open", "body": body})
    for item in existing.values():
        if item["state"] == "open":
            gh("-X", "PATCH", f"{endpoint}/{item['number']}", "--input", "-", payload={"state": "closed"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    tracked = {(d["input"], d["source_sha256"]) for d in tracked_config()["documents"]}
    requests, counts, review = requests_for(plan, args.repo, tracked)
    bodies = list(ticket_bodies(plan["head"], requests))
    print(json.dumps({"requests": len(requests), "tickets": len(bodies), "other": counts}))
    if args.report:
        args.report.write_text(json.dumps({"schema_version": 1, "repository": UPSTREAM,
                                           "base": plan["base"], "revision": plan["head"],
                                           "requests": requests, "review": review},
                                          ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.publish:
        publish(bodies)
