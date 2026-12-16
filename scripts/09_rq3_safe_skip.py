"""RQ3: What makes a CI skip safe?
Compares CI failure rates by change type, agents vs humans.
Data: CISkip dataset (commits.csv.gz) from Prof. Ghaleb.
Put the CISkip data in data/raw/ciskip/ (see README), then run:
    python scripts/09_rq3_safe_skip.py
Or give the path yourself:
    python scripts/09_rq3_safe_skip.py path/to/commits.csv.gz
"""
import sys
import numpy as np
import pandas as pd

path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/ciskip/commits.csv.gz"
cols = ["repo", "agent_label", "cat_doc", "cat_test", "cat_config", "cat_ci",
        "cat_source", "cat_other", "doc_only", "source_changed", "n_runs", "any_failure"]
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
    rows.append({"type": typ, "repos": len(r),
                 "median diff (pts)": round(diff.median(), 1),
                 "% repos agents fail more": round((diff > 0).mean() * 100, 1),
                 "% repos humans fail more": round((diff < 0).mean() * 100, 1)})
print(pd.DataFrame(rows).to_string(index=False))
