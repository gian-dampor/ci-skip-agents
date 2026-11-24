"""
Step 5: put everything together and print the numbers for the progress check.

For each commit in a push-all / push-some repo we decide what happened:
  CI ran                  GitHub has at least one run for it
  agent-skip              no run, and the message has a skip keyword like [skip ci]
  config-skip (likely)    no run, and the repo has a paths filter
  custom-skip (check)     no run, and the repo has its own skip logic in an `if:`
  not run (other)         no run, no skip reason we can see (e.g. push-some branch limit)

Skip keywords come from GitHub's docs:
https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs

Input : data/raw/commits.csv, data/processed/repos.csv, data/raw/runs/
Output: data/processed/commits_labelled.csv + printed summary

Run:  python scripts/old/04_summary.py
"""

import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

# some commits have huge messages or file lists; let the CSV reader handle big fields
csv.field_size_limit(2**31 - 1)

COMMITS = Path("data/raw/commits.csv")
REPOS = Path("data/processed/repos.csv")
RUN_DIR = Path("data/raw/runs")
OUT = Path("data/processed/commits_labelled.csv")

SKIP_RE = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true",
                     re.IGNORECASE)


def minutes(run):
    try:
        start = datetime.fromisoformat(run["run_started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        return round((end - start).total_seconds() / 60, 2)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def outcome(ran, skip_msg, repo):
    if ran:
        return "CI ran"
    if skip_msg:
        return "agent-skip"
    if repo["has_paths_filter"] == "True":
        return "config-skip (likely)"
    if repo["custom_skip_logic"] == "True":
        return "custom-skip (check)"
    return "not run (other)"


def main():
    repos = {r["repo"]: r for r in csv.DictReader(open(REPOS, encoding="utf-8"))}
    commits = list(csv.DictReader(open(COMMITS, newline="", encoding="utf-8")))

    table = []
    for c in commits:
        repo = repos.get(c["repo"])
        skip_msg = bool(SKIP_RE.search(c["message"] or ""))
        row = {"repo": c["repo"], "sha": c["sha"], "agent": c["agent"],
               "repo_class": repo["class"] if repo else "not checked",
               "skip_in_message": skip_msg, "n_runs": "", "ci_minutes": "",
               "conclusions": "", "outcome": ""}
        run_file = RUN_DIR / c["repo"].replace("/", "__") / f"{c['sha']}.json"
        if repo and run_file.exists():
            runs = json.loads(run_file.read_text(encoding="utf-8"))["runs"]
            row.update(n_runs=len(runs),
                       ci_minutes=round(sum(minutes(r) for r in runs), 2),
                       conclusions=";".join(sorted({str(r["conclusion"]) for r in runs})),
                       outcome=outcome(bool(runs), skip_msg, repo))
        table.append(row)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=table[0].keys())
        w.writeheader()
        w.writerows(table)

    # ---- print the summary ----
    print(f"\nSAMPLE: {len(commits)} commits from {len({c['repo'] for c in commits})} repos")

    print("\n1) Repos by CI trigger")
    rc = Counter(r["class"] for r in repos.values())
    for cls in ["push-all", "push-some", "no-push", "no-ci", "repo-gone"]:
        print(f"   {cls:10} {rc[cls]}")
    print(f"   repos with custom skip logic: {sum(r['custom_skip_logic'] == 'True' for r in repos.values())}")

    checked = [t for t in table if t["outcome"]]
    print(f"\n2) Commits in push-all / push-some repos: {len(checked)}")
    by = Counter((t["agent"], t["outcome"]) for t in checked)
    for agent in sorted({t["agent"] for t in checked}):
        n = sum(v for (a, _), v in by.items() if a == agent)
        parts = ", ".join(f"{o}: {v}" for (a, o), v in sorted(by.items()) if a == agent)
        print(f"   {agent:12} ({n}) {parts}")

    ran = [t for t in checked if t["outcome"] == "CI ran"]
    print(f"\n3) Commits with CI runs: {len(ran)} of {len(checked)}"
          f"  ({100 * len(ran) / max(len(checked), 1):.0f}%)")
    print(f"   Total CI minutes: {sum(t['ci_minutes'] for t in ran):.1f}")
    print(f"   Commits with a skip keyword in the message (whole sample): "
          f"{sum(t['skip_in_message'] for t in table)}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
