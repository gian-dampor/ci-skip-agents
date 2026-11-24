"""
Step 4: download the CI run records, but ONLY for commits in repos where CI can
actually start on a push (class push-all or push-some from script 02).

WHY filter: the TA's point. A repo that only runs CI on pull requests will never
have runs for loose AgentPack commits, so asking GitHub is a waste of API calls.

API: GET /repos/{repo}/actions/runs?head_sha={sha}
     -> every workflow run GitHub started for that exact commit.
     Empty list = CI did not run on that commit.

Input : a commits CSV (default data/raw/commits.csv), data/processed/repos.csv
Output: data/raw/runs/<owner>__<name>/<sha>.json

Run:  python scripts/old/03_collect_ci_runs.py                              (AgentPack sample)
      python scripts/old/03_collect_ci_runs.py data/raw/recent_commits.csv  (recent commits, script 05)
"""

import csv
import json
import random
import sys
from pathlib import Path

from github_api import get

# some commits have huge messages or file lists; let the CSV reader handle big fields
csv.field_size_limit(2**31 - 1)

COMMITS = Path("data/raw/commits.csv")
REPOS = Path("data/processed/repos.csv")
OUT_DIR = Path("data/raw/runs")
USEFUL = {"push-all", "push-some"}
KEEP = ["id", "name", "event", "status", "conclusion", "head_branch",
        "run_started_at", "updated_at", "path"]


def fetch_runs(repo, sha):
    out = OUT_DIR / repo.replace("/", "__") / f"{sha}.json"
    if out.exists():
        return "cached"
    data = get(f"https://api.github.com/repos/{repo}/actions/runs",
               params={"head_sha": sha, "per_page": 100})
    runs = [] if data is None else [{k: r.get(k) for k in KEEP} for r in data["workflow_runs"]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"repo": repo, "sha": sha, "runs": runs}, indent=1), encoding="utf-8")
    return f"{len(runs)} runs"


def main(commits_path):
    repo_class = {r["repo"]: r["class"] for r in csv.DictReader(open(REPOS, encoding="utf-8"))}
    commits = [c for c in csv.DictReader(open(commits_path, newline="", encoding="utf-8"))
               if repo_class.get(c["repo"]) in USEFUL]
    # random order: if you stop early, what's done is still a fair mix of repos and agents
    random.Random(42).shuffle(commits)
    print(f"{len(commits)} commits are in push-all / push-some repos")
    print("Tip: you can stop anytime (Ctrl+C) and run the summary on what's done so far.")
    for i, c in enumerate(commits, 1):
        print(f"[{i}/{len(commits)}] {c['repo']} {c['sha'][:7]}: {fetch_runs(c['repo'], c['sha'])}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else COMMITS)
