"""
RQ2 (cost part): how much CI time agents and humans use.

Uses data/commits.csv.gz (the cleaned file, see README). Only commits where CI ran.
CI time of a commit = sum_run_seconds (all its CI runs added up), shown in minutes.

Prints:
  1. median CI minutes per commit, agents vs humans
  2. inside the same repo (at least 5 agent and 5 human commits): the typical
     difference, how many repos go each way, and a Wilcoxon test
  3. how much of all CI time went to commits where nothing failed
     (that is the most that skipping could save)

Run:  python scripts/rq2_cost.py
"""
import argparse
import pandas as pd
from scipy.stats import wilcoxon

ap = argparse.ArgumentParser()
ap.add_argument("--commits", default="data/commits.csv.gz")
ap.add_argument("--min", type=int, default=5, help="min commits per group per repo")
a = ap.parse_args()

c = pd.read_csv(a.commits, usecols=["repo", "who", "ci_ran", "any_failure", "sum_run_seconds"])
c = c[c.ci_ran == 1].copy()
c["minutes"] = c.sum_run_seconds / 60

print("1) Median CI minutes per commit (we use the median, a few runs are very long)")
print(c.groupby("who").minutes.median().round(1).to_string(), "\n")

r = c.groupby(["repo", "who"]).minutes.agg(["median", "size"]).unstack()
r = r[(r["size"] >= a.min).all(axis=1)]
d = r["median"]["agent"] - r["median"]["human"]
print(f"2) Same repo ({len(r)} repos with at least {a.min} agent and {a.min} human commits)")
print(f"   typical difference (agent - human): {d.median():.2f} minutes")
print(f"   agents use more in {(d > 0).mean():.1%} of repos, humans in {(d < 0).mean():.1%}")
print(f"   Wilcoxon p = {wilcoxon(d).pvalue:.3g}\n")

total = c.groupby("who").minutes.sum()
passed = c[c.any_failure == 0].groupby("who").minutes.sum()
print("3) Share of CI time spent on commits where nothing failed")
print((passed / total).round(3).to_string())
print("   Share of commits where nothing failed")
print((1 - c.groupby("who").any_failure.mean()).round(3).to_string())
