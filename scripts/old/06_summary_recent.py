"""
Step 7: compare AGENTS vs HUMANS on recent commits (RQ1 + start of RQ2).

For every group (Claude Code, Cursor Agent, ..., human) we count:
  commits             how many commits we looked up
  CI ran %            share of commits that had at least one CI run
  skip keyword        commits with [skip ci] / [ci skip] / skip-checks: true etc.
  runs per commit     how many workflow runs each commit started (more = more CI cost)
  CI minutes          total and per commit (the "cost")
  failed %            share of runs that failed
And for commits where CI did NOT run, our best guess why:
  agent/human-skip    skip keyword in the message
  config-skip         repo has a paths filter (probably only ignored files changed)
  custom-skip         repo has its own skip logic in an `if:` (check by hand)
  other               no visible reason (e.g. push-some repo, commit not on a tested branch)

Input : data/raw/recent_commits.csv, data/processed/repos.csv, data/raw/runs/
Output: data/processed/recent_labelled.csv + printed table

Run:  python scripts/old/06_summary_recent.py
"""

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

csv.field_size_limit(2**31 - 1)

COMMITS = Path("data/raw/recent_commits.csv")
REPOS = Path("data/processed/repos.csv")
RUN_DIR = Path("data/raw/runs")
OUT = Path("data/processed/recent_labelled.csv")

SKIP_RE = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true",
                     re.IGNORECASE)


def minutes(run):
    try:
        start = datetime.fromisoformat(run["run_started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        return max((end - start).total_seconds() / 60, 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def why_not_run(skip_msg, repo):
    if skip_msg:
        return "skip keyword"
    if repo and repo["has_paths_filter"] == "True":
        return "config-skip (likely)"
    if repo and repo["custom_skip_logic"] == "True":
        return "custom-skip (check)"
    return "other"


def main():
    repos = {r["repo"]: r for r in csv.DictReader(open(REPOS, encoding="utf-8"))}
    rows = []
    for c in csv.DictReader(open(COMMITS, newline="", encoding="utf-8")):
        run_file = RUN_DIR / c["repo"].replace("/", "__") / f"{c['sha']}.json"
        if not run_file.exists():
            continue  # script 03 hasn't looked this one up yet
        runs = json.loads(run_file.read_text(encoding="utf-8"))["runs"]
        skip_msg = bool(SKIP_RE.search(c["message"] or ""))
        rows.append({
            "repo": c["repo"], "sha": c["sha"], "date": c["date"],
            "group": c["agent"] or c["author_type"],
            "skip_keyword": skip_msg,
            "n_runs": len(runs),
            "ci_minutes": round(sum(minutes(r) for r in runs), 2),
            "n_failed": sum(r["conclusion"] == "failure" for r in runs),
            "conclusions": ";".join(sorted({str(r["conclusion"]) for r in runs})),
            "outcome": "CI ran" if runs else why_not_run(skip_msg, repos.get(c["repo"])),
        })

    if not rows:
        print("Nothing to summarize yet. Run scripts 05 and 03 first.")
        return

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)

    print(f"\n{len(rows)} recent commits from {len({r['repo'] for r in rows})} repos\n")
    head = f"{'group':14}{'commits':>8}{'CI ran':>9}{'skip kw':>9}{'runs/commit':>13}{'min/commit':>12}{'failed runs':>13}"
    print(head)
    print("-" * len(head))
    order = sorted(groups, key=lambda g: (g == "human", g))  # agents first, human last
    for g in order:
        rs = groups[g]
        n = len(rs)
        ran = sum(r["n_runs"] > 0 for r in rs)
        runs = sum(r["n_runs"] for r in rs)
        print(f"{g:14}{n:>8}{100 * ran / n:>8.0f}%{sum(r['skip_keyword'] for r in rs):>9}"
              f"{runs / n:>13.1f}{sum(r['ci_minutes'] for r in rs) / n:>12.1f}"
              f"{100 * sum(r['n_failed'] for r in rs) / max(runs, 1):>12.0f}%")

    print("\nWhen CI did NOT run, why (best guess):")
    for g in order:
        why = Counter(r["outcome"] for r in groups[g] if r["outcome"] != "CI ran")
        print(f"  {g:14}", ", ".join(f"{k}: {v}" for k, v in sorted(why.items())) or "-")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
