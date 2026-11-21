"""
Step 3: download the CI run records for each commit.

WHY: the workflow files (script 01) are the RULES. The run records are what
ACTUALLY HAPPENED: did CI run on this commit? Did it pass, fail, or get cancelled?
How long did it take? (= CI minutes, the "cost" in RQ2)

API: GET /repos/{repo}/actions/runs?head_sha={sha}
     -> every workflow run GitHub started for that exact commit.
     An empty list means CI did NOT run on that commit.

Input : data/raw/commits.csv   (from script 00)
Output: data/raw/runs/<owner>__<name>/<sha>.json   (one file per commit)

Run:  python scripts/02_collect_ci_runs.py data/raw/commits.csv
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("GITHUB_TOKEN")
HEADERS = {"Accept": "application/vnd.github+json"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

OUT_DIR = Path("data/raw/runs")

# only keep the fields we need, so files stay small
KEEP = ["id", "name", "event", "status", "conclusion", "head_branch",
        "run_started_at", "updated_at", "path"]


def get(url, params=None):
    """Same idea as script 01: wait and retry if we hit the rate limit."""
    while True:
        r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        if r.status_code == 404:
            return None  # repo deleted or private now
        out_of_calls = r.status_code == 429 or (
            r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0")
        if r.status_code == 403 and not out_of_calls:
            sys.exit(f"403 Forbidden for {url}. Check GITHUB_TOKEN in your .env file.")
        if out_of_calls:
            reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 5)
            print(f"  rate limited, sleeping {wait:.0f}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()


def fetch_runs(repo, sha):
    out = OUT_DIR / repo.replace("/", "__") / f"{sha}.json"
    if out.exists():
        return "cached"

    data = get(f"https://api.github.com/repos/{repo}/actions/runs",
               params={"head_sha": sha, "per_page": 100})
    if data is None:
        runs, note = [], "repo gone"
    else:
        runs = [{k: run.get(k) for k in KEEP} for run in data["workflow_runs"]]
        note = f"{len(runs)} runs"

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"repo": repo, "sha": sha, "repo_found": data is not None,
                               "runs": runs}, indent=1), encoding="utf-8")
    return note


def main(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for i, row in enumerate(rows, 1):
        print(f"[{i}/{len(rows)}] {row['repo']} {row['sha'][:7]}: {fetch_runs(row['repo'], row['sha'])}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/02_collect_ci_runs.py <commits.csv>")
    main(sys.argv[1])
