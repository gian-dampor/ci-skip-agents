"""RQ3: What makes a CI skip safe?
Compares CI failure rates by change type, agents vs humans.
Data: CISkip dataset (commits.csv.gz) from Prof. Ghaleb.
Works with the original data (commits.csv.gz) or the cleaned data (commits_clean.csv.gz).
Put it in data/ (see README), then run:
    python scripts/09_rq3_safe_skip.py
Or give the path yourself:
    python scripts/09_rq3_safe_skip.py path/to/commits.csv.gz
"""
import os
import sys
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, wilcoxon

# Use the path you give, or find the data by itself (cleaned or original, either works)
CANDIDATES = [
    "data/commits.csv.gz",                         # cleaned, see README
    # older places we used before
    "data/raw/ciskip/clean/commits_clean.csv.gz",  # cleaned, made by 10_clean_ciskip.py
    "data/raw/ciskip/commits_clean.csv.gz",        # cleaned, put straight in ciskip/
    "data/raw/ciskip/commits.csv.gz",              # original from Daniel's link
]
if len(sys.argv) > 1:
    path = sys.argv[1]
else:
    path = next((p for p in CANDIDATES if os.path.exists(p)), None)
    if path is None:
        sys.exit("Can't find the data. Put commits.csv.gz in data/ (see README).")
print(f"Using: {path}\n")
cols = ["repo", "agent_label", "cat_doc", "cat_test", "cat_config", "cat_ci",
        "cat_source", "cat_other", "doc_only", "source_changed", "n_runs", "any_failure",
        "n_files", "additions", "deletions"]
c = pd.read_csv(path, usecols=cols)

# Rule 1: drop bots that are not named agents (e.g. Dependabot)
# Rule 2: keep only commits where CI actually ran
c = c[(c.agent_label != "bot_other") & (c.n_runs > 0)].copy()
c["who"] = np.where(c.agent_label == "human", "human", "agent")

# Label each commit by what it changed
other = c.cat_config + c.cat_ci + c.cat_other
test_only = (c.cat_test > 0) & (c.cat_source == 0) & (c.cat_doc == 0) & (other == 0)
c["type"] = np.select([c.doc_only == 1, test_only, c.source_changed == 1],
                      ["doc-only", "test-only", "source changed"], "other")

# Step 1: failure rate across all repos
print("== Step 1: % of commits where CI failed (all repos) ==")
t = c.groupby(["type", "who"]).any_failure.mean().unstack() * 100
print(t.round(1), "\n")

# Step 2: same-repo comparison
# Only repos with at least MIN agent AND MIN human commits of that type
MIN = 10
print(f"== Step 2: same-repo, agent minus human failure rate (repos with >= {MIN} of each) ==")
rows = []
for typ, d in c.groupby("type"):
    r = d.groupby(["repo", "who"]).any_failure.agg(["mean", "size"]).unstack()
    r = r[(r[("size", "agent")] >= MIN) & (r[("size", "human")] >= MIN)]
    diff = (r[("mean", "agent")] - r[("mean", "human")]) * 100
    # Wilcoxon: do the per-repo gaps lean one way more than luck? Under 0.05 = real.
    rows.append({"type": typ, "repos": len(r),
                 "median diff (pts)": round(diff.median(), 1),
                 "wilcoxon p": f"{wilcoxon(diff).pvalue:.1e}",
                 "% repos agents fail more": round((diff > 0).mean() * 100, 1),
                 "% repos humans fail more": round((diff < 0).mean() * 100, 1)})
print(pd.DataFrame(rows).to_string(index=False))

# Step 3: is the agent vs human gap real or just luck? (chi-square test)
# p-value = chance of seeing a gap this big if it were only luck. Under 0.05 = real.
# Note: with this much data even small gaps come out "real", so also look at how big the gap is.
print("\n== Step 3: agents vs humans, is the gap real? (chi-square p-value) ==")
for typ, d in c.groupby("type"):
    _, p_val, _, _ = chi2_contingency(pd.crosstab(d.who, d.any_failure))
    print(f"{typ:15s} p = {p_val:.1e}  {'real' if p_val < 0.05 else 'could be luck'}")

# Step 4: do bigger changes fail more?
print("\n== Step 4: % of commits where CI failed, by number of files changed ==")
c["files"] = pd.cut(c.n_files, [0, 1, 3, 10, 50, float("inf")],
                    labels=["1", "2-3", "4-10", "11-50", "51+"])
print((c.groupby(["files", "who"], observed=True).any_failure.mean().unstack() * 100).round(1))

print("\n== Step 4b: by lines changed (additions + deletions) ==")
c["lines"] = pd.cut(c.additions + c.deletions, [-1, 10, 100, 1000, float("inf")],
                    labels=["0-10", "11-100", "101-1000", "1000+"])
print((c.groupby(["lines", "who"], observed=True).any_failure.mean().unstack() * 100).round(1))
