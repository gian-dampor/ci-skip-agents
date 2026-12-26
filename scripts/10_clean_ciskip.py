"""Clean the CISkip data once, so everyone starts from the same cleaned files.

You don't need to run this. The cleaned files are already shared (see README).
It's here to show how the data was cleaned.

Input  (original CISkip files): data/original/prs.csv.gz, commits.csv.gz, runs.csv.gz
Output: data/  (not uploaded to GitHub, too big)

Run:  python scripts/10_clean_ciskip.py

What it does:
  1. Drops bot_other rows (bots like Dependabot, not humans or AI agents) from all 3 files.
  2. Adds a "who" column: human or agent.
  3. commits: adds a "change_type" column: doc-only, test-only, source changed, or other.
  4. commits: adds "ci_ran" (1 if CI ran). We keep commits without CI too, because
     RQ1 (skipping) needs them. For CI questions (RQ2-RQ4) use only ci_ran == 1.
"""
import os
import numpy as np
import pandas as pd

IN = "data/original"
OUT = "data"
os.makedirs(OUT, exist_ok=True)


def add_who(df, label_col):
    df = df[df[label_col] != "bot_other"].copy()
    df["who"] = np.where(df[label_col] == "human", "human", "agent")
    return df


# PRs
prs = add_who(pd.read_csv(f"{IN}/prs.csv.gz"), "pr_label")
prs.to_csv(f"{OUT}/prs.csv.gz", index=False)
print(f"prs:     {len(prs):,} rows")

# Commits
c = add_who(pd.read_csv(f"{IN}/commits.csv.gz"), "agent_label")
other = c.cat_config + c.cat_ci + c.cat_other
test_only = (c.cat_test > 0) & (c.cat_source == 0) & (c.cat_doc == 0) & (other == 0)
c["change_type"] = np.select([c.doc_only == 1, test_only, c.source_changed == 1],
                             ["doc-only", "test-only", "source changed"], "other")
c["ci_ran"] = (c.n_runs > 0).astype(int)
c.to_csv(f"{OUT}/commits.csv.gz", index=False)
print(f"commits: {len(c):,} rows ({c.ci_ran.sum():,} with CI)")

# Runs (big file, read in chunks)
first = True
n = 0
for chunk in pd.read_csv(f"{IN}/runs.csv.gz", chunksize=1_000_000):
    chunk = add_who(chunk, "agent_label")
    chunk.to_csv(f"{OUT}/runs.csv.gz", index=False, mode="w" if first else "a",
                 header=first, compression="gzip")
    first = False
    n += len(chunk)
print(f"runs:    {n:,} rows")
print(f"Done. Cleaned files are in {OUT}/")
