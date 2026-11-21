"""
Step 4 (pilot): combine commits + workflow files + CI runs into one table,
and print the counts we show at the progress check.

For each commit we figure out:
  has_workflows      did the repo have GitHub Actions at that commit?
  skip_in_message    did the agent write [skip ci] (or similar) in the message?
  has_paths_filter   do the workflow rules ignore some files (paths / paths-ignore)?
  ci_ran             did any CI run happen for this commit?
  outcome            what we think happened (see `outcome()` below)

Input : data/raw/commits.csv, data/raw/workflows/, data/raw/runs/
Output: data/processed/pilot.csv  + a printed summary

Run:  python scripts/03_pilot_summary.py
"""

import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

COMMITS = Path("data/raw/commits.csv")
WF_DIR = Path("data/raw/workflows")
RUN_DIR = Path("data/raw/runs")
OUT = Path("data/processed/pilot.csv")

# all the ways GitHub lets you skip CI from a commit message
SKIP_RE = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true",
                     re.IGNORECASE)


def skip_rules(yaml_text):
    """Look inside one workflow file for rules that can skip CI."""
    try:
        wf = yaml.safe_load(yaml_text) or {}
    except yaml.YAMLError:
        return False, False
    # PyYAML turns the key `on:` into the boolean True, so check both
    triggers = wf.get("on", wf.get(True, {}))
    paths_filter = False
    if isinstance(triggers, dict):
        for settings in triggers.values():
            if isinstance(settings, dict) and ("paths" in settings or "paths-ignore" in settings):
                paths_filter = True
    conc = wf.get("concurrency")
    cancel = isinstance(conc, dict) and conc.get("cancel-in-progress") is True
    return paths_filter, cancel


def minutes(run):
    try:
        start = datetime.fromisoformat(run["run_started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        return round((end - start).total_seconds() / 60, 2)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def outcome(has_wf, ci_ran, skip_msg, paths_filter):
    """Our first-pass guess at what happened. We'll refine these rules later."""
    if not has_wf:
        return "no CI set up"
    if ci_ran:
        return "CI ran"
    if skip_msg:
        return "agent-skip"            # agent asked to skip in the message
    if paths_filter:
        return "config-skip (likely)"  # the rules probably ignored these files
    return "not run (other reason)"    # e.g. workflow only runs on PRs or other branches


def main():
    rows = list(csv.DictReader(open(COMMITS, newline="", encoding="utf-8")))
    table = []
    for r in rows:
        key = r["repo"].replace("/", "__")
        wf_folder = WF_DIR / key / r["sha"]
        run_file = RUN_DIR / key / f"{r['sha']}.json"
        if not wf_folder.exists() or not run_file.exists():
            continue  # not collected yet

        wf_files = list(wf_folder.glob("*.y*ml"))
        rules = [skip_rules(p.read_text(encoding="utf-8")) for p in wf_files]
        paths_filter = any(p for p, _ in rules)
        cancel = any(c for _, c in rules)

        runs = json.loads(run_file.read_text(encoding="utf-8"))["runs"]
        skip_msg = bool(SKIP_RE.search(r["message"] or ""))
        table.append({
            "repo": r["repo"], "sha": r["sha"], "agent": r["agent"],
            "has_workflows": bool(wf_files),
            "skip_in_message": skip_msg,
            "has_paths_filter": paths_filter,
            "has_concurrency_cancel": cancel,
            "n_runs": len(runs),
            "ci_minutes": round(sum(minutes(x) for x in runs), 2),
            "conclusions": ";".join(sorted({str(x["conclusion"]) for x in runs})),
            "outcome": outcome(bool(wf_files), bool(runs), skip_msg, paths_filter),
        })

    if not table:
        print("Nothing to summarize yet. Run scripts 00, 01 and 02 first.")
        return

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=table[0].keys())
        w.writeheader()
        w.writerows(table)

    print(f"\nPilot: {len(table)} commits from {len({t['repo'] for t in table})} repos\n")
    print("Outcome by agent:")
    by = Counter((t["agent"], t["outcome"]) for t in table)
    for agent in sorted({t["agent"] for t in table}):
        parts = ", ".join(f"{o}: {n}" for (a, o), n in sorted(by.items()) if a == agent)
        print(f"  {agent:12} {parts}")
    print(f"\nCommits with [skip ci] in message: {sum(t['skip_in_message'] for t in table)}")
    print(f"Total CI minutes used: {sum(t['ci_minutes'] for t in table):.1f}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
